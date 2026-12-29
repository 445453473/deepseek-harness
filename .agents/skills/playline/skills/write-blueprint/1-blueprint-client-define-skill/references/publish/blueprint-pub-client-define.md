<!--
@xc.asset id: blueprint-pub-client-define
@layer: tpl
@stage: dd
@profile: game-mahjong
@purpose: blueprint-pub-client-define
@consumers: blueprint-skill, blueprint-client-define-skill
-->

# {PlayKey}GameDefine.ts 定义（`M-client-define`）

> 客户端 L1 模块详设：为 land-source 提供 `{PlayKey}GameDefine.ts` 写入依据。
> 状态、事件、番型、方位的名称和值以 `contract/hld_define.md` §2–§5 为唯一来源；「其它定义」里的枚举符号和数值也抄，与 `SettleItem.type` 对齐。不抄头文件，不抄结构体。本表只做客户端落地映射。
> `GameID` / `ResBundle` / `PlayKey` 只取 run/change.yaml，不从概要 define 抄客户端类名或文件名。
> `hld_flow.md`、`hld_fan.md`、`hld_config.md`、`hld_proto.md` 只核对，不另定名称和值。标准 25 状态取框架基线，不从 define 补全。
> 落点：`run/{module}/blueprint/client/M-client-define.md`
> 真实落点：`assets/{ResBundle}/script/config/{PlayKey}GameDefine.ts`
> {ResBundle} = game_info.client_res_id（客户端 bundle 号，不是服务端 game_id）。


## 1. 玩法常量

| ID | 项 | 值 | 来源 |
| --- | --- | --- | --- |
| `D-GameID` | `GameID` | （数字） | `run/change.yaml` `game_info` / `project_info` |
| `D-ResBundle` | `ResBundle` | （字符串，取 `game_info.client_res_id`） | `fw-config-define.md` §1 |
| `D-PlayKey` | `PlayKey` | 只认 `play_key` 原值 | `run/change.yaml` `game_info` / `project_info` |

## 2. 游戏状态枚举 `{PlayKey}MahGameState`

> 标准 25 项见 `fw-config-define.md` §3 与基线源码，本表照框架值列出。扩展状态只抄 `hld_define.md` §2，值与 `hld_flow.md` 流程宏定义核对，禁止改已冻结值。define 未列出的扩展状态不补。

| ID | 枚举值 | 数值 | 映射 | 说明 |
| --- | --- | --- | --- | --- |
| `D-{枚举值}` | `NONE` | 1 | 框架标准 | — |
| `D-{枚举值}` | `START` | 2 | 框架标准 | — |

overlay 业务表：`| ID | 枚举值 | 数值 | 映射 | {baseline_label} | {game_label} | 说明 |`

**扩展项**（若有）：

| ID | 枚举值 | 数值 | 含义 | 插入位置 |
| --- | --- | --- | --- | --- |
| `D-{枚举值}` | `{枚举值}` | {数值} | {含义} | `{插入位置}` |

## 3. 番型映射 `HuFanId2String`

> 格式：`{ [fanId: number]: string }`。名称、fanId、枚举、倍率只抄 `hld_define.md` §4；`hld_fan.md` 只核对。

| ID | fanId | 番型名称 | 说明 |
| --- | --- | --- | --- |
| `D-FAN-{id}` | {fanId} | {番型名称} | {来源/倍数} |

overlay 业务表：`| ID | fanId | 番型名称 | {baseline_label} | {game_label} | 说明 |`

## 4. 事件枚举 `{PlayKey}GameEvent`

> 事件名、值、触发时机只抄 `hld_define.md` §3。① 框架事件已在 `BaseMahGameEvent` 中定义，禁止重复。消息承载在 protocol 步骤写入，本表不绑消息。

| ID | 枚举成员 | 值 | 触发时机 | 来源 |
| --- | --- | --- | --- | --- |
| `D-EVT-{成员}` | `{PlayKey}{语义}` | `"{PlayKey}{语义}"` | {触发时机} | `hld_define §3` |

overlay 业务表：`| ID | 枚举成员 | 值 | 触发时机 | {baseline_label} | {game_label} | 来源 |`

## 5. 方位映射

> 只按 `hld_define.md` §5 落表。该节为「本玩法无」时只留复用行。有数据行时不写复用行，逐行抄映射名、服务端符号和规则。

本玩法无时：

| ID | 映射名 | 策略 | 说明 | 来源 |
| --- | --- | --- | --- | --- |
| `D-SEAT-MAP` | `SC_PLAYER_LOCAL_SEAT_MAP3` | ①复用 | 框架 2/3/4 人方位 | `hld_define §5` |

有映射时：

| ID | 映射名 | 策略 | 说明 | 来源 |
| --- | --- | --- | --- | --- |
| `D-SEAT-{映射名}` | `{映射名}` | `复用` / `新增` / `调整` | `{规则}` | `hld_define §5` |

## 6. 其它枚举

> 按 `hld_define.md`「其它定义」里每一张有数据的枚举表各写一小节。只抄符号和数值。符号为「无」或该表写「本玩法无」的不抄。不抄头文件，不抄结构体。`LiuShuiType` 的键必须和 `SettleItem.type` 一致，显示文案用名称列。

### {类别}

| ID | 符号 | 数值 | 名称 | 来源 |
| --- | --- | --- | --- | --- |
| `D-{类别}-{符号}` | `{符号}` | {数值} | {名称} | `hld_define 其它定义` |

## 7. 落点符号写法（强制）

`{PlayKey}GameDefine.ts` 是文件落点，**不是类名**。下游 stage 链路、change set、land-source action plan 的 `类/方法` 一律使用真实导出符号：

| 设计项 | 正确写法 | 错误写法 |
| --- | --- | --- |
| 事件枚举成员 | `{PlayKey}GameEvent.{成员}` | `{PlayKey}GameDefine.{PlayKey}GameEvent`、只写 `{成员}` |
| 状态枚举成员 | `{PlayKey}MahGameState.{成员}` | `{PlayKey}GameDefine.{PlayKey}MahGameState` |
| 番型映射项 | `HuFanId2String.{fanId}` | `{PlayKey}GameDefine.HuFanId2String` |
| 玩法常量 | `GameID` / `ResBundle` / `PlayKey` | `{PlayKey}GameDefine.GameID` |
| 方位映射 | `SC_PLAYER_LOCAL_SEAT_MAP3` 或 define §5 的映射名 | `{PlayKey}GameDefine.SC_PLAYER_LOCAL_SEAT_MAP3` |

- 禁止用文件 stem（如 `{PlayKey}GameDefine`）冒充类名；该文件里没有同名类/枚举/常量。
- stage 产物由 `tool-client-stage.py check --strict` 的 `stage_program_file_stem_as_class` 拦截；define 文档自身也必须按上表写目标符号。

## 8. 禁令与闸门锚点

- 禁占位符残留：`GameID`/`ResBundle` 必须真实值，禁假 ID。
- 禁业务枚举进 `.proto`（proto 字段用 `int32`）。
- 禁把协议枚举写入本节——协议枚举归 protobuf 生成。
- 事件枚举成员名以 `{PlayKey}` 为前缀，禁私造命名。
- 无 TBD / ?? / 待确认。
