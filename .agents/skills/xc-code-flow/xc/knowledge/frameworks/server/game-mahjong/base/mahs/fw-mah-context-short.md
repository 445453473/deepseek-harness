<!--
@xc.asset id: fw-mah-context-short
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: context short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

﻿# Context 协议出口（短卡片）

写/改 `*context.h/.cpp` 时强制。
总则：①先复用父类发包能力 → ②差异 override → ③新建系列才写 common 实装（`fw-mah-inherit-priority-short`）。

1. **职责**：协议出口（组包 + 发送 + 重连补场景），**不是**牌墙/座位/骰子缓存容器。
2. 继承 `BaseContext` / `CommonGameContext`；`#include` 对应 `*_protocol.pb.h`。
3. 提供类型安全 `GetSvrData` / `GetSvrCfg`（或系列宏）。
4. 须有（按设计列出）：`SendSceneOnRelink*`、`SendXxx` / `FillMsgXxx`。
5. Step 只调 `GetContext()->SendXxx()`；Context 内才触达发送路径。
6. 签名不够时只看本卡 + `.bp.md` 摘录 + `fw-mah-api-signatures-short`；禁止通读他系列 Context 全文交差。

### 7. Context 发包增量规范（选型原则，非点名清单）

延续 `fw-mah-inherit-priority-short`：①复用父类 → ②仅差异 override → ③父类无出口才新建。

| 原则 | 含义 |
| --- | --- |
| **统一出口优先** | 父类已有能表达该消息形态的发送入口时，清单标①、调用侧直接用；不要仅为业务语义再包一层同构 `Send*` |
| **空转发不算②** | 函数体只调父类同名实现、无组包/过滤/广播策略差异 → **不是**有效 override；应标①或不列入增量 |
| **参数化优于拆方法** | 同一消息骨架仅靠枚举/字段区分事件时，扩展枚举与参数，而不是为每个事件各开一个 Context API |
| **状态先落 Data** | 权限裁剪、按座限制、结算明细等：Step/裁决写 `ServerData`（或领域结构体），再调发送入口；差异在数据，不在「把 proto 片段当入参传来传去」 |
| **Fill 读 Data，Send 宜瘦** | `FillMsg*` 从 `GetSvrData()`（及必要标量）组包；`Send*` 优先只带业务标量（如结算 kind），内部 `Fill` 后发送。**禁止**以 proto 嵌套 message / `Repeated*` 作 Step↔Context 入参，避免逻辑层到处 `#include *.pb.h` |
| **财神 / MsgJoker 时序** | ①先写齐 **BaseData** 财神源（`SetOpen` / `SetJokers`[/`SetJokersEx`]）→ ②`GetContext()->SendJoker()`（父类读 Open/Jokers）→ ③需要时再中态袋。系列展示标量**仅当**父类不够才增补（`fw-mah-data-config-short` §2.0）。**禁止**未写 Jokers/Open 就 SendJoker；禁止平行标量当 SendJoker 唯一数据源 |
| **虚桥不得空体交差** | common 层 `virtual Send*`（结算/扩展出口）若存在，**要么**本层可编译实装 Fill+Send，**要么**纯虚/`=0` 逼玩法 override；禁止 `(void)kind;` / **仅 LOGD** /「实装见 xxx」空体当完成（**G8** 视 LOG-only 为空体） |
| **协议出口落点跟 proto 层（强制 · 全量）** | **凡**系列/玩法增量 `message Msg*`（Config/State/Settle/Relink/…），**在哪层 proto 定义，默认 `Send*`/`FillMsg*`/`SendSceneOnRelink*` 就在哪层 Context 实装**：① `common_game/protocol/*.proto` → `CommonGameContext` **默认** Fill+Send（`virtual`）；玩法层**不得**当该 message 的**唯一**实装，common **不得** LOG 虚桥交差。② **允许**特殊玩法在 `GameContext` **② override** 同名虚方法改组包/发送（可先调基类再改 delta；空转发仍不算②）。③ 仅 `*_server/protocol/*.proto` → `GameContext` 实装；common 声明宜 `=0`。④ `lml_protocol` 框架袋仍①复用 `BaseContext`。闸门：**G3** `G3_PROTO_OUTLET_LAYER` / `G3_PROTO_OUTLET_NOT_VIRTUAL` |
| **RelinkJoker ≠ 削薄交差** | `SendSceneOnRelinkJoker` 若存在：须与其它 Relink 同级可验收（嵌 `MsgJoker` 的完整场景，或明确委托已含 `MsgJoker` 的 Action Relink）；**禁止**「只 SetOpen+SendJoker+SendPlayerScore」却让 Action/SubHu Relink 袋缺 `MsgJoker` |

**结算扩展主袋（`MsgSettle*`，同上总则）推荐形状**：

- 承包关系、附加分项、得失分等先以 **C++ 结构体**（对齐框架 `WinLostItem` 一类）落入 Data；
- 出口形如 `SendSettleEx(settle_kind)`：内部 `GetSvrData()` → `FillMsgSettleEx` → 广播；
- proto 类型只出现在 **拥有该 message 的那一层** Context；Result/Algorithm **不**拼 proto 嵌套向量传入；
- **禁止**用「组包依赖玩法 ServerData」把**系列**袋实装硬拽到 `*_server`——系列字段放 `CommonGameServerData`，与系列 proto 同层。
- 系列袋默认出口在 common；玩法仅在有真实组包/发送差异时 override，**禁止**把「默认实装」挪到 `*_server` 再让 common 空虚桥。

**②/③ 的正当条件（原则）**：组包字段或发送策略确有玩法差异；或父类确无对应消息出口（系列/玩法增量袋）。

**反例（禁止，出现则整文件 rewrite）**：

- 仅 `SetWall/GetWall/GetDicePoints/GetDealerSeat/ResetContext` 等 getter/setter
- 注释写「仅运行时上下文容器 / 牌墙引用、座位轮次、骰子缓存 / 不含状态机判定」
- 无 `*_protocol.pb.h`、无 Send/Fill/Relink
- 把「空转发父类」写成②；或把「统一入口可覆盖的事件」拆成一堆同构新建 `Send*`
- `Send*` 入参为 proto 嵌套类型向量（逻辑层被迫引用 pb；与「状态先落 Data + Fill」相悖）
- 定财神不写 BaseData Jokers/Open 就 `SendJoker`；或 Relink 有财神却不嵌 `MsgJoker`（中态标量不能代替）
- common 对**本层已有**系列 `Msg*` 的 `Send*` 空体 / LOG 虚桥交差
- 系列 proto 的 `Msg*`（Config/State/Settle/Relink/…）却只在 `GameContext` Fill+Send（common 无默认实装）
- 玩法独有 proto 的 `Msg*` 却在 `CommonGameContext` 组包发送
- 玩法要 override 系列出口，但 common 声明非 `virtual`/`=0`（多态接不住）


**写码纪律**：

- `must_read` **不得**包含待改的非标 `may_edit` 旧文件；以本卡 + acceptance + `.bp.md` 为准整文件重写。
- `mode=implement` 若磁盘已是缓存袋 → export 会 **强制 rewrite**；仍打补丁 → G3_CONTEXT 闸门失败。
- 即便旧 `design_server` 写成缓存容器，也按本卡纠偏，禁止照抄旧注释。
