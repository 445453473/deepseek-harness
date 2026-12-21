## 1. 先判断：枚举属于哪一层

| 类型 | 放哪 | 生成方式 |
|------|------|----------|
| 框架协议枚举 | `base_mahjong/protocol/lml_protocol.ts` | protobuf（`LML_XYID`） |
| 公共重连协议枚举 | `script/protocol/common_protocol.ts` | protobuf（`COMMON_XYID`） |
| **玩法私有协议枚举** | **`script/protocol/{PlayKey}_protocol.ts`** | protobuf（`SIMPLE_XYID`） |
| 业务枚举（框架通用） | `base_mahjong/config/BaseMahDefine.ts` | 手写（`TingType`/`EndType`） |
| **玩法业务枚举（状态机等）** | **`script/config/{PlayKey}GameDefine.ts`** | 手写（`{PlayKey}MahGameState`） |
| 番型/文案 ID→名称映射 | `script/config/{PlayKey}GameDefine.ts` | 手写（`HuFanId2String`） |
| 玩法业务事件 | `script/config/{PlayKey}GameDefine.ts` | 手写（`{PlayKey}GameEvent`） |
| 客户端内部交互/展示事件 | `script/config/{PlayKey}GameDefine.ts` | 手写（`{PlayKey}ViewEvent`） |

## 2. 步骤 + 硬约束

### Step 1 协议枚举 → `script/protocol/{PlayKey}_protocol.ts`
- 在 `SIMPLE_XYID` 段内（`SIMPLE_FIRST=1936`~`SIMPLE_LAST=2136`）新增协议号
- **硬约束**：协议号必须走 SIMPLE 段，禁止私造；`UNRECOGNIZED=-1` 保留
- 消息体配套 `{MsgXxx}_MSGID` 枚举在新增消息体时一并生成（见 `fw-rules-new-struct.md`）

### Step 2 业务枚举 → `script/config/{PlayKey}GameDefine.ts`
- 手写，`NONE=1` 起递增（对齐 `XxxMahGameState` 约定）
- **硬约束**：断线重连 `states` 数组用业务枚举成员（不是协议号）

### Step 3 数据常量映射 → `script/config/{PlayKey}GameDefine.ts`
- 番型/文案 ID→名称映射（`HuFanId2String`），结算展示用
- **硬约束**：`{ [id: number]: string }` 结构

### Step 4 玩法业务事件 → `script/config/{PlayKey}GameDefine.ts`
- 表达玩法数据或业务事实发生变化；Cmd 更新数据后派发，回放恢复同一业务事实时可复用
- 枚举名 `{PlayKey}GameEvent`，仅定义 **② 系列（玩法新增）S→C 消息**的事件
- ① 框架消息的事件（`MsgStartGame`/`MsgTake`/`MsgHuEx` 等）已在 `BaseMahGameEvent`（`BaseMahDefine.ts`）中定义，**禁止**在 `{PlayKey}GameEvent` 中重复定义
- 枚举名 `{PlayKey}GameEvent`，成员名 `{PlayKey}{语义}`（枚举名已含 `GameEvent`，成员名不再重复）
- 事件值 `"{PlayKey}{MsgNameWithoutMsg}"`
- **枚举值命名规则**：hld §4.1 协议消息名去掉 `Msg` 前缀，再加 `{PlayKey}` 前缀
  - 例：`MsgHuanZhangRecommend` → 值 `"XueZhanHuanZhangRecommend"`
  - 例：`MsgGameConfig` → 值 `"XueZhanGameConfig"`
- **硬约束**：仅 ② 系列 S→C 消息设事件，C→S 提交类消息不设；① 框架事件禁止重复定义

### Step 5 客户端内部事件 → `script/config/{PlayKey}GameDefine.ts`
- 枚举名 `{PlayKey}ViewEvent`，表达客户端交互、展示指令或展示过程完成
- 成员名与事件值均为 `{PlayKey}{语义}`，如 `{PlayKey}HuAniEnd`、`{PlayKey}ShowZhuangTips`
- 按客户端协作需要定义，不要求对应协议；View、Controller、动画回调均可派发
- 仅用于需要跨视图或跨控制器协作的事件，局部逻辑使用方法调用
- **硬约束**：按事件语义分类，不按派发位置分类；动画结束、弹层确认/取消、提示显隐等归入 `ViewEvent`

## 3. 禁止

- 禁止把玩法私有枚举塞进 `lml_protocol`/`common_protocol`（那是框架/公共文件）
- 禁止业务枚举进 `.proto`（proto 字段用 `int32`）
- 禁止手改 protobuf 生成文件的枚举值（`UNRECOGNIZED` 保留）
- 禁止在 `{PlayKey}_protocol.ts` 之外私造协议号（必须走 `SIMPLE_XYID` 段）
- 禁止把客户端交互、展示指令或动画完成事件放入 `GameEvent`；同一事件禁止在 `GameEvent` 与 `ViewEvent` 中重复定义
