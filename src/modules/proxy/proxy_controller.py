"""Convert HTTP requests into normalized proxy requests and forward them through the Bailian provider."""

import json
from dataclasses import dataclass
from typing import Mapping, Optional
from urllib.parse import parse_qs

from ...config import ADVENTURE_15, MODELS_BY_MODE
from ...lib.gateway_error import GatewayError
from ...lib.http_utils import TEXT_CONTENT_TYPE, send_body
from ...lib.request_body import read_request_body
from ..providers.bailian_app_provider import call_bailian_app


@dataclass(frozen=True)
class ProxyRequest:
    method: str
    path: str
    search: str
    headers: Mapping[str, str]
    body: Optional[bytes]
    model: str


def _normalize_mode(value):
    try:
        mode = float(value) if not isinstance(value, bool) else None
    except (TypeError, ValueError):
        mode = None
    if mode not in (1, 2, 3):
        raise GatewayError("PARAM_INVALID", "Request mode must be 1, 2, or 3")
    return int(mode)


def _creation_fields(body):
    try:
        parsed = json.loads(body)
    except (ValueError, UnicodeDecodeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _resolve_model(handler, url, upstream_path, body):
    is_worlds = upstream_path == "/openapi/v1/worlds"
    is_create = is_worlds and handler.command == "POST"
    creation = _creation_fields(body) if is_create and body else {}
    candidates = handler.headers.get_all("X-Happy-Oyster-Mode") or []
    headers = handler.headers.get_all("X-Happy-Oyster-Model")
    models = [", ".join(headers)] if headers else []
    if "mode" in creation:
        candidates.append(creation["mode"])
    if "model" in creation:
        models.append(creation["model"])
    if handler.command == "GET" and (is_worlds or upstream_path == "/openapi/v1/travels"):
        query = parse_qs(url.query, keep_blank_values=True)
        if is_worlds:
            candidates.extend(query.get("mode", []))
        models.extend(query.get("model", []))

    if any(value != models[0] for value in models):
        raise GatewayError("PARAM_INVALID", "Request model values must match")
    modes = [_normalize_mode(value) for value in candidates]
    if is_create and not modes and models and models[0] == ADVENTURE_15:
        modes.append(1)
    if not modes:
        raise GatewayError(
            "PARAM_INVALID",
            "Requests require mode 1, 2, or 3 in the request or x-happy-oyster-mode",
        )
    if any(mode != modes[0] for mode in modes):
        raise GatewayError("PARAM_INVALID", "Request mode values must match")
    allowed = MODELS_BY_MODE[modes[0]]
    model = models[0] if models else allowed[0]
    if model not in allowed:
        raise GatewayError("PARAM_INVALID", "Unsupported model for the requested mode")
    return model


def handle_proxy(handler, *, config, fetch_impl, url, upstream_path):
    body = read_request_body(handler)
    proxy_request = ProxyRequest(
        method=handler.command,
        path=upstream_path,
        search=f"?{url.query}" if url.query else "",
        headers=handler.headers,
        body=body,
        model=_resolve_model(handler, url, upstream_path, body),
    )

    upstream = call_bailian_app(proxy_request, config=config, fetch_impl=fetch_impl)
    headers = {}
    if proxy_request.model == ADVENTURE_15:
        headers["X-Happy-Oyster-Model"] = proxy_request.model
    send_body(
        handler,
        upstream.status_code,
        upstream.body,
        content_type=upstream.content_type or TEXT_CONTENT_TYPE,
        headers=headers,
    )
