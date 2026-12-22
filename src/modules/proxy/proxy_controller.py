"""Select a Bailian App by header and forward the original query and body."""

from dataclasses import dataclass
from typing import Mapping, Optional

from ...config import ALLOWED_APP_IDS
from ...lib.gateway_error import GatewayError
from ...lib.http_utils import TEXT_CONTENT_TYPE, send_body
from ...lib.request_body import read_request_body
from ..providers.bailian_app_provider import call_bailian_app

MODEL_HEADER = "X-Happy-Oyster-Model"


@dataclass(frozen=True)
class ProxyRequest:
    method: str
    path: str
    search: str
    headers: Mapping[str, str]
    body: Optional[bytes]
    app_id: str


def _resolve_app_id(headers):
    app_ids = headers.get_all(MODEL_HEADER)
    if not app_ids:
        raise GatewayError("PARAM_INVALID", f"{MODEL_HEADER} is required")

    app_id = app_ids[0]
    if app_id not in ALLOWED_APP_IDS or any(value != app_id for value in app_ids):
        raise GatewayError("PARAM_INVALID", f"Unsupported or conflicting {MODEL_HEADER}")
    return app_id


def handle_proxy(handler, *, config, fetch_impl, url, upstream_path):
    app_id = _resolve_app_id(handler.headers)
    proxy_request = ProxyRequest(
        method=handler.command,
        path=upstream_path,
        search=f"?{url.query}" if url.query else "",
        headers=handler.headers,
        body=read_request_body(handler),
        app_id=app_id,
    )

    upstream = call_bailian_app(proxy_request, config=config, fetch_impl=fetch_impl)
    send_body(
        handler,
        upstream.status_code,
        upstream.body,
        content_type=upstream.content_type or TEXT_CONTENT_TYPE,
        headers={MODEL_HEADER: app_id},
    )
