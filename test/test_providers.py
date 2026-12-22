import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from src.lib.upstream_client import UpstreamRequestError, fetch_upstream
from src.modules.providers.bailian_app_provider import call_bailian_app
from src.modules.proxy.proxy_controller import ProxyRequest

from .helpers import RecordingFetch, json_response, test_config


class BailianProviderTest(unittest.TestCase):
    def test_prefixes_app_path_and_strips_internal_gateway_headers(self):
        body = b'{"title":"oyster"}'
        fetch = RecordingFetch(response=json_response({"code": 0}))

        call_bailian_app(
            ProxyRequest(
                method="POST",
                path="/openapi/v1/worlds",
                search="?dry_run=true",
                headers={
                    "accept-encoding": "gzip, deflate, br",
                    "content-type": "application/json",
                    "Accept": "application/json",
                    "User-Agent": "demo-client",
                    "Cookie": "client-cookie",
                    "Authorization": "client-credential",
                    "X-Api-Key": "client-key",
                    "X-Forwarded-For": "client-address",
                    "x-dashscope-uid": "must-not-forward",
                    "x-dashscope-inner-entity-id": "must-not-forward",
                    "x-ho-uid": "must-not-forward",
                },
                body=body,
                app_id="happyoyster-1.0-directing",
            ),
            config=test_config(),
            fetch_impl=fetch,
        )

        call = fetch.last_call
        self.assertEqual(
            call["url"],
            "https://example.test/api/v2/apps/happyoyster-1.0-directing/openapi/v1/worlds?dry_run=true",
        )
        self.assertEqual(call["method"], "POST")
        self.assertEqual(call["headers"]["authorization"], "Bearer sk-test")
        self.assertEqual(call["headers"]["accept-encoding"], "identity")
        self.assertEqual(call["headers"]["content-type"], "application/json")
        self.assertEqual(call["headers"]["accept"], "application/json")
        self.assertEqual(call["headers"]["user-agent"], "demo-client")
        self.assertNotIn("cookie", call["headers"])
        self.assertNotIn("x-api-key", call["headers"])
        self.assertNotIn("x-forwarded-for", call["headers"])
        self.assertNotIn("x-dashscope-uid", call["headers"])
        self.assertNotIn("x-dashscope-inner-entity-id", call["headers"])
        self.assertNotIn("x-ho-uid", call["headers"])
        self.assertEqual(call["body"], body)
        self.assertEqual(call["timeout_ms"], 1_000)

    def test_real_upstream_transport_refuses_redirects_but_preserves_http_errors(self):
        paths = []

        class Upstream(BaseHTTPRequestHandler):
            def do_GET(self):
                paths.append(self.path)
                if self.path == "/redirect":
                    self.send_response_only(302)
                    self.send_header("Location", "/unexpected")
                else:
                    self.send_response_only(403)
                self.end_headers()
                self.wfile.write(b"denied")

        with HTTPServer(("127.0.0.1", 0), Upstream) as server:
            thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
            thread.start()
            origin = f"http://127.0.0.1:{server.server_port}"
            try:
                with self.assertRaises(UpstreamRequestError):
                    fetch_upstream(origin=origin, path="/redirect", timeout_ms=1000)
                denied = fetch_upstream(origin=origin, path="/denied", timeout_ms=1000)
                self.assertEqual((denied.status_code, denied.body), (403, b"denied"))
                self.assertEqual(paths, ["/redirect", "/denied"])
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
