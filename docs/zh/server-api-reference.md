# Happy Oyster Python Demo 服务端接口契约

本文档说明 Demo 的 `/server-api/*` 接口如何映射到百炼，以及各接口的请求和响应字段。自行实现服务端时，可参照接口总览中的路径映射直接调用百炼。

主 API Key 只保存在服务端。客户端（App / Web）从服务端获取临时 API Key（`token`）和一次性 Travel `ticket` 后，通过 SDK 直接连接百炼。进房、状态查询和运行中操作见[SDK 运行态参考](./openapi-client-api.md)。

## 一、通用约定

### 1.1 本地服务地址

本地默认地址：

```text
http://127.0.0.1:3000
```

所有业务接口都使用 `/server-api/*` 前缀。Python demo 再用服务端主 `DASHSCOPE_API_KEY` 调百炼 app 网关。

所有调用统一使用 `/server-api/*`，demo 不感知地域。

### 1.2 鉴权

本地调试调用 demo 接口时，客户端不需要传 `Authorization`。启动 Python demo 前必须配置百炼 API Host 和主 API Key：

```bash
export BAILIAN_API_HOST='your-api-host.maas.aliyuncs.com'
export DASHSCOPE_API_KEY='sk-...'
python3 server.py
```

`X-Happy-Oyster-Model` 是客户端与本 Demo 的 `/server-api/*` 代理接口之间自定义的路由约定。请求头指定百炼 App ID，Demo 将其写入上游路径 `/api/v2/apps/{APP_ID}/openapi/v1/...`。百炼 OpenAPI 和客户端 SDK 均不要求此头。

接入方可以自行选择路由方式，例如由服务端根据业务配置确定 App ID。同一世界的创建、查询、换票、SDK 进房和后续请求应使用同一个 App ID。签发临时 Key 无需指定 App。

| 入口 | `X-Happy-Oyster-Model` |
| --- | --- |
| Adventure 1.0 | `happyoyster-1.0-adventure` |
| Adventure 1.5 | `happyoyster-1.5-adventure` |
| Directing | `happyoyster-1.0-directing` |
| Acting | `happyoyster-1.0-acting` |

每个 App 代理请求都必须携带 `X-Happy-Oyster-Model`。请求头缺失、值为空、App ID 不在上表中或重复请求头取值冲突时，Demo 在本地返回 `PARAM_INVALID`。

Demo 在转发前移除该请求头。请求体和查询参数原样交给百炼校验，其中的 `mode` 和 `model` 不参与选路。

所有 App 代理响应都在 `X-Happy-Oyster-Model` 中回显上游路径使用的 App ID，包括上游返回的错误响应。Demo 忽略上游同名响应头，原样返回响应体。业务结果和实际体验模型分别以 `output.code` 和进房响应中的 `output.data.model` 为准。临时 Key 接口和本地错误响应不带此头。

Directing 和 Acting 的响应可能省略 `model` 或返回 `null`。后续请求继续使用原 App ID。

从百炼控制台的 API Key 页获取 `BAILIAN_API_HOST`。服务端请求百炼时使用 `Authorization: Bearer ${DASHSCOPE_API_KEY}`。

API Host 必须与同一账号、同一地域的 API Key 配套使用，否则网关可能返回 `AccessDenied` 或 `401`；各地域 API Key 相互独立，不能跨地域使用。

Demo 对所有上游请求使用主 API Key。查询构建状态的百炼接口也支持临时 Key。脚本更新由服务端使用主 API Key 调用。

生产接入时，三方服务端必须在 `/server-api/*` 外层增加自己的登录态、用户授权、租户隔离和资源归属校验。不要把未加业务鉴权的 demo 直接暴露给不可信客户端。

### 1.3 响应包装

除 `POST /server-api/temp-api-key` 的正常响应外，其余业务接口透传百炼 app 网关响应。正常业务数据位于 `output.data`：

```json
{
  "request_id": "xxx",
  "output": {
    "code": 0,
    "message": null,
    "data": {}
  }
}
```

判断规则：

- `output.code == 0`：业务成功。
- `output.code != 0`：开放接口业务错误。
- 顶层字符串 `code`：代理或网关层错误，例如 `ResponseTimeout`。

本地 demo 自己产生的错误只用于参数校验、未知路由或上游请求失败，例如：

```json
{
  "request_id": "随机 UUID",
  "output": {
    "code": "UPSTREAM_ERROR",
    "message": "[happyoyster-sdk-demo-python] Upstream OpenAPI request failed",
    "data": {}
  }
}
```

本地错误的 HTTP 状态统一为 `200`，`output.code` 为字符串，`output.message` 使用 `[happyoyster-sdk-demo-python]` 标识来源。

代理业务请求时，Demo 仅转发客户端的 `Accept`、`Content-Type`、`Content-Encoding` 和 `User-Agent`，使用服务端密钥请求上游。Demo 响应均带 `Cache-Control: no-store`。遇到上游重定向时，Demo 返回本地错误 `UPSTREAM_ERROR`，避免将凭证或请求体发往其他地址。

### 1.4 通用枚举

| 枚举        | 取值                                                                                 |
| ----------- | ------------------------------------------------------------------------------------ |
| `mode`      | `1 = adventure`，`2 = directing`，`3 = acting`                                           |
| 世界状态    | `generating` / `ready` / `failed`                                                    |
| Travel 状态 | `init` / `pending` / `running` / `completed` / `failed`；`pause` 响应会返回 `paused` |

### 1.5 当前用户模型

当前 demo 没有实现三方业务自己的用户体系，按单用户 / 单主 API Key 场景演示：不做业务用户登录、用户 ID 映射、租户隔离或资源归属二次校验。生产接入时，三方服务端需要在本 demo 外层补齐自己的用户鉴权与授权逻辑。

开放平台在百炼网关注入 `x-dashscope-workspace` 时按 `uid + workspace` 隔离 World 和 Travel；跨 workspace 的 World 通常按 `403001` 处理，Travel 通常按 `404000` 处理。调用方不得伪造该头。本 demo 只有一个固定 `BAILIAN_API_HOST` / `DASHSCOPE_API_KEY` 上游身份，不替代三方业务自身的租户隔离。

## 二、接口总览

下表中 `/openapi/v1/...` 路径拼接在 `https://${BAILIAN_API_HOST}/api/v2/apps/{APP_ID}` 后。签发临时 Key 使用独立地址 `https://${BAILIAN_API_HOST}/api/v1/tokens`。两端的 HTTP 方法相同。

查询参数使用驼峰命名，如 `pageSize`、`encryptedWorldId`。Demo 原样转发参数，误用 `page_size` 可能导致上游按默认分页大小返回。

| # | 接口 | 方法 | Demo 路径 | 百炼路径 | 调用时机 |
| --- | --- | --- | --- | --- | --- |
| 1 | 签发临时 API Key | POST | `/server-api/temp-api-key` | `/api/v1/tokens` | App 启动或临时 Key 即将过期时 |
| 2 | 创建世界 | POST | `/server-api/worlds` | `/openapi/v1/worlds` | 三方服务端创建世界 |
| 3 | 查询构建状态 | GET | `/server-api/worlds/build-status` | `/openapi/v1/worlds/build-status` | 创建世界后轮询 |
| 4 | 查询世界详情 | GET | `/server-api/worlds/detail` | `/openapi/v1/worlds/detail` | 确认单个世界状态和详情 |
| 5 | 获取 Travel ticket | POST | `/server-api/travel-credential` | `/openapi/v1/worlds/get-travel-credential` | 世界 `ready` 后换一次性 `ticket` |
| 6 | 查询世界列表 | GET | `/server-api/worlds` | `/openapi/v1/worlds` | 后台列表、调试或校验资源 |
| 7 | 查询 Travel 列表 | GET | `/server-api/travels` | `/openapi/v1/travels` | 服务端侧查看 Travel 记录 |
| 8 | 查询 Travel 产物 | GET | `/server-api/travels/artifacts` | `/openapi/v1/travels/artifacts` | Travel `completed` 后查产物 |
| 9 | ScriptList 全量更新 | POST | `/server-api/travels/update-script` | `/openapi/v1/travels/update-script` | 服务端侧更新 45 turn |
| 10 | 删除世界 | POST | `/server-api/worlds/delete` | `/openapi/v1/worlds/delete` | 测试结束或业务清理资源 |

推荐主链路：

```text
POST /server-api/worlds
  -> GET /server-api/worlds/build-status 轮询到 ready
  -> POST /server-api/temp-api-key
  -> POST /server-api/travel-credential
  -> 把 token 和 ticket 一并返回给客户端
```

ticket 有效期为 30 分钟，由 `enter-travel` 一次性消费。临时 API Key 过期刷新时，无需重新换取 ticket。

`async=false` 时，百炼最多等待 120 秒。若响应仍为 `generating`，请用返回的 `encryptedWorldId` 继续轮询构建状态。网关可能提前超时，建议使用异步创建。

请求示例和逐步验证方法见[联调清单](./test-checklist.md)。

世界管理请求使用 HTTP `User-Agent`，创建、删除和换票的请求体省略 `userAgent`。

## 三、接口详情

### 1. 签发临时 API Key

`POST /server-api/temp-api-key`

调用时机：需要给浏览器、移动 App 等不可信客户端调用 SDK 侧接口时。

请求 Query：

| 字段                | 类型    | 必填 | 说明                                           |
| ------------------- | ------- | ---- | ---------------------------------------------- |
| `expire_in_seconds` | integer | 否   | TTL 秒数，范围 `1..1800`；不传使用百炼默认 TTL |

请求 Body：

| 字段                | 类型    | 必填 | 说明                           |
| ------------------- | ------- | ---- | ------------------------------ |
| `expire_in_seconds` | integer | 否   | TTL 秒数，范围 `1..1800`       |
| `expireInSeconds`   | integer | 否   | `expire_in_seconds` 的驼峰别名 |

优先取 Query 中第一个 `expire_in_seconds` 值，即使它是空字符串。JSON 请求体可传 1 至 1800 的整数或仅由 ASCII 数字组成的十进制字符串。省略、JSON `null` 或空字符串使用上游默认时长。非法值返回 `PARAM_INVALID`。

服务端也可以直接调用百炼签发临时 Key。

```bash
curl -sS -X POST "https://${BAILIAN_API_HOST}/api/v1/tokens?expire_in_seconds=1800" \
  -H "Authorization: Bearer ${DASHSCOPE_API_KEY}"
```

正常响应不包 `output`：

```json
{
  "token": "st-****",
  "expires_at": 1744080369
}
```

本地参数错误：

```json
{
  "request_id": "随机 UUID",
  "output": {
    "code": "PARAM_INVALID",
    "message": "[happyoyster-sdk-demo-python] expire_in_seconds must be an integer between 1 and 1800",
    "data": {}
  }
}
```

Demo 将有效期转换为百炼 `POST /api/v1/tokens` 的查询参数 `expire_in_seconds`。省略时百炼默认签发 60 秒的临时 Key。临时 Key 到期自动失效，不能提前删除。

### 2. 创建世界

`POST /server-api/worlds`

调用时机：三方服务端创建世界。推荐传 `async=true` 或省略 `async`，再轮询构建状态。

请求 Body：

| 字段              | 类型    | 必填 | 说明                                              |
| ----------------- | ------- | ---- | ------------------------------------------------- |
| `async`           | boolean | 否   | 默认 `true`；`false` 同步等待，容易被网关超时打断 |
| `creationModel` | string | 否 | 默认 `simple`。Adventure 1.5 只支持 `simple`，仅 Directing 可以选择 `scriptlist` |
| `prompt`          | string  | 条件 | Adventure / Acting first_frame 与 Directing simple 必填；ScriptList 不接受 |
| `eventStyle`      | string  | 否   | `normal` / `dramatic`                             |
| `refWorldId`      | string  | 否   | 参考模板世界加密 ID                               |
| `perspective`     | string  | 条件 | Adventure 必填：`first_person` / `third_person`      |
| `uploadMode`      | string  | 否   | Adventure / Acting：仅 `first_frame` |
| `aspectRatio` | string | 否 | 仅 Acting：`9:16`（默认）/ `16:9`，图片画幅须匹配 |
| `firstFrameImage` | object  | 条件   | Adventure / Acting 与 ScriptList 必填；Directing simple 可选：`{ url 或 base64, referenceType }` |
| `resolution` | string | 否 | Directing 和 Adventure 1.5 支持 `480p`（默认）或 `720p`。Adventure 1.5 在创建时选定，进房继承世界档位；例如 `1080p` 返回 `400000` |
| `layout`          | string  | 否   | Directing：`Stable` / `Fast`                          |
| `narrative`       | string  | 否   | Directing：`Calm` / `Dramatic` / `Normal`             |
| `inputImages`     | array   | 否   | 额外参考图：`[{ url 或 base64, referenceType }]`      |
| `scriptList`      | object  | 条件 | `creationModel=scriptlist` 时必填                 |

图片引用对象 `firstFrameImage`、`inputImages[]`、`scriptList.subjects[].refImage` 使用 HTTP(S) `url` 或 `base64` 二选一，不能同时提供；`base64` 可用裸字符串或 `data:image/xxx;base64,...`。`referenceType` 可选，默认 `default`。解码后的 JPG/JPEG/PNG/WebP 图片单张严格小于 30MB、至多 4096×4096 像素；Adventure / Directing 首帧宽高比须为 `1.5..2.0`，Acting 首帧须匹配 `aspectRatio`（默认 `9:16`，也可为 `16:9`）。Demo 会原样转发图片 data URI，包括其中声明的 MIME 类型。

`prompt` 为空或纯空白会被上游视为缺失。Adventure / Acting 的 first_frame 和 Directing simple 必须传非空 `prompt`；ScriptList 创建使用 `scriptList.synopsis`。

`creationModel=scriptlist` 时仅用于 Directing 世界，需传 `firstFrameImage`（含 `url` 或 `base64` 之一）和 `scriptList`，不接受 `prompt`、`layout`、`narrative`、`inputImages`、`perspective`、`uploadMode`、`sceneImage`、`roleImage`、`scenePrompt`、`rolePrompt` 等字段。创建和 `update-script` 都要求 `scriptList.acts` 恰好 45 条，turn 按数组顺序覆盖 1 到 45、连续且不可重复。

**ScriptList 字段与约束**

| 字段 | 类型 | 创建必填 | 约束 |
| ---- | ---- | -------- | ---- |
| `scriptList.synopsis` | string | 是 | 最长 2000 字符；`update-script` 不消费 |
| `scriptList.videoTitle` | string | 否 | 最长 128 字符 |
| `scriptList.scene` / `style` / `speed` / `language` | string | 否 | 各最长 64 字符 |
| `scriptList.setting` | string | 否 | 最长 2000 字符 |
| `scriptList.soundtrack` | string | 否 | 最长 500 字符 |
| `scriptList.prologue` | string | 否 | 最长 1000 字符 |
| `scriptList.videoTags` | string[] | 否 | 最多 20 个，单项最长 32 字符 |
| `scriptList.subjects` | array | 否 | 最多 6 个；`update-script` 不消费 |
| `subjects[].label` | string | 否 | `[character_1]` 到 `[character_6]`，省略时按顺序补齐；不可重复 |
| `subjects[].name` / `gender` / `position` / `ethnicity` / `age` | string | 否 | 各最长 64 字符 |
| `subjects[].type` | string | 否 | `character` / `animal` / `creature` / `narrator` |
| `subjects[].refImage` | object | 否 | `{ url 或 base64, referenceType }`，遵循通用图片约束 |
| `subjects[].appearance` | string | 否 | 最长 500 字符 |
| `subjects[].voice` | string | 否 | 最长 200 字符 |
| `scriptList.acts` | array | 是 | 创建和更新均必须恰好 45 条 |
| `acts[].turn` | integer | 否 | 1 到 45；省略时使用数组位置，最终必须按顺序连续且不可重复 |
| `acts[].content` | string | 是 | 非空，单条最长 2000 字符，45 条合计最长 100000 字符；`[character_x]` 必须引用已定义主体 |
| `acts[].cameraType` | string | 否 | 默认 `Static`；`Static` / `Tracking` / `Pan Left` / `Pan Right` / `Tilt Up` / `Tilt Down` / `Push-in` / `Pull-out` / `POV Forward` / `POV Look Down` / `POV Look Up` / `POV Turn Left` / `POV Turn Right` |
| `acts[].shotSize` | string | 否 | 默认 `Medium`；`Wide` / `Medium` / `Close-up` |
| `acts[].cut` | string | 否 | 默认 `long-take`；`long-take` / `hard-cut` / `cut-in` / `cut-out` / `cutaway` / `cutback` / `camera movement transition` |

上游对本接口的参数错误统一返回 HTTP `200` 的 OpenAPI 业务信封：`Content-Type` 非 `application/json`、畸形 JSON、字段或枚举非法、图片对象同时传 `url` 与 `base64`、base64 为空或无法解码、图片超出大小/像素/比例限制、URL 非合法 HTTP(S) 图片地址等均为 `output.code=400000`。本 demo 透传该上游响应。

响应 `output.data`：

| 字段               | 类型        | 说明                              |
| ------------------ | ----------- | --------------------------------- |
| `encryptedWorldId` | string      | 加密世界 ID，后续查询和换凭证使用 |
| `status`           | string      | `generating` / `ready` / `failed` |
| `firstFrame`       | string/null | 首帧图地址                        |
| `model` | string/null | 世界受理创建时绑定的模型。账号须已开通该模型 |

### 3. 查询构建状态

`GET /server-api/worlds/build-status`

调用时机：创建世界后轮询，直到 `ready` 或 `failed`。

请求 Query：

| 字段               | 类型   | 必填 | 说明                      |
| ------------------ | ------ | ---- | ------------------------- |
| `encryptedWorldId` | string | 是   | 创建世界返回的加密世界 ID |

响应 `output.data`：

| 字段               | 类型         | 说明                                       |
| ------------------ | ------------ | ------------------------------------------ |
| `encryptedWorldId` | string       | 加密世界 ID                                |
| `status`           | string       | `generating` / `ready` / `failed`          |
| `firstFrame`       | string/null  | 首帧图地址                                 |
| `model` | string/null | 创建时绑定的世界模型，构建中、完成和失败时保持一致 |
| `width`、`height` | integer/null | Adventure 1.5 已取得的实际像素尺寸；未知时为 `null` |
| `name`             | string/null  | 世界名称，通常 `ready` 后返回              |
| `mode`             | integer/null | `1=adventure`，`2=directing`，`3=acting`，通常 `ready` 后返回 |

### 4. 查询世界详情

`GET /server-api/worlds/detail`

调用时机：确认单个世界状态和详情，建议世界 `ready` 后调用。

请求 Query：

| 字段               | 类型   | 必填 | 说明        |
| ------------------ | ------ | ---- | ----------- |
| `encryptedWorldId` | string | 是   | 加密世界 ID |

响应 `output.data`：

| 字段               | 类型        | 说明                        |
| ------------------ | ----------- | --------------------------- |
| `encryptedWorldId` | string      | 加密世界 ID                 |
| `name`             | string      | 世界名称                    |
| `status`           | string      | 世界状态                    |
| `mode`             | integer     | `1=adventure`，`2=directing`，`3=acting` |
| `model` | string/null | 世界创建时绑定的模型 |
| `prompt`           | string/null | 创建时的主题描述            |
| `creationModel` | string | 漫游固定为 `simple`。Directing 还可返回 `scriptlist` |
| `previewUrl`       | string/null | 世界预览地址                |
| `eventStyle`       | string/null | `normal` / `dramatic`       |
| `perspective`      | string/null | `first_person` / `third_person` |
| `uploadMode`       | string/null | `first_frame`（历史记录可能为 `scenario_role`） |
| `aspectRatio` | string/null | Acting：`9:16` / `16:9` |
| `resolution`       | string/null | `480p` / `720p`             |
| `layout`           | string/null | 运镜风格                    |
| `narrative`        | string/null | 叙事风格                    |
| `refWorldId`       | string/null | 参考模板世界加密 ID         |
| `firstFrameImage` / `sceneImage` / `roleImage` | object/null | 图片 URL / referenceType 回显 |
| `scenePrompt` / `rolePrompt` | string/null | 场景和角色提示词（如有） |
| `inputImages`      | array       | 额外参考图回显              |
| `scriptList`       | object/null | ScriptList 世界返回完整结构 |
| `createdAt`        | string      | 创建时间                    |
| `updatedAt`        | string      | 更新时间                    |

ScriptList 世界的 `prompt` 固定为 `null`，创建时持久化的完整剧本通过 `scriptList` 返回；图片字段不回显 base64。

### 5. 获取 Travel ticket

`POST /server-api/travel-credential`

调用时机：世界 `ready` 后调用。世界非 `ready` 通常返回 `403002`。

请求 Body：

| 字段               | 类型   | 必填 | 说明                     |
| ------------------ | ------ | ---- | ------------------------ |
| `encryptedWorldId` | string | 是   | 加密世界 ID              |

响应 `output.data`：

| 字段               | 类型    | 说明                                                            |
| ------------------ | ------- | --------------------------------------------------------------- |
| `ticket`           | string  | 一次性 Travel ticket，返回给客户端用于 `enter-travel` |
| `expiresIn`        | integer | 有效期秒数：1800（30 分钟） |
| `encryptedWorldId` | string  | 加密世界 ID                                                     |

向百炼换票时，服务端使用主 API Key 鉴权，请求体只需 `encryptedWorldId`，无需额外签名。仅刷新临时 API Key 无需重新换票。

### 6. 查询世界列表

`GET /server-api/worlds`

调用时机：后台列表、调试或校验当前主 API Key 下的资源。

请求 Query：

| 字段       | 类型    | 必填 | 说明                              |
| ---------- | ------- | ---- | --------------------------------- |
| `page`     | integer | 否   | 默认 `1`                          |
| `pageSize` | integer | 否   | 默认 `20`，最大 `100`             |
| `status`   | string  | 否   | `ready` / `failed` / `generating` |
| `model` | string | 否 | 列表筛选条件，由百炼校验。Adventure 1.5 仅接受 `happyoyster-1.5-adventure`，其他值返回 `400000` |

每次请求只指定一个 App ID。如需汇总多个入口的结果，请按 App ID 分别查询后合并。

响应 `output.data`：

| 字段         | 类型   | 说明     |
| ------------ | ------ | -------- |
| `items`      | array  | 世界列表 |
| `pagination` | object | 分页信息 |

`items[]`：

| 字段               | 类型        | 说明                        |
| ------------------ | ----------- | --------------------------- |
| `encryptedWorldId` | string      | 加密世界 ID                 |
| `name`             | string      | 世界名称                    |
| `status`           | string      | 世界状态                    |
| `mode`             | integer     | `1=adventure`，`2=directing`，`3=acting` |
| `model` | string/null | 此条记录对应世界的创建模型 |
| `previewUrl` | string/null | 世界预览地址，可能为空或省略 |
| `perspective`      | string/null | `first_person` / `third_person` |
| `creationModel` | string | 漫游固定为 `simple`。Directing 还可返回 `scriptlist` |
| `uploadMode`       | string/null | `first_frame`（历史记录可能为 `scenario_role`） |
| `aspectRatio` | string/null | Acting：`9:16` / `16:9` |
| `createdAt`        | string      | 创建时间                    |

`pagination`：

| 字段       | 类型    | 说明           |
| ---------- | ------- | -------------- |
| `page`     | integer | 当前页         |
| `pageSize` | integer | 每页数量       |
| `total`    | integer | 总数           |
| `hasMore`  | boolean | 是否还有下一页 |

### 7. 查询 Travel 列表

`GET /server-api/travels`

调用时机：已有客户端侧 Travel 后，服务端侧查看 Travel 记录。

请求 Query：

| 字段               | 类型    | 必填 | 说明                                                    |
| ------------------ | ------- | ---- | ------------------------------------------------------- |
| `page`             | integer | 否   | 当前页                                                  |
| `model` | string | 否 | 列表筛选条件，由百炼校验。Adventure 1.5 仅接受 `happyoyster-1.5-adventure`，其他值返回 `400000` |
| `pageSize`         | integer | 否   | 每页数量                                                |
| `status`           | string  | 否   | `init` / `pending` / `running` / `completed` / `failed` |
| `encryptedWorldId` | string  | 否   | 按世界过滤                                              |

响应 `output.data`：

| 字段         | 类型   | 说明        |
| ------------ | ------ | ----------- |
| `items`      | array  | Travel 列表 |
| `pagination` | object | 分页信息    |

`items[]`：

| 字段                | 类型         | 说明                  |
| ------------------- | ------------ | --------------------- |
| `encryptedTravelId` | string       | 加密 Travel ID        |
| `status`            | string       | Travel 状态           |
| `mode`              | integer      | `1=adventure`，`2=directing`，`3=acting` |
| `encryptedWorldId`  | string       | 加密世界 ID           |
| `model` | string/null | 该条记录的体验模型 |
| `durationSec`       | integer/null | 时长秒数              |
| `createdAt`         | string       | 创建时间              |
| `endedAt`           | string/null  | 结束时间              |

### 8. 查询 Travel 产物

`GET /server-api/travels/artifacts`

调用时机：Travel `completed` 后查询产物。

请求 Query：

| 字段                | 类型   | 必填 | 说明           |
| ------------------- | ------ | ---- | -------------- |
| `encryptedTravelId` | string | 是   | 加密 Travel ID |

响应 `output.data`：

| 字段                | 类型   | 说明             |
| ------------------- | ------ | ---------------- |
| `encryptedTravelId` | string | 加密 Travel ID   |
| `composeStatus`     | string | 合成变体聚合状态 |
| `video`             | object | 固定四类视频产物 |

`video` 固定包含 `original`、`withWatermark`、`withInstruction`、`withInstructionAndWatermark` 四个字段。每个值结构：

| 字段          | 类型         | 说明                                   |
| ------------- | ------------ | -------------------------------------- |
| `url`         | string/null  | 视频地址；`processing` 时为 `null`     |
| `status`      | string       | `ready` / `processing` / `unavailable` |
| `resolution`  | string/null  | 原片命中 720P 时为 `720p`，否则 `null` |
| `durationSec` | integer/null | 当前实现通常为 `null`                  |

### 9. ScriptList 全量更新

`POST /server-api/travels/update-script`

调用时机：Directing ScriptList Travel 处于可更新状态时，全量替换当前 Travel 后续剧本 acts。

请求 Body：

| 字段                | 类型   | 必填 | 说明 |
| ------------------- | ------ | ---- | ---- |
| `encryptedTravelId` | string | 是   | 加密 Travel ID |
| `scriptList`        | object | 是   | 全量剧本容器；schema 与创建世界一致，当前更新只消费 `acts` |
| `scriptList.acts`   | array  | 是   | 必须恰好 45 条，turn 从 1 到 45 连续且不可重复 |
| `userAgent`         | string | 否   | Travel 控制类客户端标识；优先于 HTTP `User-Agent` |

`update-script` 仅替换 `acts`。上游忽略 `subjects`、`synopsis`、`scene` 和 `style` 等世界级字段，继续使用创建世界时保存的值。每个 act 的字段和限制见创建世界的 ScriptList 表。

响应 `output.data`：

| 字段                | 类型    | 说明 |
| ------------------- | ------- | ---- |
| `encryptedTravelId` | string  | 加密 Travel ID |
| `accepted`          | boolean | 是否已接受并进入处理队列 |
| `turnCount`         | integer | 本次更新的 turn 数，固定为 `45` |

常见业务错误：`400000`（acts 非 45 条、turn 重复/越界、枚举非法等）、`403004`（剧本内容安审拦截）、`404000`（Travel 不存在或无活跃 processor）、`409000`（Travel 状态不可更新）、`500000`（下游处理失败）。

### 10. 删除世界

`POST /server-api/worlds/delete`

调用时机：测试结束或业务清理资源。

请求 Body：

| 字段               | 类型   | 必填 | 说明        |
| ------------------ | ------ | ---- | ----------- |
| `encryptedWorldId` | string | 是   | 加密世界 ID |

响应 `output.data`：

| 字段               | 类型    | 说明         |
| ------------------ | ------- | ------------ |
| `encryptedWorldId` | string  | 加密世界 ID  |
| `deleted`          | boolean | 是否删除成功 |

## 四、常见错误

| 错误                            | 来源                 | 说明                               |
| ------------------------------- | -------------------- | ---------------------------------- |
| `BAILIAN_API_HOST is required` | Python demo         | 启动前没有配置百炼 API Host |
| `DASHSCOPE_API_KEY is required` | Python demo            | 启动前没有配置主 API Key           |
| `PARAM_INVALID` | Python demo | 路由参数或临时 Key 参数非法 |
| `400000` | 开放接口 | 上游参数校验失败 |
| `400005` | 开放接口 | 未绑定版本的入口收到未知或不兼容的模型。Adventure 1.5 专用入口模型不匹配时返回 `400000` |
| `403002`                        | 开放接口             | 世界未 ready，不能换 Travel ticket   |
| `403003`                        | 开放接口             | 管理类或仅服务端接口未使用主 API Key (`MAIN_API_KEY_REQUIRED`) |
| `403005` | 开放接口 | 输入图片涉及版权或 IP 违规（`CONTENT_COPYRIGHT_VIOLATION`） |
| `ResponseTimeout`               | 网关                 | 下游响应超时，常见于 `async=false` |
| `UPSTREAM_ERROR`                | Python demo            | Python demo 请求上游失败或本地超时   |

<a id="server-examples"></a>

## 五、服务端直连百炼示例

在配置了 `BAILIAN_API_HOST` 和主密钥 `DASHSCOPE_API_KEY` 的服务端执行。以下请求直接访问百炼，App ID 写入路径。使用 Demo 联调时，按[测试清单](./test-checklist.md)调用对应的本地接口即可。

### 5.1 查询世界列表

```bash
WORLD_MODEL=${WORLD_MODEL:-happyoyster-1.0-directing}
curl -sS "https://${BAILIAN_API_HOST}/api/v2/apps/${WORLD_MODEL}/openapi/v1/worlds?page=1&pageSize=10" \
  -H "Authorization: Bearer ${DASHSCOPE_API_KEY}"
```

```json
{
  "request_id": "example-list",
  "output": {
    "code": 0,
    "message": null,
    "data": {
      "items": [],
      "pagination": { "page": 1, "pageSize": 10, "total": 0, "hasMore": false }
    }
  }
}
```

<a id="create-world-example"></a>

### 5.2 异步创建 Directing 世界

```bash
WORLD_MODEL=happyoyster-1.0-directing
curl -sS "https://${BAILIAN_API_HOST}/api/v2/apps/${WORLD_MODEL}/openapi/v1/worlds" \
  -H "Authorization: Bearer ${DASHSCOPE_API_KEY}" \
  -H 'Content-Type: application/json' \
  -d '{
    "async": true,
    "prompt": "一座漂浮在云端的古城",
    "resolution": "720p",
    "layout": "Stable",
    "narrative": "Dramatic"
  }'
```

```json
{
  "request_id": "example-create",
  "output": {
    "code": 0,
    "message": null,
    "data": {
      "encryptedWorldId": "Zm9vYmFyMTIz",
      "status": "generating",
      "firstFrame": null
    }
  }
}
```

将 `output.data.encryptedWorldId` 保存为 `WORLD_ID`。保持 `WORLD_MODEL` 不变，按[清单第 3 步](./test-checklist.md#build-status)轮询至 `ready` 后换票。若创建的是 Adventure 1.5 世界，响应还会包含 `output.data.model="happyoyster-1.5-adventure"`。

### 5.3 业务错误

使用临时 Key 调用需要主 API Key 的接口时，检查 `output.code`。

```json
{
  "request_id": "example-error",
  "output": {
    "code": 403003,
    "message": "This operation requires the main API Key.",
    "data": null
  }
}
```
