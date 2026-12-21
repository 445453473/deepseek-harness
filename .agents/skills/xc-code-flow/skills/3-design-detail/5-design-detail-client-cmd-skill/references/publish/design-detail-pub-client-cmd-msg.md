<!--
@xc.asset id: design-detail-pub-client-cmd-msg
@layer: tpl
@stage: dd
@profile: game-mahjong
@purpose: 单条 S→C 消息 5 步全链路映射
@consumers: design-detail-skill, design-detail-client-cmd-skill
@note: 每个 S→C 消息一个文件，落点 design/client/cmd/{MsgName}.md
-->

# {MsgName} 5 步全链路

## 0. 归属

| 项 | 值 |
| --- | --- |
| 模块行 ID | `C-{MsgName}` |
| 关联原子 | `{atom_ids}` |
| 归属键 | `基座(<play_key>/<client_res_id>)` / `新玩法(<game_key>/<game_id>)` / `基座+新玩法` |
| 基座落点 | `assets/<client_res_id>#文件#符号#方法` |
| 新玩法落点 | 新 Cmd/字段/方法 |
| 守卫 | `基座+新玩法` 必填 `GameID === <game_id>` |
| 代码动作 | `no-change` / `edit` / `create` |
| 当前状态 | `absent` / `baseline` / `extension` / `conflict` |
| 变更类型 | `add` / `modify` / `delete` / `no-change-baseline` / `no-change-extension` / `override-baseline` |
| 目标代码 | `assets/<client_res_id>#文件#符号` |
| 证据 | `CAP-*` / 原卡 ID / `file:line` |

> 消息名：`{MsgName}`（S→C）
> 来源：`M-client-protocol.md` §4 gameCmd 清单（Cmd 类名 + 文件名，不新建）
> 落点：`xtemp/<module>/3-design/client/cmd/{MsgName}.md`

### 写数据字段（强制）

- `dealData 写数据` 的每个 `data.x` 必须逐字出现在本消息的 `proto_parse_result.json` `fields[]` 中。
- `fields[]` 为空时写 `无`，禁止从其他消息借字段。
- 基线配置字段若由其他消息下发，不得写进本 Cmd。
- 写数据前必须读 `script/data/<PlayKey>GameData.ts`：目标字段声明为 `| null`，或在 `init()` / `_new*()` 中被整体置 null/重建时，**必须整对象赋值**（`gameData.x = { ... }`）；禁止逐字段写（`gameData.x.y = ...`），否则局中首条消息到达时必然 null 崩溃。

## 1. 协议号 + 结构体

| 项 | 值 |
| --- | --- |
| XYID | `{SERIES}_XYID.{XYIDName}` ({XYIDNum}) |
| 消息体 | `{series}_protocol.{MsgType}` |
| 解码 | `{series}_protocol.{MsgType}.decode(data)` |

## 2. 事件常量

> 事件名取 `M-client-define.md` §4。本消息对应的事件取 `M-client-protocol.md` §3.1 中消息列等于本消息的行。对不上记缺口，不按名称猜。

| 项 | 值 |
| --- | --- |
| 事件名 | `{EventName}` |
| 定义文件 | `config/{PlayKey}GameDefine.ts` |
| dispatch | `this.dispatch({EventName}, msg)` |

## 3. Cmd 类

| 类名 | 文件 | 父类 |
| --- | --- | --- |
| `{CmdClassName}` | `gameCmd/{CmdFileName}.ts` | `BaseCmd` |

| Cmd 方法 | dealData 写数据 | Controller 动作 |
| --- | --- | --- |
| `dealXY(playData)` | `{DealDataWrites}`（**可空容器必须整对象赋值**：字段声明 `| null` 或被 `init()`/`_new*()` 整体置空时写 `gameData.<字段> = { ... }`；非空容器才逐字段 snake_case → camelCase 映射，嵌套 `.map()`） | `{DealDataDispatch}` |

## 4. Controller 注册

| 项 | 值 |
| --- | --- |
| 注册方式 | `this.addXYCmd(new {CmdClassName}(this))` |
| 注册位置 | `{PlayKey}Controller.initOtherXYListen()` |

## 5. View 监听

| 项 | 值 |
| --- | --- |
| View 类 | `{ViewClass}` |
| 监听写法 | `@gf.listen({EventName})` |
| 处理方法 | `{ViewMethod}` |
| View 类策略 | `{ViewClassStrategy}` — ①复用 / ②扩展 / ③新建 |
| 职责描述 | `{ViewDutyDesc}` |
| 实现方式 | `{ViewDutyImpl}`（逐条步骤，带方法名/组件 ID/数据来源） |
| FGUI 组件引用 | `{FGUI_Components}`（每行一个组件名 + 用途） |

## 禁令

- 禁在 View 里直写 GameData。
- 禁在 View 里直调 `send()`。
- 禁绕过 `addXYCmd` 私注册。
- 禁对 `GameData` 中可空容器（`| null` / `init()` 置 null）逐字段写（`gameData.<字段>.<子字段> = ...`）；此类字段必须整对象重建，避免 null 解引用。
- 非空容器禁止整对象覆盖导致丢字段，须按字段映射并保留未下发字段。
- overlay 时先对照基线 Cmd/View；不新开 Cmd、不新建 View；相同写「沿用基座」。
