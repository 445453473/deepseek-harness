# 服务边界登记（玄武活动域 go 服务）

> `3-design-arch` 生成 hld.md §3.1「跨服务调用时序图」的**泳道事实源**：从这里挑选本活动实际承载流量的服务作为泳道，并据此还原真实的「客户端 ↔ 服务」调用关系。
> 只定义泳道名 / 职责 / 调用关系；cmd 清单、proto 字段、错误码仍由 `proto-common.md` / `error-code.md` / `spec_*.md` 推导。

## 通用调用约定

- **协议**：HTTP `POST`，请求体 `{ protobuf_data, json_data? }`，响应体 `{ code, message, server_message, json_data, protobuf_data }`；业务 cmd 与字段编码在 `protobuf_data` 内。
- **客户端鉴权**：先到 AgLobbySvr 登录换取 JWT，之后每个业务请求带 HTTP 头 `X-Jwt-Token`（payload 含 areaId / numId / productId / channelId / expireAt）；**各业务服自行校验，不经网关集中转发**。
- **服务间（inner）鉴权**：走各服 `.../inner/...` 内网端口，用 `app_id + app_secret` 签名（GmSign）。
- **公共中间件**：`AskIdMiddleware`（请求 id）/ `AuthMiddleware`（JWT）/ `GmSignMiddleware`（inner 签名）/ `TraceMiddleware`（链路）。

## 服务清单

### §1 客户端（Client）

- **职责**：UI 触发与回显；编码 `protobuf_data` 发请求、解析回包渲染；激励视频 / 抖音支付等三方 SDK 在客户端本地调起。
- **调用关系**：① 登录 → AgLobbySvr；② 活动 cmd → **直连 AgActivitySvr**（带 `X-Jwt-Token`）。不直连 AgThirdSvr。

### §2 AgLobbySvr（大厅 / 网关服，public 8888 / inner 8887）

- **职责**：登录发 JWT、大厅通用能力（邮件 / 道具 / bizcfg / 对局记录），并作为**发奖与道具查询的统一出口**（对接 area 中台真正发奖）。
- **对外**：`POST lobby/api/auth/login`（换 JWT，返回 `X-Jwt-Token` + `expireAt`）等。
- **对内（inner 8887）**：`lobby/api/inner/award/send`（发奖，返回 `CurrencyChange`）、`prop/query`（查道具）等，供活动 / 三方服调用。
- **边界**：不承载活动业务逻辑；发奖最终由本服转 area 中台。

### §3 AgActivitySvr（活动业务服，public 8886 / inner 8885）

- **职责**：活动 cmd 业务处理（状态机 / 算分 / 结算 / 配置 / 埋点）。**直接面向客户端**，自校验 JWT。
- **对外**：`POST act/api/{活动}/{verb}`（如 `.../free-gold/query`、`.../daily-sign-in/draw`）；一个活动一个 group，route 用 kebab-case。
- **调用关系**：发奖 / 查道具 → **反向调 AgLobbySvr inner**（`award/send` / `prop/query`）；本服无外呼三方能力（`outiface` 为空）。
- **对内（inner 8885）**：`act/api/inner/cps/notify` 等，供 AgThirdSvr 回灌。

### §4 AgThirdSvr（三方接入服，public 8884 / inner 8883）

- **职责**：第三方接入与回调中转——CPS 广告墙、联运 H5 事件、抖音客服 IM 推送、ApiHub 网关。
- **对外回调入口**：`third/api/notify/update`（CPS）、`lyh5/notify`（H5）、`douyin/message/:productId`（抖音推送）、`kefu/reply/:productId`（客服回复）。
- **调用关系**：外呼三方（抖音开放平台 / ApiHub / 自有客服，`outiface`）；把三方事件**回灌 inner**——AgActivitySvr（`cps/notify`）/ AgLobbySvr。
- **边界**：异步旁路，不在客户端 cmd 主链路上；客户端不直连本服。

## 调用关系速查

| 发起方 | 接收方 | 场景 | 入口 |
| --- | --- | --- | --- |
| 客户端 | AgLobbySvr | 登录换 JWT | `POST lobby/api/auth/login` |
| 客户端 | AgActivitySvr | 活动 cmd（带 `X-Jwt-Token`） | `POST act/api/{活动}/{verb}` |
| AgActivitySvr | AgLobbySvr | 发奖 / 查道具（app 签名） | `POST lobby/api/inner/award/send` · `prop/query` |
| 三方平台 | AgThirdSvr | CPS / H5 / 抖音 / 客服 回调 | `POST third/api/...` |
| AgThirdSvr | AgActivitySvr · AgLobbySvr | 回灌事件（app 签名） | `POST .../inner/...` |
| AgThirdSvr | 外部三方 | 客服回复 / ApiHub | outiface |

## 维护说明

- 新增服务在末尾追加「§N 服务名」，至少含 职责 / 入口 / 调用关系 / 边界。
- 删除服务前确认无活动 hld.md §3.1 引用。
- 端口以各服 `etc/*-api.yaml` 为准；地址以 `etc/<env>/ifaces.yaml` 为准。
