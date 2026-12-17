# Happy Oyster Python Demo API Test Checklist


This document verifies the `/server-api/*` endpoints exposed by `happyoyster-sdk-demo-python`. Issue a temporary API Key (`token`), create a world, and wait for it to be ready. Request a one-time Travel ticket for that world. Enter with the temporary key and ticket, end the Travel, check the records and artifacts, then clean up.

The single source of truth for the endpoint list, request parameters, and response fields is [`server-api-reference.md`](server-api-reference.md). The numbered sections give the recommended test order, curl commands, and fields to observe in your deployment.

These curl commands target a local integration testing environment. For production integration, the third-party server must add its own business login, authorization, tenant isolation, and resource ownership checks on top of `/server-api/*`.

## 1. Pre-test Setup

Before starting, you must configure the Bailian API Host and the main API Key:

```bash
export BAILIAN_API_HOST='your-api-host.maas.aliyuncs.com'
export DASHSCOPE_API_KEY='sk-...'
python3 server.py
```

Use the API Host from the Bailian console. The demo selects `https://{BAILIAN_API_HOST}/api/v2/apps/{APP_ID}` by mode. Adventure 1.5 uses `happyoyster-1.5-adventure`.

The API Host must be used with an API Key from the same account and region; otherwise the gateway may return `AccessDenied` or `401`. API Keys are region-specific and cannot be used across regions.

Python `>= 3.9` is required. The current project has no runtime dependencies, so no additional web framework needs to be installed.

### Local Address and Port

By default the server listens on the local address:

```text
http://127.0.0.1:3000
```

To switch the port, start with the `PORT` environment variable:

```bash
PORT=3100 python3 server.py
```

The corresponding access address changes to:

```text
http://127.0.0.1:3100
```

For the Android Debug build, keep the default local binding. Connect the device over USB with debugging enabled, run `adb reverse tcp:3000 tcp:3000` and set the gateway URL to `http://127.0.0.1:3000/server-api`. Release builds require an HTTPS gateway.

For Wi-Fi testing, use the following settings only on an isolated, trusted network. Binding to `0.0.0.0` allows other devices that can reach this port to request temporary keys.

```bash
HOST=0.0.0.0 python3 server.py
```

If you also switch the port, pass `HOST` and `PORT` together:

```bash
HOST=0.0.0.0 PORT=3100 python3 server.py
```

Look up the computer's Wi-Fi IP:

```bash
ipconfig getifaddr en0
```

Assuming the output is `192.168.1.23`, once the phone and the computer are on the same Wi-Fi network, the phone can access the corresponding port:

```text
http://192.168.1.23:3000/server-api
http://192.168.1.23:3100/server-api
```

This is the phone accessing the computer's Python demo directly; no proxy needs to be configured in the phone's Wi-Fi settings. A proxy tool is only needed when you want to forward the online domain the App originally accesses to the computer for packet capture or a local service. If the address is not reachable, check the macOS firewall, that both devices are on the same LAN, and guest network isolation.

No mode is required to issue a temporary API Key. These examples set `mode` in the world creation body and the world list query. For other endpoints, send `X-Happy-Oyster-Mode: 1|2|3` with the current world’s mode.

Use `curl -i` to check response headers. Adventure 1.5 proxy responses, including creation and ticket exchange, must include `X-Happy-Oyster-Model: happyoyster-1.5-adventure`. This confirms routing only. Check `output.code` for business success. Other modes and local validation errors omit the header.

Common response conventions:

- Except for `POST /server-api/temp-api-key`, business responses are wrapped in `output`.
- Success check: `output.code == 0`.
- Business data: read `output.data`.
- If a top-level string `code` is returned, treat it as a proxy or gateway-layer error.
- `mode` uses numeric values: `1=adventure`, `2=directing`, `3=acting`; do not pass strings.
- Use the HTTP `User-Agent` header for world management and omit `userAgent` from creation, deletion and ticket request bodies. Android SDK 0.3.2 automatically includes `userAgent` in entry, instruction and end request bodies and in the Travel status query.
- The current demo demonstrates a single-user / single main API Key scenario and does not implement business-level user isolation.
- When Bailian injects a workspace, Worlds and Travels are isolated by `uid + workspace`. Assert `403001` for a cross-workspace World and `404000` for a cross-workspace Travel. Do not construct `x-dashscope-*` / `X-Ho-*` headers yourself.

During testing it is recommended to record these variables:

```bash
WORLD_ID='fill in encryptedWorldId after creating a world'
TRAVEL_TICKET='fill in ticket after getting the Travel ticket'
TRAVEL_ID='fill in encryptedTravelId once a client-side Travel exists'
```

## 2. Temporary API Key Tests

### 1. Issue a Temporary API Key

When to call: when an App or Web client needs to call SDK-side endpoints. A complete client entry flow requires this token and a Travel ticket; they are not alternatives.

Endpoint:

```text
POST /server-api/temp-api-key
```

Query example:

```bash
curl -sS -X POST 'http://127.0.0.1:3000/server-api/temp-api-key?expire_in_seconds=1800'
```

Body example:

```bash
curl -sS -X POST 'http://127.0.0.1:3000/server-api/temp-api-key' \
  -H 'Content-Type: application/json' \
  -d '{"expire_in_seconds":1800}'
```

Request parameters:

- `expire_in_seconds`: optional, TTL in seconds, range `1..1800`.
- `expireInSeconds`: optional, camelCase alias usable in the JSON body.

The successful response is not wrapped in `output`:

```json
{
  "token": "st-****",
  "expires_at": 1744080369
}
```

Refreshing the token later does not require exchanging for another Travel ticket.

Local parameter error response:

```json
{
  "request_id": "random UUID",
  "output": {
    "code": "PARAM_INVALID",
    "message": "[happyoyster-sdk-demo-python] expire_in_seconds must be an integer between 1 and 1800",
    "data": {}
  }
}
```

It is recommended to additionally test two error cases:

```bash
curl -sS -X POST 'http://127.0.0.1:3000/server-api/temp-api-key?expire_in_seconds=0'
curl -sS -X POST 'http://127.0.0.1:3000/server-api/temp-api-key' \
  -H 'Content-Type: application/json' \
  -d '{bad json'
```

## 3. Main Flow Tests

### 2. Create a World

After testing the temporary API Key, create a world with `async=true` or omit `async`.

Endpoint:

```text
POST /server-api/worlds
```

Run one creation example in the same shell you will use for the remaining steps. For Adventure 1.5, choose either URL or Base64 input. `WORLD_MODE` selects the request mode for the demo. `WORLD_MODEL` selects the app for the client SDK. When switching worlds, update both variables and `WORLD_ID` together.

Directing example:

```bash
WORLD_MODE=2
WORLD_MODEL=happyoyster-1.0-directing
curl -sS -i -X POST 'http://127.0.0.1:3000/server-api/worlds' \
  -H 'Content-Type: application/json' \
  -d '{
    "mode": 2,
    "async": true,
    "prompt": "An ancient city floating above the clouds",
    "resolution": "720p",
    "layout": "Stable",
    "narrative": "Dramatic"
  }'
```

Adventure 1.5 first frame (URL)

`https://cdn.example.com/*.jpg` is a placeholder resource URL and will fail if copied as-is. For integration testing, replace it with a real, publicly accessible image URL in the expected format.

```bash
WORLD_MODE=1
WORLD_MODEL=happyoyster-1.5-adventure
curl -sS -i -X POST 'http://127.0.0.1:3000/server-api/worlds' \
  -H "X-Happy-Oyster-Mode: $WORLD_MODE" \
  -H 'Content-Type: application/json' \
  -d '{
    "mode": 1,
    "model": "happyoyster-1.5-adventure",
    "resolution": "720p",
    "async": true,
    "prompt": "An ancient city floating above the clouds",
    "perspective": "first_person",
    "uploadMode": "first_frame",
    "firstFrameImage": {
      "url": "https://cdn.example.com/a.jpg",
      "referenceType": "default"
    }
  }'
```

Adventure 1.5 first frame (Base64)

Set `IMAGE_PATH` to a local landscape image. `curl` reads the JSON body from standard input so that the Base64 string can exceed the command-line argument size limit.

```bash
WORLD_MODE=1
WORLD_MODEL=happyoyster-1.5-adventure
IMAGE_PATH='your-image.png'
if [ -f "$IMAGE_PATH" ] && [ -s "$IMAGE_PATH" ] && [ -r "$IMAGE_PATH" ]; then
  curl -sS -i -X POST 'http://127.0.0.1:3000/server-api/worlds' \
    -H "X-Happy-Oyster-Mode: $WORLD_MODE" \
    -H 'Content-Type: application/json' \
    --data-binary @- <<JSON
{
  "mode": $WORLD_MODE,
  "model": "$WORLD_MODEL",
  "async": true,
  "prompt": "Rainy neon street at night",
  "perspective": "first_person",
  "uploadMode": "first_frame",
  "firstFrameImage": {
    "base64": "$(base64 < "$IMAGE_PATH" | tr -d '\r\n')"
  }
}
JSON
else
  printf 'Image missing, empty or unreadable: %s\n' "$IMAGE_PATH" >&2
fi
```

Acting first_frame example (portrait image by default):

`https://cdn.example.com/portrait.jpg` is a placeholder. Replace it with an accessible portrait image URL.

```bash
WORLD_MODE=3
WORLD_MODEL=happyoyster-1.0-acting
curl -sS -i -X POST 'http://127.0.0.1:3000/server-api/worlds' \
  -H 'Content-Type: application/json' \
  -d '{
    "mode": 3,
    "async": true,
    "prompt": "An oyster guide welcomes visitors",
    "uploadMode": "first_frame",
    "aspectRatio": "9:16",
    "firstFrameImage": {"url": "https://cdn.example.com/portrait.jpg"}
  }'
```

Main request parameters:

- Supply `mode` on creation (`1=adventure`, `2=directing`, `3=acting`). It is optional with a mode header or an explicit Adventure 1.5 model.
- Create Adventure worlds with and without body `model`. Confirm that `mode=1` always binds `happyoyster-1.5-adventure`. Unknown models, incompatible modes and a conflicting header and body must return `PARAM_INVALID` locally.
- `async`: optional, defaults to `true`; `false` waits synchronously, which can take up to 120 seconds.
- `prompt`: required for Adventure / Acting first_frame and Directing simple; ScriptList uses `scriptList.synopsis` instead.
- `eventStyle`: optional, `normal` / `dramatic`.
- `refWorldId`: optional, encrypted ID of a reference template world.
- Adventure: `perspective` and `firstFrameImage` are required; `uploadMode` defaults to `first_frame` and only accepts that value.
- Acting: `firstFrameImage` is required; `aspectRatio` defaults to `9:16` and may be `16:9` with a matching image.
- Directing: `resolution` defaults to `480p`; `layout`, `narrative`, `firstFrameImage`, and `inputImages` are optional.
- Image objects: `firstFrameImage`, `inputImages[]`, and `scriptList.subjects[].refImage` use either an HTTP(S) `url` or raw/data-URI `base64`, but not both. JPG/JPEG/PNG/WebP images must be strictly smaller than 30 MB and at most 4096×4096 pixels. Adventure / Directing first frames require a landscape ratio of `1.5..2.0`; Acting uses the requested portrait or landscape ratio.
- ScriptList creation and `update-script` both require exactly 45 acts, ordered as continuous, non-duplicate turns 1 through 45. Assert the complete schema: `synopsis` is required on create; subjects are limited to 6 with valid labels, types, and text lengths; content is limited to 2,000 characters per act and 100,000 total; and `cameraType`, `shotSize`, and `cut` use only the documented enums.

Use valid routing headers before testing creation errors. The upstream should return HTTP `200` and `output.code=400000` for a non-JSON Content-Type, malformed JSON, an invalid enum or an invalid image.

Key fields to check on success:

- `output.data.encryptedWorldId`: save as `WORLD_ID`.
- `output.data.status`: usually `generating`, but may also be `ready` directly.
- `output.data.firstFrame`: first-frame information.
- For Adventure 1.5, verify that `output.data.model` matches `WORLD_MODEL`. Directing and Acting responses may omit `model` or return `null`. Keep using the `WORLD_MODE` and `WORLD_MODEL` set in the example for subsequent requests.

Next step: poll the build status with `WORLD_ID`.

### 3. Poll the Build Status

When to call: call in a loop after creating a world, until `status` is `ready` or `failed`.

Endpoint:

```text
GET /server-api/worlds/build-status
```

Example:

```bash
curl -sS "http://127.0.0.1:3000/server-api/worlds/build-status?encryptedWorldId=$WORLD_ID" \
  -H "X-Happy-Oyster-Mode: $WORLD_MODE"
```

Query parameters:

- `encryptedWorldId`: required, the encrypted world ID returned when creating the world.

Key fields to check on success:

- `output.data.status`: `generating` / `ready` / `failed`.
- `output.data.name`: usually only has a value after `ready`.
- `output.data.mode`: usually only has a value after `ready`.
- For Adventure 1.5, verify that `output.data.model` matches the creation record while the world is building and after the build succeeds or fails.
- For a world with known dimensions, compare `output.data.width` and `output.data.height` with the actual pixels. Check an unknown-dimensions fixture too. The fields can be `null` or absent from older responses.
- `output.data.firstFrame`: first-frame information.

Next step: after `ready`, query the world detail, or get the Travel ticket directly.

### 4. Query World Detail

When to call: to confirm the details after the world is created; it is recommended to test after `ready`.

Endpoint:

```text
GET /server-api/worlds/detail
```

Example:

```bash
curl -sS "http://127.0.0.1:3000/server-api/worlds/detail?encryptedWorldId=$WORLD_ID" \
  -H "X-Happy-Oyster-Mode: $WORLD_MODE"
```

Query parameters:

- `encryptedWorldId`: required.

Key fields to check on success:

- `output.data.encryptedWorldId`
- `output.data.name`
- `output.data.status`
- `output.data.mode`
- `output.data.prompt`
- `output.data.previewUrl`
- `output.data.creationModel`
- For Adventure 1.5, verify that `output.data.model` matches the creation record.
- `output.data.eventStyle`
- `output.data.perspective`
- `output.data.uploadMode`
- `output.data.resolution`
- `output.data.layout`
- `output.data.narrative`
- `output.data.refWorldId`
- `output.data.firstFrameImage`
- `output.data.inputImages`
- `output.data.sceneImage`
- `output.data.roleImage`
- `output.data.scenePrompt`
- `output.data.rolePrompt`
- `output.data.scriptList`: a ScriptList world must return the complete persisted structure and `prompt=null`
- `output.data.createdAt`
- `output.data.updatedAt`

Next step: get the Travel ticket.

### 5. Get the Travel Ticket

When to call: after the world is `ready`. If the world is not ready yet, `403002` is returned.

Recommended endpoint:

```text
POST /server-api/travel-credential
```

Example:

```bash
curl -sS -i -X POST 'http://127.0.0.1:3000/server-api/travel-credential' \
  -H "X-Happy-Oyster-Mode: $WORLD_MODE" \
  -H 'Content-Type: application/json' \
  -d "{\"encryptedWorldId\":\"$WORLD_ID\"}"
```

Body parameters:

- `encryptedWorldId`: required.

Key fields to check on success:

- `output.data.ticket`: save as `TRAVEL_TICKET` and hand it to the App / Web client together with the token.
- `output.data.expiresIn`: 1800 seconds (30 minutes); the ticket can be consumed only once.
- `output.data.encryptedWorldId` must match the `WORLD_ID` used to request the ticket.

Initialize the client with the temporary API Key from step 1 and the current `WORLD_MODEL`. Enter with `TRAVEL_TICKET` and save `output.data.encryptedTravelId` as `TRAVEL_ID`. Refreshing the temporary key alone does not require a new ticket.

The cases below require Adventure 1.5 access and a world with `WORLD_MODE=1`. On entry, verify that `output.data.model` is `happyoyster-1.5-adventure` and `output.data.version` is `wanderV3`. End each successful Travel and obtain a new ticket before the next case.

| Case | Expected result |
| --- | --- |
| Omit `resolution` or request `720p` at world creation, then enter without a resolution parameter | `output.data.resolution` is `480p` or `720p` respectively, and `output.data.model` identifies the bound model. Check actual `width` and `height` when available and accept null dimensions |
| Omit `maxExperienceTimeSec`, or pass the integers `60`, `125`, and `600` in separate entries | `output.data.maxExperienceTimeSec` is `60`, `60`, `125`, and `600` respectively |
| Send the string `"125"` or the fraction `60.5`, then test integers `59` and `601` | Invalid types return `400003`; out-of-range integers return `400004`. An out-of-range request leaves the ticket unused. Retry that ticket with `125` and verify successful entry. |
| Try `1080p`, or use a test world with incompatible stored data | Invalid resolution at creation returns `400000`. At entry, incompatible artifacts return `409001` and an invalid stored tier returns `409002`. |
| Resubmit the same text with surrounding whitespace during queuing, processing or cooldown in one session | Both requests can return `accepted=true` with a single record in `userInstructions[]`. Check the instruction status and keep polling on `UNKNOWN` |
| Test fixtures with an unavailable text processor or an enqueue failure | Submission fails with `output.code=500002` or `500003` respectively |

See the [client OpenAPI reference](./openapi-client-api.md) for the entry, text submission, and polling endpoints.

### 5.1 Optional: Full ScriptList Update (Server-Side)

When to call: after the client has entered a Directing Travel created from a ScriptList world, when you need to fully replace the 45 turn acts at runtime.

Endpoint:

```text
POST /server-api/travels/update-script
```

Set `TRAVEL_ID` to the ID of the active ScriptList Travel, then generate the request with 45 acts.

```bash
python3 - "$TRAVEL_ID" <<'PY'
import json
import sys

acts = [
    {"turn": turn, "content": f"act {turn} content"}
    for turn in range(1, 46)
]
with open("scriptlist-update.json", "w", encoding="utf-8") as file:
    json.dump(
        {"encryptedTravelId": sys.argv[1], "scriptList": {"acts": acts}},
        file,
        ensure_ascii=False,
        indent=2,
    )
PY
```

Send the generated file through the Directing route.

```bash
curl -sS -X POST 'http://127.0.0.1:3000/server-api/travels/update-script' \
  -H 'X-Happy-Oyster-Mode: 2' \
  -H 'Content-Type: application/json' \
  -d @scriptlist-update.json
```

`scriptList.acts` must contain exactly 45 items ordered as every continuous turn from 1 through 45. Test 44/46 items, duplicate or out-of-order turns, empty content, per-act / total overflow, and invalid `cameraType` / `shotSize` / `cut`; each must return `400000`. The upstream only consumes acts; `subjects` and world-level fields such as `synopsis` keep the values stored at world creation time. Calling `instruct` for a ScriptList world must still return `403006 INSTRUCT_NOT_ALLOWED`.

### 6. Query the World List

When to call: to verify the world records under the current main API Key, or to filter by status / mode.

Endpoint:

```text
GET /server-api/worlds
```

Example:

```bash
curl -sS -i "http://127.0.0.1:3000/server-api/worlds?page=1&pageSize=20&mode=$WORLD_MODE"
if [ "$WORLD_MODE" = 1 ]; then
  curl -sS -i "http://127.0.0.1:3000/server-api/worlds?page=1&pageSize=20&mode=$WORLD_MODE&model=$WORLD_MODEL"
fi
```

Query parameters:

- `page`: optional, defaults to `1`.
- `pageSize`: optional, defaults to `20`, maximum `100`.
- `status`: optional, `ready` / `failed` / `generating`.
- `mode`: selects the app; required when `X-Happy-Oyster-Mode` is absent. `1=adventure`, `2=directing`, `3=acting`.
- `model` is optional. Pass `happyoyster-1.5-adventure` only when testing the Adventure 1.5 model filter.

Key fields to check on success:

- `output.data.items[]`
- `output.data.pagination.page`
- `output.data.pagination.pageSize`
- `output.data.pagination.total`
- `output.data.pagination.hasMore`

Main fields in `items[]`:

- `encryptedWorldId`
- `name`
- `status`
- `mode`
- `model` (required only for Adventure 1.5)
- `perspective`
- `creationModel`
- `uploadMode`
- `createdAt`

### 7. Query the Travel List

When to call: once a client-side Travel exists, to view Travel records on the server side.

Endpoint:

```text
GET /server-api/travels
```

Example:

```bash
curl -sS -i "http://127.0.0.1:3000/server-api/travels?page=1&pageSize=20" \
  -H "X-Happy-Oyster-Mode: $WORLD_MODE"
if [ "$WORLD_MODE" = 1 ]; then
  curl -sS -i "http://127.0.0.1:3000/server-api/travels?page=1&pageSize=20&model=$WORLD_MODEL" \
    -H "X-Happy-Oyster-Mode: $WORLD_MODE"
fi
```

Query parameters:

- `page`: optional.
- `pageSize`: optional.
- `status`: optional, e.g. `running` / `completed` / `failed`.
- `encryptedWorldId`: optional, used to query Travels under a specific world.
- `model` is optional. Pass `happyoyster-1.5-adventure` only when testing the Adventure 1.5 model filter.

Key fields to check on success:

- `output.data.items[]`
- `output.data.pagination`

Main fields in `items[]`:

- `encryptedTravelId`: save as `TRAVEL_ID`, used to query artifacts.
- `status`
- `mode`
- `model` (required only for Adventure 1.5)
- `encryptedWorldId`
- `durationSec`
- `createdAt`
- `endedAt`

Check pagination on both lists. For Adventure 1.5, compare results with and without the `model` filter and verify that each record reports `happyoyster-1.5-adventure` in `items[].model`. Mismatched or conflicting model values must return `PARAM_INVALID` locally.

Next step: query the artifacts after the Travel completes.

### 8. Query Travel Artifacts

When to call: after the Travel status is `completed`.

Endpoint:

```text
GET /server-api/travels/artifacts
```

Example:

```bash
curl -sS "http://127.0.0.1:3000/server-api/travels/artifacts?encryptedTravelId=$TRAVEL_ID" \
  -H "X-Happy-Oyster-Mode: $WORLD_MODE"
```

Query parameters:

- `encryptedTravelId`: required.

Key fields to check on success:

- `output.data.encryptedTravelId`
- `output.data.composeStatus`
- `output.data.video`

`video` always contains four variants: `original`, `withWatermark`, `withInstruction`, and `withInstructionAndWatermark`. The structure of each value:

```json
{
  "url": "https://example.com/video.mp4",
  "status": "ready",
  "resolution": "720p",
  "durationSec": null
}
```

### 9. Delete a World

When to call: to clean up resources after testing is done.

Endpoint:

```text
POST /server-api/worlds/delete
```

Example:

```bash
curl -sS -X POST 'http://127.0.0.1:3000/server-api/worlds/delete' \
  -H "X-Happy-Oyster-Mode: $WORLD_MODE" \
  -H 'Content-Type: application/json' \
  -d "{\"encryptedWorldId\":\"$WORLD_ID\"}"
```

Body parameters:

- `encryptedWorldId`: required.

Key fields to check on success:

- `output.data.encryptedWorldId`
- `output.data.deleted`

## 4. Common Failure Points

- `BAILIAN_API_HOST is required`: the Bailian API Host was not configured before startup.
- `DASHSCOPE_API_KEY is required`: the main API Key was not configured before startup.
- `403002 WORLD_NOT_READY`: the Travel ticket was requested before the world became ready.
- `403003 MAIN_API_KEY_REQUIRED`: a temporary API Key was used on a management or server-only endpoint. Supported SDK runtime endpoints use the temporary Key.
- `TRAVEL_NO_STREAM_AUTO_END`: after starting the Travel, the client did not receive a stream within `noStreamAutoEndTimeoutSec`; the Travel should be ended and marked as failed.
- `400000 PARAM_INVALID`: a field name, type, or required field does not match the API requirements.
- Top-level string `code`: treat it as a proxy or gateway-layer error, not as the business `output.code`.
