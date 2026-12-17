import json
import unittest
from http.client import HTTPConnection
from unittest.mock import Mock
from uuid import UUID

from .helpers import (
    RecordingFetch,
    http_request,
    http_request_with_headers,
    json_response,
    start_test_server,
    stop_test_server,
)


class RoutesTest(unittest.TestCase):
    def assert_gateway_error(self, body, code, message):
        payload = json.loads(body)
        self.assertEqual(UUID(payload["request_id"]).version, 4)
        self.assertEqual(payload["output"], {
            "code": code,
            "message": f"[happyoyster-sdk-demo-python] {message}",
            "data": {},
        })

    def setUp(self):
        self._servers = []

    def tearDown(self):
        for server in self._servers:
            stop_test_server(server)

    def start_server(self, fetch_impl, logger=None):
        server, base_url = start_test_server(fetch_impl, logger)
        self._servers.append(server)
        return base_url

    def assert_proxy_mapping(
        self, *, request_path, expected_url, method="GET", body=None, expected_body=None
    ):
        fetch = RecordingFetch(response=json_response({"code": 0, "data": "ok"}))
        base_url = self.start_server(fetch)

        headers = {"X-Happy-Oyster-Mode": "2"}
        if body is not None:
            headers["content-type"] = "application/json"
        status, response_body = http_request(
            f"{base_url}{request_path}", method=method, body=body, headers=headers
        )

        self.assertEqual(status, 200)
        self.assertEqual(json.loads(response_body), {"code": 0, "data": "ok"})

        call = fetch.last_call
        self.assertEqual(call["url"], expected_url)
        self.assertEqual(call["method"], method)
        self.assertEqual(call["headers"]["authorization"], "Bearer sk-test")
        if expected_body is None:
            self.assertIsNone(call["body"])
        else:
            self.assertEqual(call["body"].decode("utf-8"), expected_body)

    def test_get_worlds_maps_to_openapi_worlds_list(self):
        fetch = RecordingFetch(response=json_response({"code": 0, "data": []}))
        base_url = self.start_server(fetch)

        status, body = http_request(
            f"{base_url}/server-api/worlds?page=1&filter=a%20b&mode=2"
        )

        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"code": 0, "data": []})
        call = fetch.last_call
        self.assertEqual(
            call["url"],
            "https://example.test/api/v2/apps/happyoyster-1.0-directing/openapi/v1/worlds?page=1&filter=a%20b&mode=2",
        )
        self.assertEqual(call["method"], "GET")
        self.assertIsNone(call["body"])

    def test_bailian_business_error_passes_through(self):
        upstream_body = {
            "request_id": "upstream-request-id",
            "output": {"code": 400000, "message": "Bailian validation failed", "data": {}},
        }
        base_url = self.start_server(RecordingFetch(response=json_response(upstream_body)))
        status, body = http_request(f"{base_url}/server-api/worlds?mode=2")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), upstream_body)

    def test_post_worlds_maps_to_openapi_world_creation(self):
        fetch = RecordingFetch(response=json_response({"code": 0, "data": {"id": 1}}))
        base_url = self.start_server(fetch)
        request_body = b'{"mode":2,"title":"oyster"}'

        status, body = http_request(
            f"{base_url}/server-api/worlds",
            method="POST",
            body=request_body,
            headers={"content-type": "application/json"},
        )

        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"code": 0, "data": {"id": 1}})
        call = fetch.last_call
        self.assertEqual(
            call["url"],
            "https://example.test/api/v2/apps/happyoyster-1.0-directing/openapi/v1/worlds",
        )
        self.assertEqual(call["body"], request_body)

    def test_post_worlds_preserves_request_body_bytes(self):
        body = b'{\n  "mode": 2,\n  "prompt": "oyster"\n}'
        self.assert_proxy_mapping(
            request_path="/server-api/worlds",
            expected_url=(
                "https://example.test/api/v2/apps/happyoyster-1.0-directing"
                "/openapi/v1/worlds"
            ),
            method="POST",
            body=body,
            expected_body=body.decode("utf-8"),
        )

    def test_world_creation_routes_each_mode(self):
        names = {
            1: "happyoyster-1.5-adventure",
            2: "happyoyster-1.0-directing",
            3: "happyoyster-1.0-acting",
        }
        fetch = RecordingFetch(response=json_response({"code": 0, "data": {}}))
        base_url = self.start_server(fetch)
        for mode, name in names.items():
            status, _ = http_request(
                f"{base_url}/server-api/worlds",
                method="POST",
                body=json.dumps({"mode": mode}).encode("utf-8"),
                headers={"content-type": "application/json"},
            )
            self.assertEqual(status, 200)
            self.assertEqual(
                fetch.last_call["url"],
                f"https://example.test/api/v2/apps/{name}/openapi/v1/worlds",
            )

    def test_list_and_follow_up_route_by_mode(self):
        fetch = RecordingFetch(response=json_response({"code": 0, "data": {}}))
        base_url = self.start_server(fetch)
        status, _ = http_request(f"{base_url}/server-api/worlds?page=1&mode=3")
        self.assertEqual(status, 200)
        self.assertIn("happyoyster-1.0-acting", fetch.last_call["url"])
        status, _ = http_request(
            f"{base_url}/server-api/travels?page=1",
            headers={"X-Happy-Oyster-Mode": "1"},
        )
        self.assertEqual(status, 200)
        self.assertIn("happyoyster-1.5-adventure", fetch.last_call["url"])
        self.assertNotIn("x-happy-oyster-mode", fetch.last_call["headers"])

    def test_missing_and_conflicting_modes_are_rejected_locally(self):
        fetch = RecordingFetch(error=AssertionError("invalid mode reached upstream"))
        base_url = self.start_server(fetch)
        for path, headers in (
            ("/server-api/worlds", {}),
            ("/server-api/worlds?mode=1&mode=2", {}),
            ("/server-api/worlds?mode=1", {"X-Happy-Oyster-Mode": "2"}),
            ("/server-api/worlds?mode=1.9", {}),
        ):
            status, body = http_request(f"{base_url}{path}", headers=headers)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["output"]["code"], "PARAM_INVALID")
        self.assertEqual(fetch.calls, [])

    def test_explicit_null_body_mode_conflicts_with_header(self):
        fetch = RecordingFetch(error=AssertionError("invalid mode reached upstream"))
        base_url = self.start_server(fetch)
        status, body = http_request(
            f"{base_url}/server-api/worlds",
            method="POST",
            body=b'{"mode":null}',
            headers={"content-type": "application/json", "X-Happy-Oyster-Mode": "2"},
        )
        self.assertEqual(status, 200)
        self.assert_gateway_error(body, "PARAM_INVALID", "Request mode must be 1, 2, or 3")
        self.assertEqual(fetch.calls, [])

    def test_adventure_15_routes_the_whole_lifecycle_and_strips_routing_headers(self):
        model = "happyoyster-1.5-adventure"
        headers = {"X-Happy-Oyster-Mode": "1"}
        fetch = RecordingFetch(response=json_response({"code": 0}))
        base_url = self.start_server(fetch)
        for path, body in (
            ("worlds", {"mode": 1, "model": model, "resolution": "720p"}),
            ("worlds", {"mode": 1}),
            (f"worlds?mode=1&page=1&model={model}", None),
            ("worlds/build-status?encryptedWorldId=W", None),
            ("worlds/detail?encryptedWorldId=W", None),
            ("travel-credential", {"encryptedWorldId": "W"}),
            (f"travels?page=1&model={model}", None),
            ("travels/artifacts?encryptedTravelId=T", None),
            ("worlds/delete", {"encryptedWorldId": "W"}),
        ):
            with self.subTest(path=path):
                _, response, response_headers = http_request_with_headers(
                    f"{base_url}/server-api/{path}",
                    method="POST" if body else "GET",
                    headers=headers,
                    body=json.dumps(body).encode() if body else None,
                )
                self.assertEqual(json.loads(response), {"code": 0})
                self.assertEqual(response_headers.get("Cache-Control"), "no-store")
                self.assertEqual(response_headers.get("X-Happy-Oyster-Model"), model)
                call = fetch.last_call
                self.assertEqual(call["body"], json.dumps(body).encode() if body else None)
                upstream = "worlds/get-travel-credential" if path == "travel-credential" else path
                self.assertEqual(
                    call["url"],
                    f"https://example.test/api/v2/apps/{model}/openapi/v1/{upstream}",
                )
                self.assertNotIn("x-happy-oyster-mode", call["headers"])
                self.assertNotIn("x-happy-oyster-model", call["headers"])

    def test_list_model_filters_and_trusted_route_echo(self):
        model = "happyoyster-1.5-adventure"
        response = json_response({})
        response.headers = {"X-Happy-Oyster-Model": "untrusted"}
        fetch = RecordingFetch(response=response)
        base_url = self.start_server(fetch)
        for path, headers in (
            ("worlds?mode=1", {}),
            (f"worlds?mode=1&model={model}", {}),
            (f"travels?model={model}", {"X-Happy-Oyster-Mode": "1"}),
            (f"worlds?mode=1&model={model}&model={model}", {"X-Happy-Oyster-Model": model}),
        ):
            _, _, received = http_request_with_headers(
                f"{base_url}/server-api/{path}", headers=headers
            )
            self.assertEqual(received.get("X-Happy-Oyster-Model"), model)
            self.assertEqual(
                fetch.last_call["url"],
                f"https://example.test/api/v2/apps/{model}/openapi/v1/{path}",
            )
        for mode in (2, 3):
            _, _, received = http_request_with_headers(f"{base_url}/server-api/worlds?mode={mode}")
            self.assertNotIn("X-Happy-Oyster-Model", received)

    def test_conflicting_and_invalid_list_models_never_reach_upstream(self):
        fetch = RecordingFetch(error=AssertionError("invalid filter reached upstream"))
        base_url = self.start_server(fetch)
        model = "happyoyster-1.5-adventure"
        for path in ("worlds", "travels"):
            for query, header in (
                (f"model={model}&model=other-model", None),
                (f"model={model}", "other-model"),
                ("model=", None),
                ("model=other", None),
            ):
                headers = {"X-Happy-Oyster-Mode": "1"}
                if header:
                    headers["X-Happy-Oyster-Model"] = header
                _, data, received = http_request_with_headers(
                    f"{base_url}/server-api/{path}?{query}", headers=headers
                )
                self.assertNotIn("X-Happy-Oyster-Model", received)
                self.assertEqual(json.loads(data)["output"]["code"], "PARAM_INVALID")
        _, data = http_request(f"{base_url}/server-api/travels?mode=1&model={model}")
        self.assertEqual(json.loads(data)["output"]["code"], "PARAM_INVALID")
        self.assertEqual(fetch.calls, [])

    def test_repeated_routing_headers_must_agree(self):
        fetch = RecordingFetch(response=json_response({"output": {"code": 0}}))
        base_url = self.start_server(fetch)
        model = "happyoyster-1.5-adventure"
        for mode, app, expected in (
            ("1", model, 0),
            ("2", model, "PARAM_INVALID"),
            ("1", "other", "PARAM_INVALID"),
        ):
            conn = HTTPConnection(base_url.removeprefix("http://"), timeout=5)
            try:
                conn.putrequest("GET", "/server-api/worlds")
                conn.putheader("X-Happy-Oyster-Mode", "1")
                conn.putheader("X-Happy-Oyster-Mode", mode)
                conn.putheader("X-Happy-Oyster-Model", model)
                conn.putheader("X-Happy-Oyster-Model", app)
                conn.endheaders()
                self.assertEqual(json.loads(conn.getresponse().read())["output"]["code"], expected)
            finally:
                conn.close()
        self.assertEqual(len(fetch.calls), 1)

    def test_invalid_creation_payloads_reach_upstream_unchanged_only_with_a_valid_route(self):
        fetch = RecordingFetch(response=json_response({"output": {"code": 400000}}))
        url = self.start_server(fetch) + "/server-api/worlds"
        for body in (b"{", b"{}", b"[]"):
            _, missing = http_request(url, method="POST", body=body)
            self.assertEqual(json.loads(missing)["output"]["code"], "PARAM_INVALID")
            _, routed = http_request(
                url, method="POST", body=body, headers={"X-Happy-Oyster-Mode": "1"}
            )
            self.assertEqual(json.loads(routed)["output"]["code"], 400000)
            self.assertEqual([call["body"] for call in fetch.calls], [body])
            fetch.calls.clear()

    def test_adventure_creation_accepts_the_exact_model_without_a_mode(self):
        model = "happyoyster-1.5-adventure"
        fetch = RecordingFetch(response=json_response({}))
        base_url = self.start_server(fetch)
        _, _, received = http_request_with_headers(
            f"{base_url}/server-api/worlds",
            method="POST",
            body=json.dumps({"model": model}).encode(),
        )
        self.assertEqual(received.get("X-Happy-Oyster-Model"), model)
        self.assertEqual(
            fetch.last_call["url"],
            f"https://example.test/api/v2/apps/{model}/openapi/v1/worlds",
        )

    def test_conflicting_or_invalid_models_never_reach_upstream(self):
        fetch = RecordingFetch(error=AssertionError("invalid model reached upstream"))
        base_url = self.start_server(fetch)
        model = "happyoyster-1.5-adventure"
        invalid = "Unsupported model for the requested mode"
        for mode, header, body in (
            (1, model, {"model": "other-model"}),
            (2, model, None),
            (3, None, {"model": model}),
            (1, "unknown", None),
            (1, "happyoyster-1.0-directing", None),
            (1, None, {"model": None}),
            (1, None, {"model": "../other-app"}),
        ):
            headers = {"X-Happy-Oyster-Mode": str(mode)}
            if header:
                headers["X-Happy-Oyster-Model"] = header
            _, response = http_request(
                f"{base_url}/server-api/worlds",
                method="POST" if body else "GET",
                headers=headers,
                body=json.dumps(body).encode() if body else None,
            )
            self.assert_gateway_error(response, "PARAM_INVALID", invalid)
        self.assertEqual(fetch.calls, [])

    def test_post_worlds_forwards_first_frame_fields(self):
        request_body = {
            "mode": 1,
            "model": "happyoyster-1.5-adventure",
            "resolution": "720p",
            "async": True,
            "perspective": "first_person",
            "prompt": "A neon oyster market at night",
            "uploadMode": "first_frame",
            "firstFrameImage": {
                "url": "https://cdn.example.com/landscape.jpg",
                "referenceType": "default",
            },
        }

        upstream = {"output": {"code": 0, "data": {"encryptedWorldId": "world-1", "model": request_body["model"]}}}
        fetch = RecordingFetch(response=json_response(upstream))
        base_url = self.start_server(fetch)

        status, body = http_request(
            f"{base_url}/server-api/worlds",
            method="POST",
            body=json.dumps(request_body).encode("utf-8"),
            headers={"content-type": "application/json"},
        )

        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), upstream)
        call = fetch.last_call
        self.assertEqual(json.loads(call["body"].decode("utf-8")), request_body)
        self.assertEqual(
            call["url"],
            "https://example.test/api/v2/apps/happyoyster-1.5-adventure/openapi/v1/worlds",
        )

    def test_post_worlds_forwards_scriptlist_base64_image_refs(self):
        request_body = {
            "mode": 2,
            "async": True,
            "creationModel": "scriptlist",
            "resolution": "720p",
            "firstFrameImage": {
                "base64": "data:image/png;base64,iVBORw0KGgo=",
            },
            "scriptList": {
                "synopsis": "A rainy neon street.",
                "subjects": [
                    {
                        "label": "[character_1]",
                        "type": "character",
                        "refImage": {
                            "base64": "UkVGX0lNQUdF",
                            "referenceType": "default",
                        },
                    }
                ],
                "acts": [
                    {
                        "turn": 1,
                        "content": "[character_1] looks at the rain.",
                    }
                ],
            },
        }
        fetch = RecordingFetch(response=json_response({"code": 0, "data": {"id": 1}}))
        base_url = self.start_server(fetch)

        status, _ = http_request(
            f"{base_url}/server-api/worlds",
            method="POST",
            body=json.dumps(request_body).encode("utf-8"),
            headers={"content-type": "application/json"},
        )

        self.assertEqual(status, 200)
        self.assertEqual(
            json.loads(fetch.last_call["body"].decode("utf-8")), request_body
        )

    def test_post_travel_credential_maps_to_get_travel_credential(self):
        self.assert_proxy_mapping(
            request_path="/server-api/travel-credential",
            expected_url=(
                "https://example.test/api/v2/apps/happyoyster-1.0-directing"
                "/openapi/v1/worlds/get-travel-credential"
            ),
            method="POST",
            body=b'{"encryptedWorldId":"ENC_WORLD"}',
            expected_body='{"encryptedWorldId":"ENC_WORLD"}',
        )

    def test_get_build_status_maps_to_openapi_build_status(self):
        self.assert_proxy_mapping(
            request_path="/server-api/worlds/build-status?encryptedWorldId=ENC_WORLD",
            expected_url=(
                "https://example.test/api/v2/apps/happyoyster-1.0-directing"
                "/openapi/v1/worlds/build-status?encryptedWorldId=ENC_WORLD"
            ),
        )

    def test_get_world_detail_maps_to_openapi_world_detail(self):
        self.assert_proxy_mapping(
            request_path="/server-api/worlds/detail?encryptedWorldId=ENC_WORLD",
            expected_url=(
                "https://example.test/api/v2/apps/happyoyster-1.0-directing"
                "/openapi/v1/worlds/detail?encryptedWorldId=ENC_WORLD"
            ),
        )

    def test_post_world_delete_maps_to_openapi_world_deletion(self):
        self.assert_proxy_mapping(
            request_path="/server-api/worlds/delete",
            expected_url=(
                "https://example.test/api/v2/apps/happyoyster-1.0-directing"
                "/openapi/v1/worlds/delete"
            ),
            method="POST",
            body=b'{"encryptedWorldId":"ENC_WORLD"}',
            expected_body='{"encryptedWorldId":"ENC_WORLD"}',
        )

    def test_get_travels_maps_to_openapi_travels_list(self):
        self.assert_proxy_mapping(
            request_path="/server-api/travels?page=1&pageSize=20",
            expected_url=(
                "https://example.test/api/v2/apps/happyoyster-1.0-directing"
                "/openapi/v1/travels?page=1&pageSize=20"
            ),
        )

    def test_get_artifacts_maps_to_openapi_artifacts(self):
        self.assert_proxy_mapping(
            request_path="/server-api/travels/artifacts?encryptedTravelId=ENC_TRAVEL",
            expected_url=(
                "https://example.test/api/v2/apps/happyoyster-1.0-directing"
                "/openapi/v1/travels/artifacts?encryptedTravelId=ENC_TRAVEL"
            ),
        )

    def test_post_update_script_maps_to_openapi_script_update(self):
        body = json.dumps(
            {
                "encryptedTravelId": "ENC_TRAVEL",
                "scriptList": {
                    "acts": [
                        {"turn": index + 1, "content": f"act {index + 1}"}
                        for index in range(45)
                    ]
                },
                "userAgent": "sdk-test/1.0",
            },
            separators=(",", ":"),
        ).encode("utf-8")
        self.assert_proxy_mapping(
            request_path="/server-api/travels/update-script",
            expected_url=(
                "https://example.test/api/v2/apps/happyoyster-1.0-directing"
                "/openapi/v1/travels/update-script"
            ),
            method="POST",
            body=body,
            expected_body=body.decode("utf-8"),
        )

    def test_temp_api_key_mints_temporary_dashscope_key(self):
        fetch = RecordingFetch(
            response=json_response({"token": "st-test", "expires_at": 1744080369})
        )
        base_url = self.start_server(fetch)

        status, body, headers = http_request_with_headers(
            f"{base_url}/server-api/temp-api-key?expire_in_seconds=1800", method="POST"
        )
        self.assertEqual(headers.get("Cache-Control"), "no-store")

        self.assertEqual(status, 200)
        self.assertEqual(
            json.loads(body), {"token": "st-test", "expires_at": 1744080369}
        )
        call = fetch.last_call
        self.assertEqual(
            call["url"], "https://example.test/api/v1/tokens?expire_in_seconds=1800"
        )
        self.assertEqual(call["method"], "POST")
        self.assertEqual(call["headers"]["authorization"], "Bearer sk-test")
        self.assertIsNone(call["body"])

    def test_temp_api_key_rejects_invalid_ttl_types_and_non_decimal_strings(self):
        fetch = RecordingFetch(error=AssertionError("invalid ttl must not call upstream"))
        url = self.start_server(fetch) + "/server-api/temp-api-key"
        for value in (0, 1801, True, [60], {}, "0x3c", "6e1", "6_0", "60.5"):
            with self.subTest(value=value):
                status, body = http_request(
                    url, method="POST", body=json.dumps({"expireInSeconds": value}).encode()
                )
                self.assertEqual(status, 200)
                self.assert_gateway_error(
                    body, "PARAM_INVALID", "expire_in_seconds must be an integer between 1 and 1800"
                )
        self.assertEqual(fetch.calls, [])

    def test_temp_api_key_ttl_uses_the_first_query_value_before_the_body(self):
        fetch = RecordingFetch(response=json_response({}))
        base_url = self.start_server(fetch)
        for query, value, expected in (
            ("", "060", "?expire_in_seconds=60"),
            ("", None, ""),
            ("?expire_in_seconds=", 30, ""),
            ("?expire_in_seconds=1&expire_in_seconds=60", 30, "?expire_in_seconds=1"),
        ):
            with self.subTest(query=query, value=value):
                _, body = http_request(
                    f"{base_url}/server-api/temp-api-key{query}",
                    method="POST",
                    body=json.dumps({"expire_in_seconds": value}).encode(),
                )
                self.assertEqual(json.loads(body), {})
                self.assertEqual(fetch.last_call["url"], f"https://example.test/api/v1/tokens{expected}")

    def test_temp_api_key_rejects_non_object_json_body(self):
        fetch = RecordingFetch(
            error=AssertionError("invalid body must not call upstream")
        )
        base_url = self.start_server(fetch)

        status, body = http_request(
            f"{base_url}/server-api/temp-api-key",
            method="POST",
            body=b"null",
            headers={"content-type": "application/json"},
        )

        self.assertEqual(status, 200)
        self.assert_gateway_error(body, "PARAM_INVALID", "request body must be a JSON object")
        self.assertEqual(fetch.calls, [])

    def test_unknown_path_returns_gateway_error(self):
        base_url = self.start_server(RecordingFetch(response=json_response({})))

        status, body = http_request(f"{base_url}/missing")

        self.assertEqual(status, 200)
        self.assert_gateway_error(body, "NOT_FOUND", "Not Found")

    def test_unknown_server_api_path_returns_gateway_error(self):
        fetch = RecordingFetch(error=AssertionError("unknown path must not call upstream"))
        base_url = self.start_server(fetch)

        status, body = http_request(f"{base_url}/server-api/typo")

        self.assertEqual(status, 200)
        self.assert_gateway_error(body, "NOT_FOUND", "Not Found")
        self.assertEqual(fetch.calls, [])

    def test_unsupported_method_returns_gateway_error(self):
        base_url = self.start_server(RecordingFetch(response=json_response({})))

        status, body = http_request(f"{base_url}/server-api/worlds", method="OPTIONS")

        self.assertEqual(status, 200)
        self.assert_gateway_error(body, "METHOD_NOT_ALLOWED", "Method Not Allowed")

    def test_upstream_failure_returns_gateway_error(self):
        fetch = RecordingFetch(error=RuntimeError("private-upstream-detail"))
        logger = Mock()
        base_url = self.start_server(fetch, logger)
        status, body, headers = http_request_with_headers(
            f"{base_url}/server-api/worlds?mode=1&filter=private-value"
        )

        self.assertEqual(status, 200)
        self.assert_gateway_error(body, "UPSTREAM_ERROR", "Upstream OpenAPI request failed")
        self.assertNotIn("X-Happy-Oyster-Model", headers)
        self.assertIn("UPSTREAM_ERROR", str(logger.mock_calls))
        self.assertNotIn("private-", str(logger.mock_calls))


if __name__ == "__main__":
    unittest.main()
