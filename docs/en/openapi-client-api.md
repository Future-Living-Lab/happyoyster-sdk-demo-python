# Happy Oyster Client SDK Runtime Reference

The client SDK calls Bailian’s Travel runtime endpoints to start a session, check its status, perform actions, and end the session. See the [server API reference](./server-api-reference.md) for world management, temporary keys, ticket exchange, script updates, Travel history, and artifacts.

## 1. Before entry

Once the world is ready, obtain a temporary API Key (`token`) and a single-use Travel `ticket` from your server. The SDK connects directly to Bailian using the same API Host and App ID used for ticket exchange. Keep the main API Key on the server.

Request a new temporary key from your server when the current one expires. Refreshing the key does not require a new ticket. A consumed ticket cannot be used for another entry.

## 2. SDK Runtime Integration Info

| Item                 | Value                                                                                       |
| ---------------- | ------------------------------------------------------------------------------------------- |
| API Host        | `${BAILIAN_API_HOST}`, the Bailian API Host (bare host, without scheme or path) |
| App ID | Use the [App ID](./server-api-reference.md) your server selected for this world. |
| Gateway URL | `https://${BAILIAN_API_HOST}/api/v2/apps/{APP_ID}` |
| Authentication | `Authorization: Bearer ${token}` |

The API Host must be used with an API Key from the same account and region; otherwise the gateway may return `AccessDenied` or `401`. API Keys are region-specific and cannot be used across regions.

Bailian derives the user and workspace from the temporary key. Omit the user ID and leave `x-dashscope-*` and `X-Ho-*` headers to the gateway.

## 3. Request / Response Wrapping Conventions

### 3.1 Request

Append the endpoint path to the gateway URL. For example, Adventure 1.5 uses `POST https://${BAILIAN_API_HOST}/api/v2/apps/happyoyster-1.5-adventure/openapi/v1/travels/enter-travel` for entry.

Send a JSON body with POST requests. For GET requests, use camelCase query parameters such as `encryptedTravelId`.

Android SDK 0.3.3 automatically includes `userAgent` in entry, instruction and end request bodies and in the Travel status query.

### 3.2 Success Response (output wrapping)

Bailian wraps the backend business response in one more layer, `{ request_id, output }`:

```json
{
  "request_id": "f51147e0-...",
  "output": {
    "code": 0,
    "message": null,
    "data": {}
  }
}
```

`output` is the business envelope `{ code, message, data }` of the open APIs. The SDK should first take `output`, then read the business fields. Determine success or failure with `output.code == 0`; do not rely on the HTTP status code alone.

### 3.3 Error Handling

The Bailian app gateway does not rewrite the business error codes of the open APIs. The SDK needs to distinguish two kinds of errors.

Business error: the backend has returned the business envelope, and `output.code` is a numeric code:

```json
{
  "request_id": "...",
  "output": {
    "code": 403002,
    "message": "World status is not READY and cannot be entered.",
    "data": null
  }
}
```

Proxy / gateway error: the gateway did not get a response from the open API or the proxy failed, and `code` is a string status name:

| Exception               | DashScope status | code                 |
| ------------------ | ---------------- | -------------------- |
| Failed to connect to the backend       | `503`            | `ServiceUnavailable` |
| Backend request timed out       | `504`            | `ResponseTimeout`    |
| Other HTTP transport exceptions | `503`            | `ServiceUnavailable` |
| Proxy processing exception       | `500`            | `InternalError`      |

Handling advice: when `output.code` is a number, handle it as a business error code; when `code` is a string, handle it as a proxy / gateway layer error, typically with retries, circuit breaking, or alerting. When the backend returns non-JSON content, `output` may look like `{ "raw": "<text>" }`.

```json
{
  "request_id": "...",
  "code": "ServiceUnavailable",
  "message": "<503> ServiceUnavailable: downstream unreachable: ..."
}
```

### 3.4 Request timing

Use the gateway response headers `req-arrive-time`, `resp-start-time`, `req-cost-time`, and `x-envoy-upstream-service-time` to inspect request timing.

## 4. Common Conventions

### 4.1 Business Envelope (inside output)

| Field      | Type   | Meaning                              |
| --------- | ------ | --------------------------------- |
| `code`    | int    | `0` means success; non-`0` is an error code     |
| `message` | string | `null` on success; an error description on failure |
| `data`    | object | Business data; usually `null` on failure     |

### 4.2 Encrypted IDs

World / travel IDs are exposed externally as encrypted strings:

- `encryptedWorldId`
- `encryptedTravelId`

After the server issues them, the SDK passes them through as-is and must not fabricate them. Encrypted IDs are bound to the userId; cross-account access will fail (wrong world ownership usually returns `403001`, wrong travel ownership usually returns `404000`).

### 4.3 Common Enums

| Enum        | Values                                                    |
| ----------- | ------------------------------------------------------- |
| mode type code | `1 = adventure`, `2 = directing`, `3 = acting`                  |
| Travel status    | `init` / `pending` / `running` / `completed` / `failed` |

### 4.4 Error Codes (output.code, numeric)

| Numeric code   | Enum name                      | Meaning                                           |
| -------- | --------------------------- | ---------------------------------------------- |
| `0`      | `SUCCESS`                   | Success                                           |
| `400000` | `PARAM_INVALID`             | Generic invalid parameter                                   |
| `400003` | `DURATION_NOT_INTEGER` | Invalid `maxExperienceTimeSec` type, such as a string or fractional number |
| `404000` | `RESOURCE_NOT_FOUND`        | Resource not found, including some cases where the ID does not belong to the current account       |
| `401010` | `TICKET_INVALID`            | Travel ticket is invalid or expired                   |
| `401011` | `TICKET_USED`               | Travel ticket has already been used                       |
| `403001` | `WORLD_NOT_OWNED`           | World does not belong to the current account                             |
| `403002` | `WORLD_NOT_READY`           | World status is not READY; Travel cannot be started                     |
| `403004` | `CONTENT_MODERATION_REJECTED` | The input failed content moderation, or the Adventure 1.5 instruction did not pass the scene applicability check. |
| `403006` | `INSTRUCT_NOT_ALLOWED`      | `creationModel=scriptlist` script worlds do not support sending instructions |
| `409000` | `STATE_CONFLICT`            | Current resource state conflicts with the request                         |
| `429001` | `SKU_CONCURRENCY_EXCEEDED` | The requested service specification has reached its concurrency limit |
| `429002` | `PHYSICAL_CAPACITY_EXCEEDED` | No capacity is available. Retry later |
| `500001` | `INFERENCE_ALLOCATE_FAILED` | Failed to allocate inference resources                               |
| `500000` | `SYSTEM_ERROR`              | System error; service exceptions are wrapped by the OpenAPI into this code      |

Deployments supporting Adventure 1.5 also return the following business codes in `output.code`.

| Business code | Condition |
| --- | --- |
| `400004` | Adventure 1.5 duration outside 60–600 seconds |
| `409001` | Entry failed because the world artifacts do not match the bound model |
| `409002` | Entry failed because the stored world resolution is invalid |
| `429003` | Account concurrency limit reached for this model |
| `429004` | Account session concurrency limit reached for this model |
| `500002` | The text instruction processor was unavailable. Submission failed |
| `500003` | The text instruction could not be queued. Submission failed |

## 5. Runtime endpoints

| # | Action | Method | Bailian path |
| --- | --- | --- | --- |
| 1 | Start Travel | POST | `/openapi/v1/travels/enter-travel` |
| 2 | Query travel status | GET | `/openapi/v1/travels/status` |
| 3 | Rewind | POST | `/openapi/v1/travels/rewind` |
| 4 | Pause | POST | `/openapi/v1/travels/pause` |
| 5 | Resume | POST | `/openapi/v1/travels/resume` |
| 6 | End | POST | `/openapi/v1/travels/end` |
| 7 | Send text instruction | POST | `/openapi/v1/travels/instruct` |

After entry, save the `encryptedTravelId` and poll for status. Use the actions available for the current model and session state. End the Travel when the user exits.

## 6. Endpoint Details

All "response data fields" below are located inside `output.data`.

### 1. Start Travel

`POST /openapi/v1/travels/enter-travel`

Authenticate with the temporary API Key and pass `ticket` in the body; both are required. Invalid or expired tickets return `401010`; already-used tickets return `401011`.

Use the optional `maxExperienceTimeSec` field for the maximum Adventure session duration in seconds. Omit it for Directing and Acting.

| Model | Allowed values | Omitted or `null` | Error for an unsupported integer |
| --- | --- | --- | --- |
| Adventure 1.0 | Configured tiers, by default `60`, `90`, and `120` | Server default, normally `60` | `400000` |
| Adventure 1.5 | Any integer from `60` through `600`, inclusive | `60` | `400004` |

For direct OpenAPI requests, a non-null value must be a JSON integer. Invalid types such as strings and fractional numbers return `400003`. Duration validation failures leave the ticket unused. Correct the value and retry before the ticket expires.

Response data: `encryptedTravelId`, `encryptedWorldId`, `mode`, `model`, `creationModel`, `playUrl` (currently usually `null`), `firstFrame`, `rtcConfig`, `version`, `noStreamAutoEndTimeoutSec`, and `maxExperienceTimeSec`. `model` identifies the model the server selected for this Travel. `maxExperienceTimeSec` is the total duration granted for this Adventure. Directing and Acting have no such duration and may omit `model` or return `null`.

Adventure 1.5 entry returns `version="wanderV3"`. Pause, resume, rewind and script updates are unavailable. Adventure 1.5 clients select session capabilities from `output.data.model`. Entry uses the world’s bound model. Incompatible artifacts yield `409001` and the world retains its original binding. `data.resolution` inherits the world’s creation setting. An invalid stored setting returns `409002`. Actual pixel dimensions in `data.width` and `data.height` can be `null`. For example, a `720p` world entered with 125 seconds returns `resolution="720p"` and `maxExperienceTimeSec=125`.

`rtcConfig` fields: `channelId`, `appId`, `token`, `userId`.

After starting the Travel, the client should poll `/openapi/v1/travels/status`. If no streaming state (e.g. `rtcStatus=PUSHING`) is observed within `noStreamAutoEndTimeoutSec` seconds, the client should call `POST /openapi/v1/travels/end` with `failCode=TRAVEL_NO_STREAM_AUTO_END` so that the server marks this Travel as failed.

### 2. Query Travel Status

`GET /openapi/v1/travels/status`

Query:

- `encryptedTravelId`: required.
- `clientStreamStatus`: optional, the stream status observed by the client; the server normalizes it to uppercase and ignores unknown values.
- `clientStreamStatusTimeMs`: optional, the client observation timestamp in milliseconds.

Response data: `encryptedTravelId`, `status`, `rtcStatus`, `updateTime`, `userInstructions[]`, `chapters[]`, `characterActions[]`, `environmentActions[]`.

In Adventure 1.5, `output.data.userInstructions[].status` describes one instruction. `UNEXECUTED` covers acceptance, parsing, and waiting for publication. `EXECUTED` means the server confirmed publication and recorded the expected effective turn. Verify the visual result in the player. `DEPRECATED` covers rewind invalidation and replacement or cancellation before publication. Hide `DELETED` records as for rewind. `FAILED` confirms a processing failure. With `UNKNOWN`, the publication outcome or effective position is unconfirmed. Keep the record and poll again to avoid duplicate submissions. `data.status` describes the Travel. Older models retain their existing instruction states. Preserve unfamiliar values.

`chapters[]` fields: `chapterId`, `title`, `brief`, `actRange`, `startTime`, `endTime`, `chapterImage`.

### 3. Rewind

`POST /openapi/v1/travels/rewind`

Body: `encryptedTravelId` required, `rewindToSec` required and `>= 0`.

Response data: `encryptedTravelId`, `status=running`, `actualRewindToSec`, `resumedAtSec`.

The server converts time using approximately four seconds per act and rounds to an act boundary, so the actual landing point may differ from the requested `rewindToSec`. `actualRewindToSec` is the actual rewind position in seconds; `resumedAtSec` has the same value and is retained for compatibility.

### 4 / 5. Pause / Resume

`POST /openapi/v1/travels/pause`

`POST /openapi/v1/travels/resume`

Body: `encryptedTravelId` required.

Response data: `encryptedTravelId`, `status` (`paused` for pause, `running` for resume).

### 6. End

`POST /openapi/v1/travels/end`

Body:

- `encryptedTravelId`: required.
- `failCode`: optional. Currently only `TRAVEL_NO_STREAM_AUTO_END` is supported, used for the auto-end scenario where no stream is received within the timeout after enterTravel.

Normal-end response data: `encryptedTravelId`, `status=completed`, `endedAt`, `durationSec`.

When `failCode=TRAVEL_NO_STREAM_AUTO_END` is passed, the response data has `status=failed` and additionally returns `errorCode` and `errorMessage`.

### 7. Send Text Instruction

`POST /openapi/v1/travels/instruct`

Running Directing simple, Acting and Adventure 1.5 sessions can submit `encryptedTravelId` and non-empty `content`. The optional idempotency key `clientRequestId` accepts 1–32 letters, digits, underscores or hyphens.

Response data: `encryptedTravelId`, `content`, `accepted`. `accepted=true` acknowledges submission. Show “Instruction submitted” and read subsequent execution results from `userInstructions[].status` on the status endpoint. Verify the visual effect separately.

In a single Adventure 1.5 session, duplicate text after trimming whitespace can return `accepted=true` with one original record during queuing, processing or cooldown. Read `output.code` and `output.message` for processor or queue failures (`500002` and `500003`).

For worlds created with `creationModel=scriptlist`, this endpoint returns `403006 INSTRUCT_NOT_ALLOWED`. Send full script updates through the [server API](./server-api-reference.md) using `update-script`.

<a id="travel-example"></a>

## 7. Travel Runtime Example

Follow [steps 1–5 of the test checklist](./test-checklist.md#issue-token) to obtain `TOKEN`, `WORLD_MODEL` and an unused `TRAVEL_TICKET`. This example uses a Directing world and the same `BAILIAN_API_HOST` used to issue the temporary key. Entry creates a real session and consumes the ticket. Use curl to check the HTTP calls and the SDK to verify RTC playback.

### 7.1 Enter Travel

```bash
TRAVEL_API="https://${BAILIAN_API_HOST}/api/v2/apps/${WORLD_MODEL}/openapi/v1/travels"
curl -sS "$TRAVEL_API/enter-travel" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d "{\"ticket\":\"$TRAVEL_TICKET\"}"
```

```json
{
  "request_id": "example-enter",
  "output": {
    "code": 0,
    "message": null,
    "data": {
      "encryptedTravelId": "dHJhdmVsMTIz",
      "encryptedWorldId": "Zm9vYmFyMTIz",
      "mode": 2,
      "creationModel": "simple",
      "resolution": "720p",
      "playUrl": null,
      "firstFrame": "https://example.com/first-frame.jpg",
      "rtcConfig": {
        "channelId": "example-channel",
        "appId": "example-rtc-app",
        "token": "****",
        "userId": "example-user"
      },
      "version": "storyV2",
      "noStreamAutoEndTimeoutSec": 30
    }
  }
}
```

Save the actual `output.data.encryptedTravelId` as `TRAVEL_ID`. Keep using the temporary key `TOKEN` for HTTP requests. The `rtcConfig.token` is only for RTC authentication.

### 7.2 Poll Travel Status

```bash
curl -sS --get "$TRAVEL_API/status" \
  -H "Authorization: Bearer $TOKEN" \
  --data-urlencode "encryptedTravelId=$TRAVEL_ID"
```

```json
{
  "request_id": "example-status",
  "output": {
    "code": 0,
    "message": null,
    "data": {
      "encryptedTravelId": "dHJhdmVsMTIz",
      "status": "running",
      "resolution": "720p",
      "rtcStatus": "PUSHING",
      "updateTime": "2026-01-01T10:00:15Z",
      "userInstructions": [],
      "chapters": [],
      "characterActions": [],
      "environmentActions": []
    }
  }
}
```

### 7.3 End Travel

The example above shows an active stream. For a normal end, send only `encryptedTravelId`. If streaming never starts within the returned `noStreamAutoEndTimeoutSec`, include `"failCode":"TRAVEL_NO_STREAM_AUTO_END"` in the same request body and expect `failed`.

```bash
curl -sS "$TRAVEL_API/end" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d "{\"encryptedTravelId\":\"$TRAVEL_ID\"}"
```

```json
{
  "request_id": "example-end",
  "output": {
    "code": 0,
    "message": null,
    "data": {
      "encryptedTravelId": "dHJhdmVsMTIz",
      "status": "completed",
      "endedAt": "2026-01-01T10:01:00Z",
      "durationSec": 60
    }
  }
}
```

Return to [step 7 of the checklist](./test-checklist.md#travel-history) and match the record by `TRAVEL_ID`.
