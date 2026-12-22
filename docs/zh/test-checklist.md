# Happy Oyster Python Demo 接口测试清单


本文档用于验证 `happyoyster-sdk-demo-python` 暴露的 `/server-api/*` 接口。先签发临时 API Key（`token`），再创建世界。构建完成后，使用世界 ID 换取一次性 Travel ticket。客户端（App / Web）用临时 Key 和 ticket 进房，结束体验后查询记录和产物，最后清理资源。

按下文顺序执行 curl 示例并核对结果。服务端请求和响应字段见[服务端接口参考](./server-api-reference.md)，客户端进房及后续操作见[SDK 运行态参考](./openapi-client-api.md)。

这些 curl 面向本地联调环境。生产接入时，三方服务端必须在 `/server-api/*` 外层增加自己的业务登录、授权、租户隔离和资源归属校验。

## 一、测试前准备

启动前必须配置百炼 API Host 和主 API Key：

```bash
export BAILIAN_API_HOST='your-api-host.maas.aliyuncs.com'
export DASHSCOPE_API_KEY='sk-...'
python3 server.py
```

所有请求使用 `/server-api/*`。代理请求通过 `X-Happy-Oyster-Model` 指定 App ID。临时 API Key 接口无需路由头。

使用 `curl -i` 核对各 App 的代理响应头 `X-Happy-Oyster-Model`，确认其与请求的 App ID 一致。业务结果以 `output.code` 为准。临时 Key 接口和本地错误响应无此头。

从百炼控制台 API Key 页获取 `BAILIAN_API_HOST`。Demo 用所选 App ID 拼接 `https://{BAILIAN_API_HOST}/api/v2/apps/{APP_ID}`。

API Host 必须与同一账号、同一地域的 API Key 配套使用，否则网关可能返回 `AccessDenied` 或 `401`；各地域 API Key 相互独立，不能跨地域使用。

要求 Python `>= 3.9`。当前工程没有运行时依赖，不需要额外安装 Web 框架。

### 本地地址与端口

默认监听本机地址：

```text
http://127.0.0.1:3000
```

如需切换端口，通过 `PORT` 环境变量启动：

```bash
PORT=3100 python3 server.py
```

对应访问地址改为：

```text
http://127.0.0.1:3100
```

Android Debug 版建议保留默认的本机监听地址。手机开启 USB 调试并连接电脑后，执行 `adb reverse tcp:3000 tcp:3000`，网关地址填 `http://127.0.0.1:3000/server-api`。Release 版需要 HTTPS 网关。

如需通过 Wi-Fi 测试，仅在隔离的可信网络中使用以下配置。监听 `0.0.0.0` 后，能访问该端口的其他设备也可以申请临时密钥。

```bash
HOST=0.0.0.0 python3 server.py
```

若同时切换端口，把 `HOST` 和 `PORT` 一起传入：

```bash
HOST=0.0.0.0 PORT=3100 python3 server.py
```

查询电脑 Wi-Fi IP：

```bash
ipconfig getifaddr en0
```

假设输出为 `192.168.1.23`，手机和电脑连接同一个 Wi-Fi 后，手机访问对应端口：

```text
http://192.168.1.23:3000/server-api
http://192.168.1.23:3100/server-api
```

这是手机直接访问电脑 Python demo，不需要在手机 Wi-Fi 里配置代理。只有需要把 App 原本访问的线上域名转发到电脑抓包或本地服务时，才需要配置代理工具。若无法访问，检查 macOS 防火墙、同一局域网和访客网络隔离。

通用响应约定：

- 除 `POST /server-api/temp-api-key` 外，业务响应在 `output` 内。
- 成功判断：`output.code == 0`。
- 业务数据：读取 `output.data`。
- 若返回顶层字符串 `code`，按代理或网关层错误处理。
- 本 demo 自身错误读取 `output.code`，其 `output.message` 以 `[happyoyster-sdk-demo-python]` 开头；百炼响应保持原样。
- World 管理请求使用 HTTP `User-Agent`，创建、删除和换票的请求体省略 `userAgent`。Android SDK 0.3.3 在进房、发送指令和结束体验时自动传入请求体字段 `userAgent`，在查询 Travel 状态时自动附带同名查询参数。
- 当前 demo 按单用户 / 单主 API Key 场景演示，不做业务用户隔离。
- 四个模型共用一个工作空间。SDK 使用与服务端相同的 `BAILIAN_API_HOST`。切换模型时，更新业务请求的 `X-Happy-Oyster-Model` 和 `SDKConfig.model`，无需更换 Host。申请临时密钥时省略模型头。请勿自行构造 `x-dashscope-*` 或 `X-Ho-*` 请求头。

在运行 curl 的终端中设置与 Demo 相同的 `BAILIAN_API_HOST`（裸域名），并按步骤记录以下变量。请勿将密钥或 ticket 写入脚本或日志。

```bash
TOKEN='第 1 步响应顶层的 token'
WORLD_MODEL='第 2 步选定的 App ID'
WORLD_ID='创建世界后填入 encryptedWorldId'
TRAVEL_TICKET='获取 Travel ticket 后填入 ticket'
TRAVEL_ID='已有客户端侧 Travel 后填入 encryptedTravelId'
```

## 二、临时 API Key 测试

<a id="issue-token"></a>

### 1. 签发临时 API Key

调用时机：客户端需要调用 SDK 侧接口时。客户端完整进房同时需要 token 和 Travel ticket，两者不是二选一。

接口：

```text
POST /server-api/temp-api-key
```

Query 示例：

```bash
curl -sS -X POST 'http://127.0.0.1:3000/server-api/temp-api-key?expire_in_seconds=1800'
```

Body 示例：

```bash
curl -sS -X POST 'http://127.0.0.1:3000/server-api/temp-api-key' \
  -H 'Content-Type: application/json' \
  -d '{"expire_in_seconds":1800}'
```

入参：

- `expire_in_seconds`：可选，TTL 秒数，范围 `1..1800`。
- `expireInSeconds`：可选，JSON body 中可用的驼峰别名。

正常出参不包 `output`：

```json
{
  "token": "st-****",
  "expires_at": 1744080369
}
```

把顶层 `token` 保存为 `TOKEN`。进房前如已过期，重新执行本步并更新 `TOKEN`，无需重新换票。

本地参数错误出参：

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

建议额外测两个错误用例：

```bash
curl -sS -X POST 'http://127.0.0.1:3000/server-api/temp-api-key?expire_in_seconds=0'
curl -sS -X POST 'http://127.0.0.1:3000/server-api/temp-api-key' \
  -H 'Content-Type: application/json' \
  -d '{bad json'
```

## 三、主链路测试

### 2. 创建世界

完成临时 Key 测试后创建世界。建议使用 `async=true` 或省略 `async`。

接口：

```text
POST /server-api/worlds
```

在同一个终端中选一个创建示例执行。`WORLD_MODEL` 是 Demo 和客户端 SDK 共用的 App ID。切换世界时同步更新 `WORLD_MODEL` 和 `WORLD_ID`。

如需绕过 Demo 对照上游请求，可在服务端改用[百炼创建示例](./server-api-reference.md#create-world-example)，取得 `WORLD_ID` 后直接进入第 3 步，避免重复创建。

Directing 示例：

```bash
WORLD_MODEL=happyoyster-1.0-directing
curl -sS -i -X POST 'http://127.0.0.1:3000/server-api/worlds' \
  -H "X-Happy-Oyster-Model: $WORLD_MODEL" \
  -H 'Content-Type: application/json' \
  -d '{
    "async": true,
    "prompt": "一座漂浮在云端的古城",
    "resolution": "720p",
    "layout": "Stable",
    "narrative": "Dramatic"
  }'
```

Adventure 首帧示例（URL）

默认示例使用 1.5。验证 1.0 时，将下方的 `WORLD_MODEL` 改为 `happyoyster-1.0-adventure`，并省略 `resolution`。后续步骤沿用该 App ID。

`https://cdn.example.com/*.jpg` 是占位资源地址，直接复制会请求失败；联调时请替换为真实、可公网访问且图片格式正确的素材 URL。

```bash
WORLD_MODEL=happyoyster-1.5-adventure
curl -sS -i -X POST 'http://127.0.0.1:3000/server-api/worlds' \
  -H "X-Happy-Oyster-Model: $WORLD_MODEL" \
  -H 'Content-Type: application/json' \
  -d '{
    "resolution": "720p",
    "async": true,
    "prompt": "一座漂浮在云端的古城",
    "perspective": "first_person",
    "uploadMode": "first_frame",
    "firstFrameImage": {
      "url": "https://cdn.example.com/a.jpg",
      "referenceType": "default"
    }
  }'
```

Adventure 1.5 首帧示例（Base64）

将 `IMAGE_PATH` 改为本地横屏图片路径。`curl` 从标准输入读取 JSON，避免大图片的 Base64 超出命令行参数长度限制。

```bash
WORLD_MODEL=happyoyster-1.5-adventure
IMAGE_PATH='your-image.png'
if [ -f "$IMAGE_PATH" ] && [ -s "$IMAGE_PATH" ] && [ -r "$IMAGE_PATH" ]; then
  curl -sS -i -X POST 'http://127.0.0.1:3000/server-api/worlds' \
    -H "X-Happy-Oyster-Model: $WORLD_MODEL" \
    -H 'Content-Type: application/json' \
    --data-binary @- <<JSON
{
  "async": true,
  "prompt": "雨夜霓虹街道",
  "perspective": "first_person",
  "uploadMode": "first_frame",
  "firstFrameImage": {
    "base64": "$(base64 < "$IMAGE_PATH" | tr -d '\r\n')"
  }
}
JSON
else
  printf '图片不存在、为空或无法读取（%s）\n' "$IMAGE_PATH" >&2
fi
```

Acting first_frame 示例（默认竖屏）：

`https://cdn.example.com/portrait.jpg` 是占位地址，联调时请替换为可访问的竖屏图片 URL。

```bash
WORLD_MODEL=happyoyster-1.0-acting
curl -sS -i -X POST 'http://127.0.0.1:3000/server-api/worlds' \
  -H "X-Happy-Oyster-Model: $WORLD_MODEL" \
  -H 'Content-Type: application/json' \
  -d '{
    "async": true,
    "prompt": "牡蛎向导欢迎来访者",
    "uploadMode": "first_frame",
    "aspectRatio": "9:16",
    "firstFrameImage": {"url": "https://cdn.example.com/portrait.jpg"}
  }'
```

主要入参：

- 分别验证 Adventure 1.0 和 1.5 的响应头。移除 `X-Happy-Oyster-Model`、传入未知 App ID 或发送取值冲突的重复请求头，均应返回 `PARAM_INVALID`。
- `async`：可选，默认 `true`；`false` 会同步等待，最长可能到 120 秒。
- `prompt`：Adventure / Acting 的 first_frame 和 Directing simple 必填；ScriptList 使用 `scriptList.synopsis`。
- `eventStyle`：可选，`normal` / `dramatic`。
- `refWorldId`：可选，参考模板世界加密 ID。
- Adventure：`perspective` 和 `firstFrameImage` 必填；`uploadMode` 缺省为 `first_frame`，也只支持此值。
- Acting：`firstFrameImage` 必填；`aspectRatio` 缺省 `9:16`，也可传 `16:9` 并提供匹配画幅的图片。
- Directing：`resolution` 缺省 `480p`；`layout`、`narrative`、`firstFrameImage`、`inputImages` 可选。
- 图片对象：`firstFrameImage`、`inputImages[]`、`scriptList.subjects[].refImage` 使用 HTTP(S) `url` 或裸字符串/data URI `base64` 二选一。JPG/JPEG/PNG/WebP 单张严格小于 30MB、至多 4096×4096 像素；Adventure / Directing 首帧宽高比为 `1.5..2.0`，Acting 按所选竖屏或横屏画幅校验。
- ScriptList 创建和 `update-script` 都要求恰好 45 条 acts，turn 从 1 到 45 按顺序连续且不可重复。逐项断言完整 schema：创建必填 `synopsis`；subjects 最多 6 个且 label/type/各文本长度合法；content 单条最多 2000、合计最多 100000；`cameraType`、`shotSize`、`cut` 只能使用文档列出的枚举。

检查路由参数有效、请求头完整时的创建错误。上游对非 `application/json` 的 Content-Type、畸形 JSON、非法枚举或不合规图片应返回 HTTP `200` 和 `output.code=400000`。

成功后重点看：

- `output.data.encryptedWorldId`：保存为 `WORLD_ID`。
- `output.data.status`：通常为 `generating`，也可能直接为 `ready`。
- `output.data.firstFrame`：首帧信息。
- Adventure 1.5 的 `output.data.model` 应与 `WORLD_MODEL` 一致。Directing 和 Acting 的 `model` 可以为 `null` 或省略，后续请求继续使用示例中设置的 `WORLD_MODEL`。

下一步：用 `WORLD_ID` 轮询构建状态。

<a id="build-status"></a>

### 3. 轮询构建状态

调用时机：创建世界后循环调用，直到 `status` 为 `ready` 或 `failed`。

接口：

```text
GET /server-api/worlds/build-status
```

示例：

```bash
curl -sS "http://127.0.0.1:3000/server-api/worlds/build-status?encryptedWorldId=$WORLD_ID" \
  -H "X-Happy-Oyster-Model: $WORLD_MODEL"
```

入参 Query：

- `encryptedWorldId`：必填，创建世界返回的加密世界 ID。

成功后重点看：

- `output.data.status`：`generating` / `ready` / `failed`。
- `output.data.name`：仅 `ready` 后通常有值。
- `output.data.mode`：仅 `ready` 后通常有值。
- 对于 Adventure 1.5，构建中、完成或失败时的 `output.data.model` 均应与创建时一致。
- 对已知尺寸的世界，比较 `output.data.width`、`output.data.height` 与实际像素。另测还未取得尺寸的响应，两个字段可为 `null`；旧响应也可能省略字段。
- `output.data.firstFrame`：首帧信息。

下一步：`ready` 后查世界详情，或直接获取 Travel ticket。

### 4. 查询世界详情

调用时机：世界创建后确认详情，建议在 `ready` 后测。

接口：

```text
GET /server-api/worlds/detail
```

示例：

```bash
curl -sS "http://127.0.0.1:3000/server-api/worlds/detail?encryptedWorldId=$WORLD_ID" \
  -H "X-Happy-Oyster-Model: $WORLD_MODEL"
```

入参 Query：

- `encryptedWorldId`：必填。

成功后重点看：

- `output.data.encryptedWorldId`
- `output.data.name`
- `output.data.status`
- `output.data.mode`
- `output.data.prompt`
- `output.data.previewUrl`
- `output.data.creationModel`
- 对于 Adventure 1.5，`output.data.model` 应与创建记录一致。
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
- `output.data.scriptList`：ScriptList 世界必须返回创建时持久化的完整结构，且 `prompt=null`
- `output.data.createdAt`
- `output.data.updatedAt`

下一步：获取 Travel ticket。

### 5. 获取 Travel ticket

调用时机：世界 `ready` 后调用。世界未 ready 会返回 `403002`。

推荐接口：

```text
POST /server-api/travel-credential
```

示例：

```bash
curl -sS -i -X POST 'http://127.0.0.1:3000/server-api/travel-credential' \
  -H "X-Happy-Oyster-Model: $WORLD_MODEL" \
  -H 'Content-Type: application/json' \
  -d "{\"encryptedWorldId\":\"$WORLD_ID\"}"
```

入参 Body：

- `encryptedWorldId`：必填。

成功后重点看：

- `output.data.ticket`：保存为 `TRAVEL_TICKET`，与 token 一并交给客户端。
- `output.data.expiresIn`：1800 秒（30 分钟）；ticket 只能消费一次。
- `output.data.encryptedWorldId` 应与取票时的 `WORLD_ID` 一致。

同一张 ticket 只能选择一种进房方式。

- **验证播放和交互**时，使用 `BAILIAN_API_HOST`、`WORLD_MODEL` 和 `TOKEN` 初始化 SDK，用 `TRAVEL_TICKET` 进房，保存 SDK 返回的 `encryptedTravelId` 为 `TRAVEL_ID`。退出时通过 SDK 结束体验。
- **验证 HTTP 接口**时，按[运行态完整示例](./openapi-client-api.md#travel-example)用 curl 进房、轮询并结束体验，保留 `TRAVEL_ID`。如需再用 SDK 进房，请重新执行第 5 步换票。

进房后核对返回的 `model`（如有）与 `WORLD_MODEL` 一致。体验时长、分辨率、指令和错误码见[客户端 OpenAPI 文档](./openapi-client-api.md)。

### 5.1 可选：ScriptList 全量更新（服务端侧）

调用时机：客户端已经用 ScriptList 世界进入 Directing Travel，且需要运行中全量替换 45 turn acts。

接口：

```text
POST /server-api/travels/update-script
```

将 `TRAVEL_ID` 设为当前 ScriptList 局的实际 ID。先生成 45 条 acts 的请求文件。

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

使用 Directing 路由提交刚生成的文件。

```bash
curl -sS -X POST 'http://127.0.0.1:3000/server-api/travels/update-script' \
  -H 'X-Happy-Oyster-Model: happyoyster-1.0-directing' \
  -H 'Content-Type: application/json' \
  -d @scriptlist-update.json
```

`scriptList.acts` 必须恰好 45 条，并按数组顺序包含从 1 到 45 的每个连续 turn。补测 44/46 条、重复或乱序 turn、空 content、单条/合计超长以及非法 `cameraType` / `shotSize` / `cut`，均断言 `400000`。上游只消费 acts，`subjects` 与 `synopsis` 等 world 级字段会沿用创建世界时的数据。

### 6. 查询世界列表

调用时机：验证当前主 API Key 下的世界记录，或按状态过滤。

如需对照[百炼列表请求与分页响应](./server-api-reference.md#server-examples)，请沿用当前世界的 `WORLD_MODEL`。

接口：

```text
GET /server-api/worlds
```

示例：

```bash
curl -sS -i "http://127.0.0.1:3000/server-api/worlds?page=1&pageSize=20" \
  -H "X-Happy-Oyster-Model: $WORLD_MODEL"
if [[ "$WORLD_MODEL" == *-adventure ]]; then
  curl -sS -i "http://127.0.0.1:3000/server-api/worlds?page=1&pageSize=20&model=$WORLD_MODEL" \
    -H "X-Happy-Oyster-Model: $WORLD_MODEL"
fi
```

入参 Query：

- `page`：可选，默认 `1`。
- `pageSize`：可选，默认 `20`，最大 `100`。
- `status`：可选，`ready` / `failed` / `generating`。
- `model` 可选。验证 Adventure 模型筛选时使用当前 `WORLD_MODEL`。

成功后重点看：

- `output.data.items[]`
- `output.data.pagination.page`
- `output.data.pagination.pageSize`
- `output.data.pagination.total`
- `output.data.pagination.hasMore`

`items[]` 主要字段：

- `encryptedWorldId`
- `name`
- `status`
- `mode`
- `model`（仅 Adventure 1.5 要求返回）
- `perspective`
- `creationModel`
- `uploadMode`
- `createdAt`

<a id="travel-history"></a>

### 7. 查询 Travel 列表

调用时机：已有客户端侧 Travel 后，服务端侧查看 Travel 记录。

接口：

```text
GET /server-api/travels
```

示例：

```bash
curl -sS -i "http://127.0.0.1:3000/server-api/travels?page=1&pageSize=20" \
  -H "X-Happy-Oyster-Model: $WORLD_MODEL"
if [[ "$WORLD_MODEL" == *-adventure ]]; then
  curl -sS -i "http://127.0.0.1:3000/server-api/travels?page=1&pageSize=20&model=$WORLD_MODEL" \
    -H "X-Happy-Oyster-Model: $WORLD_MODEL"
fi
```

入参 Query：

- `page`：可选。
- `pageSize`：可选。
- `status`：可选，例如 `running` / `completed` / `failed`。
- `encryptedWorldId`：可选，用于查某个世界下的 Travel。
- `model` 可选。验证 Adventure 模型筛选时使用当前 `WORLD_MODEL`。

成功后重点看：

- `output.data.items[]`
- `output.data.pagination`

`items[]` 主要字段：

- 找到 `encryptedTravelId` 与进房时保存的 `TRAVEL_ID` 一致的记录。该记录的 `status` 为 `completed` 时，使用同一个 ID 执行第 8 步。
- `status`
- `mode`
- `model`（仅 Adventure 1.5 要求返回）
- `encryptedWorldId`
- `durationSec`
- `createdAt`
- `endedAt`

检查两个列表的分页。分别比较 Adventure 1.0 和 1.5 带与不带 `model` 筛选的结果，核对响应头和记录中的 `model`（如有）与当前 App 一致。更改筛选值不应改变路由。筛选条件由百炼校验，检查其返回的 `output.code`。

下一步：Travel 完成后查产物。

### 8. 查询 Travel 产物

调用时机：Travel 状态为 `completed` 后调用。

接口：

```text
GET /server-api/travels/artifacts
```

示例：

```bash
curl -sS "http://127.0.0.1:3000/server-api/travels/artifacts?encryptedTravelId=$TRAVEL_ID" \
  -H "X-Happy-Oyster-Model: $WORLD_MODEL"
```

入参 Query：

- `encryptedTravelId`：必填。

成功后重点看：

- `output.data.encryptedTravelId`
- `output.data.composeStatus`
- `output.data.video`

`video` 固定包含 `original`、`withWatermark`、`withInstruction`、`withInstructionAndWatermark` 四类变体。每个值结构：

```json
{
  "url": "https://example.com/video.mp4",
  "status": "ready",
  "resolution": "720p",
  "durationSec": null
}
```

### 9. 删除世界

调用时机：测试结束清理资源。

接口：

```text
POST /server-api/worlds/delete
```

示例：

```bash
curl -sS -X POST 'http://127.0.0.1:3000/server-api/worlds/delete' \
  -H "X-Happy-Oyster-Model: $WORLD_MODEL" \
  -H 'Content-Type: application/json' \
  -d "{\"encryptedWorldId\":\"$WORLD_ID\"}"
```

入参 Body：

- `encryptedWorldId`：必填。

成功后重点看：

- `output.data.encryptedWorldId`
- `output.data.deleted`

## 四、常见失败点

- `BAILIAN_API_HOST is required`：启动前没有配置百炼 API Host。
- `DASHSCOPE_API_KEY is required`：启动前没有配置主 API Key。
- `403002 WORLD_NOT_READY`：世界还没 ready 就获取 Travel ticket。
- `403003 MAIN_API_KEY_REQUIRED`：用临时 API Key 调了管理类或仅服务端接口；支持临时 Key 的 SDK 运行态接口应使用临时 Key。
- `TRAVEL_NO_STREAM_AUTO_END`：客户端开始体验后超过 `noStreamAutoEndTimeoutSec` 仍未收到推流，应结束并标记失败。
- `400000 PARAM_INVALID`：字段名、类型或必填项不符合接口要求。
- 本地参数、路由、配置或上游连接错误：HTTP 状态为 `200`，读取字符串 `output.code` 和以 `[happyoyster-sdk-demo-python]` 开头的 `output.message`。
