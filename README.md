# Happy Oyster SDK Demo Python

**English** | [简体中文](docs/zh/README.md)

A Python reference implementation for the third-party server used with the client SDK (App / Web). Production third-party servers may use any server-side language. It shows how the third-party server uses the main `DASHSCOPE_API_KEY` for management and server-only APIs, then returns both credentials required by the client: a temporary API Key (`token`) and a one-time Travel `ticket`.

This repository exposes only the `/server-api/*` sample endpoints. The server creates and manages Worlds, exchanges credentials, and queries Travel history and artifacts. The client SDK uses the temporary API Key and ticket to enter a Travel, establish RTC / playback, and perform runtime controls through `/openapi/v1/*`.

## Requirements

- Python `>= 3.9`
- Bailian API Host: injected via the `BAILIAN_API_HOST` env var. Use the bare host shown on the API Key page of the Bailian console
- Bailian main API Key: injected via the `DASHSCOPE_API_KEY` env var

The API Host must be used with an API Key from the same account and region; otherwise the gateway may return `AccessDenied` or `401`. API Keys are region-specific and cannot be used across regions.

The project has no runtime dependencies and uses only the Python standard library; just start it.

## Quick Start

Set the Bailian API Host and main API Key before starting. See `.env.example` for all supported variables; the demo does not read `.env` files automatically:

```bash
export BAILIAN_API_HOST='your-api-host.maas.aliyuncs.com'
export DASHSCOPE_API_KEY='sk-...'
python3 server.py
```

Use this demo only for local integration testing or controlled environments. For production, add business authentication in front of `/server-api/*`; do not expose an unauthenticated demo directly to the public internet or untrusted clients.

Default listen address:

```text
http://127.0.0.1:3000
```

Switch the local port via `PORT`:

```bash
PORT=3100 python3 server.py
```

For the Android Debug build, keep the default local binding. Connect the device over USB with debugging enabled, run `adb reverse tcp:3000 tcp:3000` and set the gateway URL to `http://127.0.0.1:3000/server-api`. Release builds require an HTTPS gateway.

For Wi-Fi testing, use the following settings only on an isolated, trusted network. Binding to `0.0.0.0` allows other devices that can reach this port to request temporary keys.

```bash
HOST=0.0.0.0 python3 server.py
HOST=0.0.0.0 PORT=3100 python3 server.py
ipconfig getifaddr en0
```

Assuming the computer's Wi-Fi IP is `192.168.1.23`, the phone accesses:

```text
http://192.168.1.23:3000/server-api
http://192.168.1.23:3100/server-api
```

The phone talks directly to the Python demo on your computer; no proxy needs to be configured in the phone's Wi-Fi settings. See [`test-checklist.md`](docs/en/test-checklist.md) for the full self-test procedure.

The following example selects a Bailian App using `X-Happy-Oyster-Model`, a custom request header defined by this demo. Neither the Bailian OpenAPI nor the client SDK requires this header. You can choose your own routing scheme as long as you use the same App ID for world creation, queries, ticket exchange and SDK entry.

```bash
curl -i 'http://127.0.0.1:3000/server-api/worlds?page=1&pageSize=10' \
  -H 'X-Happy-Oyster-Model: happyoyster-1.5-adventure'
```

Except for the normal response of `POST /server-api/temp-api-key`, business responses pass through the Bailian app gateway wrapper: read `output.code` to determine business success and `output.data` for the business payload.

Shortest main flow:

```text
POST /server-api/worlds
  -> GET /server-api/worlds/build-status, poll until ready
  -> POST /server-api/temp-api-key
  -> POST /server-api/travel-credential
  -> return both token and output.data.ticket to the App / Web client
```

The ticket is valid for 30 minutes and can be consumed only once. Refreshing an expired temporary API Key does not require exchanging for a new ticket.

## Choose an Adventure version

When using this demo, send `X-Happy-Oyster-Model` with `happyoyster-1.0-adventure` or `happyoyster-1.5-adventure` on every proxy request. This example lists Adventure 1.0 worlds.

```bash
curl -i 'http://127.0.0.1:3000/server-api/worlds?page=1&pageSize=10' \
  -H 'X-Happy-Oyster-Model: happyoyster-1.0-adventure'
```

The demo echoes the App ID used in the upstream path in the response header of the same name so you can verify the route. Check `output.code` for the business result.

See the [integration test checklist](./docs/en/test-checklist.md).

## Call Boundary

| Capability                     | Owner / caller             | Exposed by the Python demo |
| ------------------------------ | -------------------------- | -------------------------- |
| Create / list / delete Worlds  | Third-party server         | Yes, `/server-api/worlds*` |
| Query build status / detail    | Third-party server         | Yes, `/server-api/worlds/build-status` and `/server-api/worlds/detail` |
| Issue token / Travel ticket    | Third-party server         | Yes, `/server-api/temp-api-key` and `/server-api/travel-credential` |
| Query Travel history / artifacts | Third-party server      | Yes, `/server-api/travels` and `/server-api/travels/artifacts` |
| Full ScriptList update         | Third-party server      | Yes, `/server-api/travels/update-script` |
| Enter Travel / RTC / playback / runtime controls | Client SDK (App / Web) | No; the SDK calls supported `/openapi/v1/*` runtime endpoints with the temporary Key |

This demo assumes one user and one main API Key; it does not implement login, user mapping, tenant isolation, or resource ownership checks. Add your own authentication and authorization before production use.

## Environment

| Name                   | Default          | Description                                                                       |
| ---------------------- | ---------------- | --------------------------------------------------------------------------------- |
| `HOST`                 | `127.0.0.1`      | Local listen address                                                              |
| `PORT`                 | `3000`           | Local listen port                                                                 |
| `BAILIAN_API_HOST`     | none             | Required. Bailian API Host (bare host, without scheme or path)                    |
| `DASHSCOPE_API_KEY`    | none             | Required. Used by management and server-only endpoints as `Authorization: Bearer ...` |
| `REQUEST_TIMEOUT_MS`   | `130000`         | Upstream request timeout, covers the up-to-120s synchronous wait of `async=false` |

This demo only goes through the Bailian app gateway, matching the real third-party integration path.

Use the bare API Host from the Bailian console as `BAILIAN_API_HOST`. The demo builds `https://{BAILIAN_API_HOST}/api/v2/apps/{APP_ID}` from the selected App ID and strips the routing header before forwarding.

`DASHSCOPE_API_KEY` must be a main API Key for management and server-only endpoints. Client SDK runtime endpoints that support temporary Keys must use the temporary Key instead. If a temporary API Key is used to call an endpoint that requires the main API Key, the server returns `403003 MAIN_API_KEY_REQUIRED`.

The Bailian app gateway wraps open-API business responses as `{ request_id, output }`. Third-party apps should read `output.code` / `output.data`, not a bare `{ code, data }`.

## API Documents

| Document                                                        | Purpose                                                                                             |
| --------------------------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| [`server-api-reference.md`](docs/en/server-api-reference.md) | Server endpoints, corresponding Bailian paths, authentication, and request and response fields |
| [`test-checklist.md`](docs/en/test-checklist.md)                | For integration testing. Step-by-step tests in recommended order with copy-paste curl              |
| [`openapi-client-api.md`](docs/en/openapi-client-api.md) | Client SDK reference for Travel runtime endpoints, capabilities, and error codes |

## Architecture

```text
server.py                                    # compatibility entry, only starts src.main
src/main.py                                  # process entry: create server, listen, signal exit
src/app.py                                   # composition root: error boundary + access log + routing
src/config.py                                # env var loading, defaults, basic validation
src/routes.py                                # /server-api/*, 404, 405 dispatch
src/lib/http_utils.py                        # text / JSON response helpers
src/lib/request_body.py                      # raw request body reading
src/lib/upstream_client.py                   # generic upstream request, timeout, error wrapping
src/modules/providers/bailian_app_provider.py # Bailian app gateway provider
src/modules/providers/header_utils.py        # forwardable header filtering
src/modules/proxy/proxy_controller.py        # proxy controller
src/modules/tokens/token_controller.py       # temporary API Key issuing controller
src/modules/tokens/token_service.py          # temporary API Key issuing service
```

## Test

```bash
python3 -m unittest discover -s test -t .
```

Tests use Python's built-in `unittest`; no extra test framework is introduced.
