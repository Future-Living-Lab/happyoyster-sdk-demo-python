# Happy Oyster Python Demo 接口测试清单


本文档用于验证 `happyoyster-sdk-demo-python` 暴露的 `/server-api/*` 接口。主链路为“创建世界 -> 等待构建 -> 签发临时 API Key（下文简称 `token`）并换取一次性 Travel ticket -> 查询服务端记录 -> 清理资源”。

接口清单、入参和出参的唯一契约文档见 [`server-api-reference.md`](server-api-reference.md)。下方编号章节是供接入方执行的联调清单，列出建议顺序、可复制的 curl 命令和每一步要观察的字段。

这些 curl 面向本地联调环境。生产接入时，三方服务端必须在 `/server-api/*` 外层增加自己的业务登录、授权、租户隔离和资源归属校验。

## 一、测试前准备

启动前必须配置百炼 API Host 和主 API Key：

```bash
export BAILIAN_API_HOST='llm-<your-workspace-id>.cn-beijing.maas.aliyuncs.com'
export DASHSCOPE_API_KEY='sk-...'
python3 server.py
```

从百炼控制台 API Key 页获取 `BAILIAN_API_HOST`。Demo 按模式和模型选择 `https://{BAILIAN_API_HOST}/api/v2/apps/{APP_ID}`。Adventure 1.5 使用 `happyoyster-1.5-adventure`。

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

手机真机自测时，改为监听所有网卡：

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

创建和列举世界时从 body/query 读取 `mode`；后续请求传与世界模式一致的 `X-Happy-Oyster-Mode: 1|2|3`。

通用响应约定：

- 除 `POST /server-api/temp-api-key` 外，业务响应在 `output` 内。
- 成功判断：`output.code == 0`。
- 业务数据：读取 `output.data`。
- 若返回顶层字符串 `code`，按代理或网关层错误处理。
- `mode` 使用数值：`1=adventure`，`2=directing`，`3=acting`，不要传字符串。
- World 管理请求使用 HTTP `User-Agent`，创建、删除和换票的请求体省略 `userAgent`。Android SDK 0.3.2 在进房、发送指令和结束体验时自动传入请求体字段 `userAgent`，在查询 Travel 状态时自动附带同名查询参数。
- 当前 demo 按单用户 / 单主 API Key 场景演示，不做业务用户隔离。
- 百炼网关注入 workspace 时，World / Travel 按 `uid + workspace` 隔离；跨 workspace 的 World 断言 `403001`，Travel 断言 `404000`。不要自行构造 `x-dashscope-*` / `X-Ho-*` Header。

测试时建议记录这些变量：

```bash
WORLD_ID='创建世界后填入 encryptedWorldId'
WORLD_MODE=2  # 填入上述世界的创建模式：1 为 Adventure，2 为 Directing，3 为 Acting。
WORLD_MODEL=happyoyster-1.0-directing  # 根据创建请求调整，Acting 使用 happyoyster-1.0-acting。
TRAVEL_TICKET='获取 Travel ticket 后填入 ticket'
TRAVEL_ID='已有客户端侧 Travel 后填入 encryptedTravelId'
```

## 二、临时 API Key 测试

### 1. 签发临时 API Key

调用时机：App / Web 客户端需要调用 SDK 侧接口时。客户端完整进房同时需要 token 和 Travel ticket，两者不是二选一。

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

后续刷新 token 时，无需重新换取 Travel ticket。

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

调用时机：测试起点。建议服务端主链路使用 `async=true` 或省略 `async`。

接口：

```text
POST /server-api/worlds
```

Directing 示例：

```bash
WORLD_MODE=2
WORLD_MODEL=happyoyster-1.0-directing
curl -sS -X POST 'http://127.0.0.1:3000/server-api/worlds' \
  -H 'Content-Type: application/json' \
  -d '{
    "mode": 2,
    "async": true,
    "prompt": "一座漂浮在云端的古城",
    "resolution": "720p",
    "layout": "Stable",
    "narrative": "Dramatic"
  }'
```

将创建响应中的 `encryptedWorldId` 保存为 `WORLD_ID`。后续请求保持 `WORLD_MODE`、`WORLD_MODEL` 与该世界一致。Adventure 1.5 使用 `X-Happy-Oyster-Model: happyoyster-1.5-adventure`，世界和体验列表也可用查询参数 `model`。均省略时 `mode=1` 默认选择 1.0。

Adventure 1.5 first_frame 示例：

`https://cdn.example.com/*.jpg` 是占位资源地址，直接复制会请求失败；联调时请替换为真实、可公网访问且图片格式正确的素材 URL。

```bash
WORLD_MODE=1
WORLD_MODEL=happyoyster-1.5-adventure
curl -sS -X POST 'http://127.0.0.1:3000/server-api/worlds' \
  -H "X-Happy-Oyster-Mode: $WORLD_MODE" \
  -H "X-Happy-Oyster-Model: $WORLD_MODEL" \
  -H 'Content-Type: application/json' \
  -d '{
    "mode": 1,
    "model": "happyoyster-1.5-adventure",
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

Adventure 1.5 first_frame base64 示例：

```bash
IMAGE_BASE64="$(base64 -i your-image.png | tr -d '\n')"
WORLD_MODE=1
WORLD_MODEL=happyoyster-1.5-adventure
curl -sS -X POST 'http://127.0.0.1:3000/server-api/worlds' \
  -H "X-Happy-Oyster-Mode: $WORLD_MODE" \
  -H "X-Happy-Oyster-Model: $WORLD_MODEL" \
  -H 'Content-Type: application/json' \
  -d "{
    \"mode\": 1,
    \"model\": \"$WORLD_MODEL\",
    \"async\": true,
    \"prompt\": \"雨夜霓虹街道\",
    \"perspective\": \"first_person\",
    \"uploadMode\": \"first_frame\",
    \"firstFrameImage\": {
      \"base64\": \"$IMAGE_BASE64\"
    }
  }"
```

Acting first_frame 示例（默认竖屏）：

`https://cdn.example.com/portrait.jpg` 是占位地址，联调时请替换为可访问的竖屏图片 URL。

```bash
WORLD_MODE=3
WORLD_MODEL=happyoyster-1.0-acting
curl -sS -X POST 'http://127.0.0.1:3000/server-api/worlds' \
  -H 'Content-Type: application/json' \
  -d '{
    "mode": 3,
    "async": true,
    "prompt": "牡蛎向导欢迎来访者",
    "uploadMode": "first_frame",
    "aspectRatio": "9:16",
    "firstFrameImage": {"url": "https://cdn.example.com/portrait.jpg"}
  }'
```

主要入参：

- 创建时填写 `mode`（`1=adventure`、`2=directing`、`3=acting`），已提供模式头或显式指定 Adventure 1.5 时可省略。
- 核对 `output.data.model` 与所选模型一致。省略 1.5 请求体的 `model` 但保留模型头时仍应绑定 1.5。对照组只传 `mode=1`，移除模型头和请求体 `model`、`resolution`，应选择 1.0。未知模型、跨模式或请求头与请求体冲突均应在本地返回 `PARAM_INVALID`。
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
- `output.data.model` 应与本次显式选择或服务端默认值一致，保存它以核对后续世界查询。

下一步：用 `WORLD_ID` 轮询构建状态。

### 3. 轮询构建状态

调用时机：创建世界后循环调用，直到 `status` 为 `ready` 或 `failed`。

接口：

```text
GET /server-api/worlds/build-status
```

示例：

```bash
curl -sS "http://127.0.0.1:3000/server-api/worlds/build-status?encryptedWorldId=$WORLD_ID" \
  -H "X-Happy-Oyster-Model: $WORLD_MODEL" \
  -H "X-Happy-Oyster-Mode: $WORLD_MODE"
```

入参 Query：

- `encryptedWorldId`：必填，创建世界返回的加密世界 ID。

成功后重点看：

- `output.data.status`：`generating` / `ready` / `failed`。
- `output.data.name`：仅 `ready` 后通常有值。
- `output.data.mode`：仅 `ready` 后通常有值。
- `output.data.model` 在构建中、完成或失败时均应与受理创建时的模型一致。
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
  -H "X-Happy-Oyster-Model: $WORLD_MODEL" \
  -H "X-Happy-Oyster-Mode: $WORLD_MODE"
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
- `output.data.model` 应与创建记录一致。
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
curl -sS -X POST 'http://127.0.0.1:3000/server-api/travel-credential' \
  -H "X-Happy-Oyster-Model: $WORLD_MODEL" \
  -H "X-Happy-Oyster-Mode: $WORLD_MODE" \
  -H 'Content-Type: application/json' \
  -d "{\"encryptedWorldId\":\"$WORLD_ID\"}"
```

入参 Body：

- `encryptedWorldId`：必填。

成功后重点看：

- `output.data.ticket`：保存为 `TRAVEL_TICKET`，与 token 一并交给 App / Web 客户端。
- `output.data.expiresIn`：1800 秒（30 分钟）；ticket 只能消费一次。
- `output.data.encryptedWorldId` 应与取票时的 `WORLD_ID` 一致。

使用临时 Key、`TRAVEL_TICKET` 和 `happyoyster-1.5-adventure` 初始化客户端并进房，核对 `version="wanderV3"`。以下用例需账号已开通 1.5。每次成功进房后先结束体验，再取新票测试下一组。仅刷新临时 Key 无需换票。另用 1.0 世界核对 60、90、120 秒档位。

| 测试 | 预期结果 |
| --- | --- |
| 创建时省略 `resolution` 或传 `720p`，进房不传分辨率 | `output.data.resolution` 分别为 `480p`、`720p`。本局 `output.data.model` 与绑定模型一致；`width`、`height` 有实际值时核对像素，未知时允许为空 |
| 省略 `maxExperienceTimeSec`，或分别传整数 `60`、`125`、`600` | 返回的 `output.data.maxExperienceTimeSec` 分别为 `60`、`60`、`125`、`600` |
| 传字符串 `"125"` 或小数 `60.5`；再测整数 `59`、`601` | 类型错误为 `400003`，越界为 `400004`。越界请求未占用票，可用同一张票改传 `125` 验证成功入场。 |
| 尝试不支持的 `1080p`，或使用已有异常数据的世界 | 创建时非法分辨率返回 `400000`；进房时产物与绑定模型不兼容返回 `409001`，世界存储档位无效返回 `409002`。改用其他模型需新建世界再取票 |
| 在同一局内排队、处理或冷却期间重复提交相同文本，第二次增加首尾空白 | 重复请求仍可返回 `accepted=true`，`userInstructions[]` 只保留原记录。核对指令状态，`UNKNOWN` 时继续查询 |
| 文本处理器不可用，或入队失败的测试环境 | 分别读到 `output.code=500002` 或 `500003`，提交没有成功受理 |

入场、文本提交和查询均为客户端接口，详见[客户端 OpenAPI 文档](./openapi-client-api.md)。

分别用 1.0 和 1.5 路由查询对方版本的测试世界和体验。跨版本查世界应返回 `403001`，查体验应返回 `404000`。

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
  -H 'X-Happy-Oyster-Mode: 2' \
  -H 'Content-Type: application/json' \
  -d @scriptlist-update.json
```

`scriptList.acts` 必须恰好 45 条，并按数组顺序包含从 1 到 45 的每个连续 turn。补测 44/46 条、重复或乱序 turn、空 content、单条/合计超长以及非法 `cameraType` / `shotSize` / `cut`，均断言 `400000`。上游只消费 acts，`subjects` 与 `synopsis` 等 world 级字段会沿用创建世界时的数据；ScriptList 调 `instruct` 仍断言 `403006 INSTRUCT_NOT_ALLOWED`。

### 6. 查询世界列表

调用时机：验证当前主 API Key 下的世界记录，或按状态 / 模式过滤。

接口：

```text
GET /server-api/worlds
```

示例：

```bash
curl -sS -i "http://127.0.0.1:3000/server-api/worlds?page=1&pageSize=20&mode=$WORLD_MODE&model=$WORLD_MODEL" \
  -H "X-Happy-Oyster-Model: $WORLD_MODEL"
curl -sS "http://127.0.0.1:3000/server-api/worlds?page=1&pageSize=20&status=ready&mode=$WORLD_MODE" \
  -H "X-Happy-Oyster-Model: $WORLD_MODEL"
```

入参 Query：

- `page`：可选，默认 `1`。
- `pageSize`：可选，默认 `20`，最大 `100`。
- `status`：可选，`ready` / `failed` / `generating`。
- `mode`：用于选择 App；未传 `X-Happy-Oyster-Mode` 时必填。`1=adventure`，`2=directing`，`3=acting`。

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
- 分别查询 1.0、1.5 世界列表，核对分页及每条 `items[].model`。列表只应包含所选版本的世界。
- 分别查询世界和体验列表，校验 `model` 与模型头相同、只传查询参数、两者冲突、重复传入不同模型四种情况，保持模式不变。后两种应在本地返回 `PARAM_INVALID`。用 `curl -i` 查看响应头，1.5 代理响应（含创建与换票）须回显 `X-Happy-Oyster-Model: happyoyster-1.5-adventure`，1.0 和本地校验失败时应无此头。
- `perspective`
- `creationModel`
- `uploadMode`
- `createdAt`

### 7. 查询 Travel 列表

调用时机：已有客户端侧 Travel 后，服务端侧查看 Travel 记录。

接口：

```text
GET /server-api/travels
```

示例：

```bash
curl -sS -i "http://127.0.0.1:3000/server-api/travels?page=1&pageSize=20&model=$WORLD_MODEL" \
  -H "X-Happy-Oyster-Model: $WORLD_MODEL" \
  -H "X-Happy-Oyster-Mode: $WORLD_MODE"
curl -sS "http://127.0.0.1:3000/server-api/travels?page=1&pageSize=20&encryptedWorldId=$WORLD_ID" \
  -H "X-Happy-Oyster-Model: $WORLD_MODEL" \
  -H "X-Happy-Oyster-Mode: $WORLD_MODE"
```

入参 Query：

- `page`：可选。
- `pageSize`：可选。
- `status`：可选，例如 `running` / `completed` / `failed`。
- `encryptedWorldId`：可选，用于查某个世界下的 Travel。

成功后重点看：

- `output.data.items[]`
- `output.data.pagination`

`items[]` 主要字段：

- `encryptedTravelId`：保存为 `TRAVEL_ID`，用于查产物。
- `status`
- `mode`
- `encryptedWorldId`
- `durationSec`
- `createdAt`
- `endedAt`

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
  -H "X-Happy-Oyster-Model: $WORLD_MODEL" \
  -H "X-Happy-Oyster-Mode: $WORLD_MODE"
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
  -H "X-Happy-Oyster-Mode: $WORLD_MODE" \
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
- 顶层字符串 `code`：按代理或网关层错误处理，不要当业务 `output.code`。
