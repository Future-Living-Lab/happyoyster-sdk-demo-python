# Happy Oyster 客户端（App / Web）SDK 运行态参考

客户端 SDK 通过百炼的 Travel 运行态接口进房、查询状态、执行操作和结束体验。世界管理、临时 Key 签发、换票、剧本更新、体验历史和产物查询见[服务端接口参考](./server-api-reference.md)。

## 一、进房前准备

世界就绪后，从业务服务端获取临时 API Key（`token`）和一次性 Travel `ticket`。SDK 使用与换票时相同的百炼 API Host 和 App ID 直连百炼。主 API Key 只保存在服务端。

临时 Key 过期时向服务端申请新 Key。刷新 Key 无需重新换票，已消费的 ticket 不能再次进房。

## 二、SDK 运行态接入信息

| 项               | 值                                                                                          |
| ---------------- | ------------------------------------------------------------------------------------------- |
| API Host        | `${BAILIAN_API_HOST}`，百炼 API Host（裸 host，不含 scheme 和 path）              |
| App ID | 使用服务端为该世界选择的 [App ID](./server-api-reference.md) |
| 网关地址 | `https://${BAILIAN_API_HOST}/api/v2/apps/{APP_ID}` |
| 鉴权 | `Authorization: Bearer ${token}` |

API Host 必须与同一账号、同一地域的 API Key 配套使用，否则网关可能返回 `AccessDenied` 或 `401`；各地域 API Key 相互独立，不能跨地域使用。

百炼根据临时 Key 注入用户和业务空间信息。客户端无需发送用户 ID，也不要自行设置 `x-dashscope-*` 或 `X-Ho-*` 请求头。

## 三、请求 / 响应包装约定

### 3.1 请求

将接口路径追加到网关地址。例如，Adventure 1.5 进房调用 `POST https://${BAILIAN_API_HOST}/api/v2/apps/happyoyster-1.5-adventure/openapi/v1/travels/enter-travel`。

POST 请求使用 JSON 请求体。GET 请求将参数放在 URL 中，参数名使用驼峰写法，例如 `encryptedTravelId`。

Android SDK 0.3.3 在进房、发送指令和结束体验时自动传入请求体字段 `userAgent`，在查询 Travel 状态时自动附带同名查询参数。

### 3.2 成功响应（output 包装）

百炼把后端业务响应外面再包一层 `{ request_id, output }`：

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

`output` 才是开放接口的业务信封 `{ code, message, data }`。SDK 先取 `output`，再读业务字段。判定成败用 `output.code == 0`，不要只看 HTTP 状态码。

### 3.3 错误处理

百炼 app 网关不改写开放接口业务错误码。SDK 需要区分两类错误。

业务错误：后端已返回业务信封，`output.code` 是数值码：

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

代理 / 网关错误：网关未拿到开放接口响应或代理异常，`code` 是字符串状态名：

| 异常               | DashScope status | code                 |
| ------------------ | ---------------- | -------------------- |
| 连接后端失败       | `503`            | `ServiceUnavailable` |
| 请求后端超时       | `504`            | `ResponseTimeout`    |
| 其它 HTTP 传输异常 | `503`            | `ServiceUnavailable` |
| 代理处理异常       | `500`            | `InternalError`      |

处理建议：`output.code` 为数字时按业务错误码处理；`code` 为字符串时按代理 / 网关层错误处理，通常走重试、熔断或告警。后端返回非 JSON 时，`output` 可能形如 `{ "raw": "<文本>" }`。

```json
{
  "request_id": "...",
  "code": "ServiceUnavailable",
  "message": "<503> ServiceUnavailable: downstream unreachable: ..."
}
```

### 3.4 请求耗时

百炼网关返回的 `req-arrive-time`、`resp-start-time`、`req-cost-time` 和 `x-envoy-upstream-service-time` 可用于分析请求耗时。

## 四、公共约定

### 4.1 业务信封（output 内）

| 字段      | 类型   | 含义                              |
| --------- | ------ | --------------------------------- |
| `code`    | int    | `0` 表示成功，非 `0` 为错误码     |
| `message` | string | 成功时为 `null`，失败时为错误描述 |
| `data`    | object | 业务数据，失败时通常为 `null`     |

### 4.2 加密 ID

World ID / Travel ID 对外为加密串：

- `encryptedWorldId`
- `encryptedTravelId`

服务端下发后 SDK 原样透传，不可自造。加密 ID 绑定 userId，跨账号访问会失败（世界归属错误通常 `403001`，Travel 归属错误通常 `404000`）。

### 4.3 通用枚举

| 枚举        | 取值                                                    |
| ----------- | ------------------------------------------------------- |
| mode 类型码 | `1 = adventure`，`2 = directing`，`3 = acting`                  |
| Travel 状态    | `init` / `pending` / `running` / `completed` / `failed` |

### 4.4 错误码（output.code，数值）

| 数值码   | 枚举名                      | 含义                                           |
| -------- | --------------------------- | ---------------------------------------------- |
| `0`      | `SUCCESS`                   | 成功                                           |
| `400000` | `PARAM_INVALID`             | 通用参数非法                                   |
| `400003` | `DURATION_NOT_INTEGER` | `maxExperienceTimeSec` 类型非法，例如字符串或小数 |
| `404000` | `RESOURCE_NOT_FOUND`        | 资源不存在，含部分 ID 不归属当前账号场景       |
| `401010` | `TICKET_INVALID`            | Travel ticket 无效或已过期                   |
| `401011` | `TICKET_USED`               | Travel ticket 已被使用                       |
| `403001` | `WORLD_NOT_OWNED`           | 世界不归属当前账号                             |
| `403002` | `WORLD_NOT_READY`           | 世界状态非 READY，无法开始体验                     |
| `403004` | `CONTENT_MODERATION_REJECTED` | 输入未通过内容审核，或 Adventure 1.5 指令未通过场景适用性检查 |
| `403006` | `INSTRUCT_NOT_ALLOWED`      | `creationModel=scriptlist` 剧本世界不支持发送指令 |
| `409000` | `STATE_CONFLICT`            | 当前资源状态与请求冲突                         |
| `429001` | `SKU_CONCURRENCY_EXCEEDED` | 请求的服务规格已达到并发上限 |
| `429002` | `PHYSICAL_CAPACITY_EXCEEDED` | 当前可用容量不足，请稍后重试 |
| `500001` | `INFERENCE_ALLOCATE_FAILED` | 推理资源分配失败                               |
| `500000` | `SYSTEM_ERROR`              | 系统错误；服务异常会被 OpenAPI 包装成该码      |

支持 Adventure 1.5 的环境还会返回以下业务码，均读取 `output.code`。

| 业务码 | 触发条件 |
| --- | --- |
| `400004` | Adventure 1.5 时长超出 60–600 秒 |
| `409001` | 世界产物与已绑定模型不兼容，进房失败 |
| `409002` | 世界保存的分辨率无效，进房失败 |
| `429003` | 当前账号在该模型上的并发已达上限 |
| `429004` | 当前账号在该模型上的会话并发已达上限 |
| `500002` | 文本指令处理器不可用，提交未受理 |
| `500003` | 文本指令入队失败，提交未受理 |

## 五、运行态接口清单

| # | 操作 | 方法 | 百炼路径 |
| --- | --- | --- | --- |
| 1 | 开始体验 | POST | `/openapi/v1/travels/enter-travel` |
| 2 | 查询 Travel 状态 | GET | `/openapi/v1/travels/status` |
| 3 | 回溯 | POST | `/openapi/v1/travels/rewind` |
| 4 | 暂停 | POST | `/openapi/v1/travels/pause` |
| 5 | 恢复 | POST | `/openapi/v1/travels/resume` |
| 6 | 结束 | POST | `/openapi/v1/travels/end` |
| 7 | 发送文本指令 | POST | `/openapi/v1/travels/instruct` |

进房成功后，保存 `encryptedTravelId` 并轮询状态。根据当前模型与会话状态执行可用操作，退出时结束体验。

## 六、接口详情

以下“响应 data 字段”均位于 `output.data` 内。

### 1. 开始体验

`POST /openapi/v1/travels/enter-travel`

使用临时 API Key 鉴权，并在 body 中传 `ticket`，两者缺一不可。ticket 无效或过期返回 `401010`，已使用返回 `401011`。

仅 Adventure 使用可选参数 `maxExperienceTimeSec` 指定本局最大体验时长（秒）。Directing 和 Acting 请省略该字段。

| 模型 | 允许值 | 省略或传 `null` | 档位或范围错误码 |
| --- | --- | --- | --- |
| Adventure 1.0 | 服务端配置的档位，默认 `60`、`90`、`120` | 服务端默认值，通常为 `60` | `400000` |
| Adventure 1.5 | `60` 至 `600` 的任意整数，含两端 | `60` | `400004` |

直接调用 OpenAPI 时，非空值必须是 JSON 整数。字符串或小数等类型错误返回 `400003`。时长校验失败不消耗 ticket，修正参数后可在有效期内重试。

响应 data：`encryptedTravelId`、`encryptedWorldId`、`mode`、`model`、`creationModel`、`playUrl`（当前通常为 `null`）、`firstFrame`、`rtcConfig`、`version`、`noStreamAutoEndTimeoutSec`、`maxExperienceTimeSec`。`model` 是服务端为本局 Travel 确定的模型。`maxExperienceTimeSec` 是本局获准的 Adventure 总秒数，Directing 和 Acting 无此时长，`model` 可为 `null` 或省略。

Adventure 1.5 进房返回 `version="wanderV3"`，不支持暂停、恢复、回溯或更新脚本。Adventure 1.5 客户端从 `output.data.model` 确定本局能力。服务端使用世界创建时绑定的模型。产物不兼容时返回 `409001`，保留原世界及其模型。`data.resolution` 继承世界创建时的档位，无效档位返回 `409002`。实际像素尺寸 `data.width`、`data.height` 可为 `null`。例如世界为 `720p`，请求 125 秒时，成功响应应包含 `resolution="720p"` 和 `maxExperienceTimeSec=125`。

`rtcConfig` 字段：`channelId`、`appId`、`token`、`userId`。

客户端开始体验后应轮询 `/openapi/v1/travels/status`。如果在 `noStreamAutoEndTimeoutSec` 秒内没有看到推流态（如 `rtcStatus=PUSHING`），应调用 `POST /openapi/v1/travels/end`，并传 `failCode=TRAVEL_NO_STREAM_AUTO_END`，让服务端把本次 Travel 标记为失败。

### 2. 查询 Travel 状态

`GET /openapi/v1/travels/status`

Query：

- `encryptedTravelId`：必填。
- `clientStreamStatus`：可选，客户端观测到的推流状态；服务端会归一为大写并忽略未知值。
- `clientStreamStatusTimeMs`：可选，客户端观测时间戳，毫秒。

响应 data：`encryptedTravelId`、`status`、`rtcStatus`、`updateTime`、`userInstructions[]`、`chapters[]`、`characterActions[]`、`environmentActions[]`。

Adventure 1.5 的 `output.data.userInstructions[].status` 描述单条指令。`UNEXECUTED` 包括已受理、解析中和等待发布。`EXECUTED` 表示服务端已确认发布并记录预期生效轮次，画面须另行验证。`DEPRECATED` 涵盖回溯作废，也包括发布前被替代或取消。`DELETED` 沿用回溯删除的隐藏逻辑。`FAILED` 表示处理明确失败；`UNKNOWN` 表示发布结果或生效位置尚未确认，应保留原记录继续查询，避免自动重发。`data.status` 描述整局 Travel。旧模型沿用其指令状态，客户端保留无法识别的新值。

`chapters[]` 字段：`chapterId`、`title`、`brief`、`actRange`、`startTime`、`endTime`、`chapterImage`。

### 3. 回溯

`POST /openapi/v1/travels/rewind`

Body：`encryptedTravelId` 必填，`rewindToSec` 必填且 `>= 0`。

响应 data：`encryptedTravelId`、`status=running`、`actualRewindToSec`、`resumedAtSec`。

服务端按每个 act 约 4 秒换算并四舍五入到 act 边界，所以实际落点可能与请求的 `rewindToSec` 不同。`actualRewindToSec` 是实际回溯秒数，`resumedAtSec` 与其值相同并作为兼容字段保留。

### 4 / 5. 暂停 / 恢复

`POST /openapi/v1/travels/pause`

`POST /openapi/v1/travels/resume`

Body：`encryptedTravelId` 必填。

响应 data：`encryptedTravelId`、`status`（暂停为 `paused`，恢复为 `running`）。

### 6. 结束

`POST /openapi/v1/travels/end`

Body：

- `encryptedTravelId`：必填。
- `failCode`：可选。当前仅支持 `TRAVEL_NO_STREAM_AUTO_END`，用于 enterTravel 后超时未收到推流的自动结束场景。

正常结束响应 data：`encryptedTravelId`、`status=completed`、`endedAt`、`durationSec`。

传入 `failCode=TRAVEL_NO_STREAM_AUTO_END` 时，响应 data 中 `status=failed`，并返回 `errorCode`、`errorMessage`。

### 7. 发送文本指令

`POST /openapi/v1/travels/instruct`

运行中的 Directing simple、Acting 和 Adventure 1.5 可提交 `encryptedTravelId` 与非空 `content`。可选的幂等键 `clientRequestId` 接受 1–32 位字母、数字、下划线或连字符。

响应 data：`encryptedTravelId`、`content`、`accepted`。`accepted=true` 表示已受理，可提示“指令已提交”。后续执行结果读取状态接口的 `userInstructions[].status`，画面效果需要单独观察。

同一 Adventure 1.5 会话中，重复文本（忽略首尾空白）在排队、处理或冷却窗口内只保留原记录，重复请求仍可返回 `accepted=true`。处理器不可用或入队失败时读取 `output.code` 和 `output.message`（`500002`、`500003`）。

剧本世界（`creationModel=scriptlist`）调用此接口会返回 `403006 INSTRUCT_NOT_ALLOWED`。如需修改剧本，请通过[服务端接口](./server-api-reference.md)执行 `update-script` 全量更新。

<a id="travel-example"></a>

## 七、Travel 运行态示例

按[测试清单第 1 至 5 步](./test-checklist.md#issue-token)准备 `TOKEN`、`WORLD_MODEL` 和未使用的 `TRAVEL_TICKET`。本例沿用 Directing 世界，`BAILIAN_API_HOST` 与签发临时 Key 时一致。以下请求会创建真实会话并消耗 ticket。curl 只验证 HTTP 接口，验证 RTC 播放请用 SDK。

### 7.1 进房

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

将实际返回的 `output.data.encryptedTravelId` 保存为 `TRAVEL_ID`。后续 HTTP 请求继续使用临时 Key `TOKEN`。`rtcConfig.token` 仅用于 RTC 鉴权。

### 7.2 轮询状态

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

### 7.3 结束体验

上例已开始推流，正常结束时只传 `encryptedTravelId`。如果在进房返回的 `noStreamAutoEndTimeoutSec` 内始终未见推流，在同一个请求体中加上 `"failCode":"TRAVEL_NO_STREAM_AUTO_END"`，此时预期状态为 `failed`。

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

回到[清单第 7 步](./test-checklist.md#travel-history)，用同一个 `TRAVEL_ID` 核对体验记录。
