<!--
@xc.asset id: design-detail-pub-client-protocol
@layer: tpl
@stage: dd
@profile: game-mahjong
@purpose: 客户端协议号注册 + gameCmd 目录定义发布模板（数据驱动，不含游戏专属硬编码）
@consumers: design-detail-skill, design-detail-client-protocol-skill
-->
> §4.1/§4.2 的文件名、类名、消息名必须用反引号包裹，如 `` `{PlayKey}GameConfigCmd.ts` `` / `` `{PlayKey}GameConfigCmd` `` / `` `MsgGameConfig` ``；7-check 按此解析 Cmd 清单。

# 协议号注册 + gameCmd 目录定义（`M-client-protocol`）

> 客户端 L1 模块详设：为 4-code 提供协议号注册、消息映射、Cmd 文件清单。
> 落点：`xtemp/{gameId}/3-design/client/M-client-protocol.md`
> 数据来源：`proto_parse_result.json`（脚本只解析 `hld_proto.md`「协议冻结」「事件与消息」「客户端消费」）；proto 文件只作为脚本输入，不注入 Agent
> 规范来源：`fw-step-protocol.md`、`fw-rules-new-struct.md`、`fw-step-class-map.md`


## 1. 协议三层架构

| 层 | 文件 | 枚举 | 段 | 说明 |
| --- | --- | --- | --- | --- |
| ① lml 框架 | `base_mahjong/protocol/lml_protocol.ts` | `LML_XYID` | 768–901 | protobuf 生成，所有玩法共用，**不改** |
| ② {series} 系列 | `script/protocol/{series}_protocol.ts` | `{SERIES}_XYID` | 1280–1536 | 系列层业务消息；重连认枚举名、消息名或冻结表角色，不按固定号段 |
| ③ {game} 玩法（条件层） | `script/protocol/{game}_protocol.ts` | `{GAME}_XYID` | 1936–2136 | 仅当基线已有 game 层时使用；基线无 game 层时复用 series 层，禁止新建空壳 |

> ③ 层不是必建：以 `proto_parse_result.json` 的 `game` / `game_enum` 为准；无 game 层时删除 ③ 行及对应枚举。

## 2. `{SERIES}_XYID / {GAME}_XYID` 游戏消息枚举

| ID | 枚举值 | 数值 | 消息 | 方向 | 说明 |
| --- | --- | --- | --- | --- | --- |
| `P-XY-{枚举}` | `{SERIES}_{枚举}` | {数值} | `Msg{消息名}` | S→C / C→S | {说明} |

## 3. proto 文件 import 链

```text
base_mahjong/protocol/lml_protocol.ts    ← ① 框架（不改）
script/protocol/{series}_protocol.ts       ← ② 系列
script/protocol/{game}_protocol.ts         ← ③ 玩法
```

### 3.1 事件与消息

> 行与 `proto_parse_result.json` 的 `event_messages` 一一对应。本地触发（消息为 `—` 或空）不生成 Cmd。

| ID | 原卡 ID | 触发阶段/条件 | 事件 | 消息 | 字段 | 本地触发依据 | 来源依据 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `P-EVT-{事件}` | {原卡 ID} | {触发阶段/条件} | {事件} | {消息或 —} | {字段或 —} | {本地依据或 —} | {来源依据} |

无行时写：`> 本玩法无`

### 3.2 客户端消费

> 行与 `proto_parse_result.json` 的 `client_consumption` 一一对应。

| ID | 阶段 | 客户端状态 | 需要的数据 | 承载消息 / 字段 |
| --- | --- | --- | --- | --- |
| `P-USE-{阶段}` | {阶段} | {展示 / 操作 / 重连} | {数据} | {消息 / 字段} |

无行时写：`> 本玩法无`

## 4. gameCmd 目录

> 局内 Cmd → `assets/{ResBundle}/script/protocol/gameCmd/`；重连 Cmd → `assets/{ResBundle}/script/protocol/recoverCmd/`。

### 4.1 局内 Cmd 清单（S→C）

| ID | 文件 | 类名 | xyid | 消息 | 职责 | 来源 |
| --- | --- | --- | --- | --- | --- | --- |
| `P-CMD-{消息名}` | `{PlayKey}{语义}Cmd.ts` | `{PlayKey}{语义}Cmd` | `{SERIES}_{枚举}` | `Msg{消息名}` | {职责} | `hld_proto XYID={数值}` |

### 4.2 重连 Cmd 清单

| ID | 文件 | 类名 | xyid | states（映射 `{PlayKey}MahGameState`） | 字段来源 | 来源 |
| --- | --- | --- | --- | --- | --- | --- |
| `P-RELINK-ALL` | `{PlayKey}{消息名}Cmd.ts` | `{PlayKey}{消息名}Cmd` | `{SERIES}_{枚举}` | 全部阶段（按 payload `state` 恢复） | `§7 字段字典` | `协议冻结 XYID={数值}` |

> 玩法层恰好一条 Relink，只生成 `P-RELINK-ALL`。`states` 按 payload `state` 恢复，阶段名对照 `hld_flow.md` 流程宏。禁止再按阶段拆 Cmd。

## 5. Controller 注册链

| ID | 注册方法 | Cmd 类 | 注册调用 | 说明 |
| --- | --- | --- | --- | --- |
| `P-REG-{Cmd}` | `initOtherXYListen` / `initRecoverListen` | `{PlayKey}{语义}Cmd` | `this.addXYCmd(new ...)` | {说明} |

## 6. 发包封装（C→S）

| ID | 方法 | 编码 | 说明 | 来源 |
| --- | --- | --- | --- | --- |
| `P-SEND-{方法}` | `send{语义}(参数)` | `Msg{消息名}.encode({字段})` | {说明} | `hld_proto XYID={数值}` |

## 7. 字段字典（全量消息逐字段）

| ID | 消息 | 方向 | 字段 | 类型 | 含义 |
| --- | --- | --- | --- | --- | --- |
| `P-FLD-{消息名}-{字段}` | `Msg{消息名}` | S→C / C→S | `{字段}` | `{类型}` | {含义 + 取值边界 + 何时有值} |

overlay 业务表：`| ID | 消息 | 方向 | 字段 | 类型 | 含义 | {baseline_label} | {game_label} |`

缺口：`{消息.字段；无则写「无」}`

## 8. 禁令与闸门锚点

- 禁把玩法协议号塞进 `LML_XYID`（框架文件）。
- 禁止客户端私造与 hld/proto 不一致的 Cmd 名或 xyid 枚举值。
- 禁止绕过 `BaseMahController.send()` 直调 `tableController.sendMsgToServer`。
- 每个 S→C 协议必须有一个对应 Cmd 文件；C→S 协议走 Controller `sendXxx` 封装。
- proto→TS 生成归 4-code，本阶段不生成 `*_protocol.ts` 真内容。
- 无 TBD / ?? / 待确认。
