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

        headers = {"X-Happy-Oyster-Model": "happyoyster-1.0-directing"}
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
        self.assert_proxy_mapping(
            request_path="/server-api/worlds?page=1&filter=a%20b",
            expected_url=(
                "https://example.test/api/v2/apps/happyoyster-1.0-directing"
                "/openapi/v1/worlds?page=1&filter=a%20b"
            ),
        )

    def test_upstream_errors_preserve_status_and_payload_but_echo_the_selected_app(self):
        model = "happyoyster-1.0-acting"
        payload = {
            "request_id": "upstream-request-id",
            "output": {"code": 400000, "message": "Bailian validation failed", "data": {}},
        }
        fetch = RecordingFetch()
        url = self.start_server(fetch) + "/server-api/worlds"
        for status in (200, 403):
            fetch.response = json_response(payload, status_code=status)
            fetch.response.headers = {"X-Happy-Oyster-Model": "untrusted"}
            received, body, headers = http_request_with_headers(
                url, headers={"X-Happy-Oyster-Model": model}
            )
            self.assertEqual(received, status)
            self.assertEqual(body, fetch.response.body)
            self.assertEqual(headers.get("X-Happy-Oyster-Model"), model)

    def test_all_apps_route_the_whole_lifecycle_by_header_only(self):
        fetch = RecordingFetch(response=json_response({"code": 0}))
        base_url = self.start_server(fetch)
        for model in (
            "happyoyster-1.0-adventure",
            "happyoyster-1.5-adventure",
            "happyoyster-1.0-directing",
            "happyoyster-1.0-acting",
        ):
            for path, body in (
                ("worlds", {"prompt": "oyster"}),
                ("worlds?page=1", None),
                (f"worlds?page=1&model={model}", None),
                ("worlds/build-status?encryptedWorldId=W", None),
                ("worlds/detail?encryptedWorldId=W", None),
                ("travel-credential", {"encryptedWorldId": "W"}),
                ("travels?page=1", None),
                (f"travels?page=1&model={model}", None),
                ("travels/artifacts?encryptedTravelId=T", None),
                ("worlds/delete", {"encryptedWorldId": "W"}),
            ):
                with self.subTest(model=model, path=path):
                    data = json.dumps(body).encode() if body else None
                    _, response, headers = http_request_with_headers(
                        f"{base_url}/server-api/{path}",
                        method="POST" if body else "GET",
                        headers={"X-Happy-Oyster-Model": model},
                        body=data,
                    )
                    self.assertEqual(json.loads(response), {"code": 0})
                    self.assertEqual(headers.get("Cache-Control"), "no-store")
                    self.assertEqual(headers.get("X-Happy-Oyster-Model"), model)
                    call = fetch.last_call
                    self.assertEqual(call["body"], data)
                    upstream = "worlds/get-travel-credential" if path == "travel-credential" else path
                    self.assertEqual(
                        call["url"],
                        f"https://example.test/api/v2/apps/{model}/openapi/v1/{upstream}",
                    )
                    self.assertNotIn("x-happy-oyster-model", call["headers"])

    def test_model_header_is_required_even_with_body_query_or_legacy_headers(self):
        fetch = RecordingFetch(error=AssertionError("missing header reached upstream"))
        base_url = self.start_server(fetch)
        for path, body, headers in (
            ("worlds", b'{"model":"happyoyster-1.5-adventure"}', {}),
            ("worlds", b'{"mode":1}', {}),
            ("worlds", b"{", {}),
            ("worlds?model=happyoyster-1.0-adventure&mode=1", None, {}),
            ("travels?model=happyoyster-1.0-directing", None, {}),
            ("travel-credential", b'{"encryptedWorldId":"W"}', {"X-Happy-Oyster-Mode": "1"}),
            ("worlds/detail?encryptedWorldId=W", None, {}),
        ):
            with self.subTest(path=path):
                status, data, received = http_request_with_headers(
                    f"{base_url}/server-api/{path}",
                    method="POST" if body else "GET",
                    headers=headers,
                    body=body,
                )
                self.assertEqual(status, 200)
                self.assert_gateway_error(data, "PARAM_INVALID", "X-Happy-Oyster-Model is required")
                self.assertNotIn("X-Happy-Oyster-Model", received)
        self.assertEqual(fetch.calls, [])

    def test_query_and_body_pass_through_without_routing_or_validation(self):
        fetch = RecordingFetch(response=json_response({"output": {"code": 400000}}))
        base_url = self.start_server(fetch)
        app = "happyoyster-1.5-adventure"
        for path, body in (
            ("worlds?mode=3&model=other&model=&filter=a%20b", None),
            ("travels?model=happyoyster-1.0-adventure", None),
            ("worlds", b'{\n  "mode": 3, "model": "other"\n}'),
            ("worlds", b"{"),
            ("worlds", b"[]"),
            ("worlds", b'{"mode":null,"model":null}'),
        ):
            with self.subTest(path=path, body=body):
                _, data, headers = http_request_with_headers(
                    f"{base_url}/server-api/{path}",
                    method="POST" if body else "GET",
                    body=body,
                    headers={"X-Happy-Oyster-Model": app, "X-Happy-Oyster-Mode": "2"},
                )
                self.assertEqual(json.loads(data)["output"]["code"], 400000)
                self.assertEqual(headers.get("X-Happy-Oyster-Model"), app)
                call = fetch.last_call
                self.assertEqual(call["body"], body)
                self.assertEqual(
                    call["url"], f"https://example.test/api/v2/apps/{app}/openapi/v1/{path}"
                )
                self.assertNotIn("x-happy-oyster-mode", call["headers"])
                self.assertNotIn("x-happy-oyster-model", call["headers"])

    def test_model_header_requires_an_exact_supported_app_id(self):
        fetch = RecordingFetch(error=AssertionError("invalid header reached upstream"))
        url = self.start_server(fetch) + "/server-api/worlds"
        for value in (
            "",
            "1",
            "adventure",
            "happyoyster-1.5-acting",
            "../other-app",
            "happyoyster-1.0-adventure/other",
            "happyoyster-1.0-adventure, happyoyster-1.5-adventure",
        ):
            with self.subTest(value=value):
                status, body, headers = http_request_with_headers(
                    url,
                    method="POST",
                    body=b'{"model":"happyoyster-1.5-adventure"}',
                    headers={"X-Happy-Oyster-Model": value},
                )
                self.assertEqual(status, 200)
                self.assert_gateway_error(
                    body, "PARAM_INVALID", "Unsupported or conflicting X-Happy-Oyster-Model"
                )
                self.assertNotIn("X-Happy-Oyster-Model", headers)
        self.assertEqual(fetch.calls, [])

    def test_rejected_post_closes_connection_before_reading_the_image(self):
        fetch = RecordingFetch(response=json_response({"output": {"code": 0}}))
        base_url = self.start_server(fetch)
        conn = HTTPConnection(base_url.removeprefix("http://"), timeout=5)
        self.addCleanup(conn.close)
        path = "/server-api/worlds"
        conn.putrequest("POST", path)
        conn.putheader("Content-Length", str(10 * 1024 * 1024))
        conn.endheaders()
        response = conn.getresponse()
        self.assert_gateway_error(
            response.read(), "PARAM_INVALID", "X-Happy-Oyster-Model is required"
        )
        self.assertTrue(response.will_close)
        self.assertEqual(fetch.calls, [])

        conn.request("GET", path, headers={"X-Happy-Oyster-Model": "happyoyster-1.5-adventure"})
        self.assertEqual(json.loads(conn.getresponse().read())["output"]["code"], 0)
        self.assertEqual(len(fetch.calls), 1)

    def test_repeated_model_headers_must_agree(self):
        fetch = RecordingFetch(response=json_response({"output": {"code": 0}}))
        base_url = self.start_server(fetch)
        model = "happyoyster-1.5-adventure"
        for app, expected in (
            (model, 0),
            ("happyoyster-1.0-adventure", "PARAM_INVALID"),
            ("other", "PARAM_INVALID"),
        ):
            conn = HTTPConnection(base_url.removeprefix("http://"), timeout=5)
            try:
                conn.putrequest("GET", "/server-api/worlds")
                conn.putheader("X-Happy-Oyster-Model", model)
                conn.putheader("x-happy-oyster-model", app)
                conn.endheaders()
                response = conn.getresponse()
                self.assertEqual(json.loads(response.read())["output"]["code"], expected)
                self.assertEqual(
                    response.getheader("X-Happy-Oyster-Model"), model if expected == 0 else None
                )
            finally:
                conn.close()
        self.assertEqual(len(fetch.calls), 1)

    def test_post_worlds_forwards_first_frame_fields(self):
        request_body = {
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

        upstream = {
            "output": {
                "code": 0,
                "data": {"encryptedWorldId": "world-1", "model": "happyoyster-1.5-adventure"},
            }
        }
        fetch = RecordingFetch(response=json_response(upstream))
        base_url = self.start_server(fetch)

        status, body = http_request(
            f"{base_url}/server-api/worlds",
            method="POST",
            body=json.dumps(request_body).encode("utf-8"),
            headers={
                "content-type": "application/json",
                "X-Happy-Oyster-Model": "happyoyster-1.5-adventure",
            },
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
            headers={
                "content-type": "application/json",
                "X-Happy-Oyster-Model": "happyoyster-1.0-directing",
            },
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
        self.assertNotIn("X-Happy-Oyster-Model", headers)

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

    def test_temp_api_key_ignores_model_header_and_does_not_echo_it(self):
        fetch = RecordingFetch(response=json_response({"token": "st-test"}))
        url = self.start_server(fetch) + "/server-api/temp-api-key"
        _, body, headers = http_request_with_headers(
            url, method="POST", headers={"X-Happy-Oyster-Model": "happyoyster-1.5-adventure"}
        )
        self.assertEqual(json.loads(body), {"token": "st-test"})
        self.assertEqual(fetch.last_call["url"], "https://example.test/api/v1/tokens")
        self.assertNotIn("x-happy-oyster-model", fetch.last_call["headers"])
        self.assertNotIn("X-Happy-Oyster-Model", headers)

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
            f"{base_url}/server-api/worlds?filter=private-value",
            headers={"X-Happy-Oyster-Model": "happyoyster-1.5-adventure"},
        )

        self.assertEqual(status, 200)
        self.assert_gateway_error(body, "UPSTREAM_ERROR", "Upstream OpenAPI request failed")
        self.assertNotIn("X-Happy-Oyster-Model", headers)
        self.assertIn("UPSTREAM_ERROR", str(logger.mock_calls))
        self.assertNotIn("private-", str(logger.mock_calls))


if __name__ == "__main__":
    unittest.main()
