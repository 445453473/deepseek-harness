# 场景旁路怎么写

见对照。

## 1. 对照

- 对照：`ScenarioLogic` / `CommonGameScenarioLogic` / `GameScenarioLogic`；`ApplyInitialData` 只校验；`GetDeclarationAnswers`；`AdjustPlayFlag`；`RecordHuSettlement`；场景日志；`kActExit` 快速结束；操作轨迹。
- 不对照：回放 `ServerMsgCategory`；对局焊环；具体玩法番种公式；日志系统怎么配。

## 2. 做法

### 分层入口

1. **硬卡**：**禁止**改 `ai_model/scenario/interface/` 与 `ai_model/interface/external_interface.h`。**禁止**和回放互相 include。`InitBase` 里给 `GetScenarioLogic()` 做 `SetGameInterface`，**禁止**在 Step 里焊。
   **分层**：骨架 `ScenarioLogic` + `ScenarioData` 为 ①。系列 `CommonGameScenarioLogic` 写系列增量；玩法存在差异时按需求扩展 `GameScenarioLogic`。
2. 外部入口：`IExternalInterface::GetScenarioInterface()`（默认 `nullptr`；`CommonGameLogic` 转 `GetScenarioLogic()`）。
3. **节奏**：`SetScenarioOutInterface` → `SetInitialData`（`InitialData` 字节）→ `IsEnabled`。`OnGameStart` 把场景或回放启用写入 `BaseData::SetIsAIModel`。`DM_FORCE_DISABLE_SPECF` 存在时 `BaseData::GetIsAIModel` 固定返回 `false`；该读写口在 `mah_frame`，非虚函数，系列和玩法不得再声明。`SendMessage` 在 `GetIsAIModel` 时先走场景、再走回放，命中即返回，都不真下发。

### 开局落袋

1. `ScenarioData` 头文件不持 pb 类型（只在 `.cpp` 解析）。`ApplyInitialData` 只完整性校验 + 缓存。Data 无 `ApplyToGame`。
2. **硬卡**：**禁止**在 `SetInitialData` 里改 `BaseData`。庄、骰、发牌 Step 在 `IsEnabled()` 时读 `GetInitialData()` 再写。
   首局庄：`banker_seat` → `SetZhuang` / `SetFirstZhuang` / `SetJuCount(1)` / `SetLianZhuang(1)`。骰：固定骰子后仍调 `MixMah`，再把 `asc` 压成 `0`，墙按 Fixture 顺序摸。发牌：`SetWalls(wall)`，每座手牌排序后 `SetHands`。
   **硬卡**：`GetIsAIModel()` 为真时，系列 `InitStep` 只换环上已焊的定庄、骰子、发牌三处 `CreateStep`，分别换成 `AIModelGameZhuangStep` / `AIModelGameChipStep` / `AIModelGameTakeFirstStep`；为假留环上原来的类。其余边不改。禁止在这三只普通类的函数体里写回放或场景分支（`RC-AI-OPEN-STEP`）。
   三只回放和场景共用。`AIModelGameZhuangStep` 覆盖 `JudgeZhuang` / `JudgeFeng`；`AIModelGameChipStep` 覆盖 `RandomChip` / `MixMah`；`AIModelGameTakeFirstStep` 覆盖 `TakeFirst`。
3. 场景分支先于回放分支。`IsEnabled()` 为假才读回放初值。

### 声明出牌

1. **硬卡**：使用声明接口的开局选择走 `GetDeclarationAnswers()`，不要占用行牌动作的 `ActionType` / `MsgPower`。基类返回空表，运行时不会按游戏自动生成。
   详设声明表有行时，按详设落点覆写这张表，分层同上面的分层。一行是询问 `msg_id`、应答 `msg_id`、构造函数。表空不覆写。不猜消息，不猜层，不改骨架协议。
   Fixture `declarations` 优先：整数读 `int_values[0]`，牌集读 `cards`。无声明时回落询问里的建议值；没有建议值就回空包，与超时同口径。`askid` 沿用询问包，询问为 0 再用外层 `ask_id`。kind 记在系列枚举，不进骨架。
2. 出牌附带值由 `AdjustPlayFlag` 按已冻结协议和需求计算；没有差异时保留默认值。不要把具体玩法的标记值、候选编号或回退规则当通用约定。
3. 系列 `OnHandleServerMessage`：先记系列专属询问，再调基类（基类已做声明注入、`EndWait`、`Power`、`SpecfPower`、`HuEx`、`Drawn`、`EndGame`），返回后再处理基类不认的系列消息。骨架 `OnMsg*` 只认 lml。
   `GetAction` 按 `ask_id` 缓存一次。C→S **必须** `EnqueueClientMessage` 再 `DrivePendingClientMessages`，**禁止**在 `OnMsgPower` 调用栈同步 `SendClientMessage`。

### 系列结算

1. **硬卡**：系列不下发框架 `MsgHuEx` 时，只在系列结算消息里记一次。**禁止**和 `OnMsgHuEx` 各记一遍。
   得分且带番种的行记一次 `ScenarioHuResult`（同座不重复）。其余分项写成扁平 `ScenarioScoreDetail`。按座把 `score` 累加进 `ScenarioWinResult`。`RecordDetails` 后 `RecordHuSettlement`。**禁止**再填 `bonus_tiles` / `extra_results` / `kong_results`。不重写 `BuildSettlementPayload`。
2. 局末仍由骨架在 `MsgEndGame` 上 `FinalizeAndReport` → `PostSettlementData`。**禁止**把 `EndGame` 框架钩子当上报点。
   `game_simple` 在调基类前，按座把 `GetWinLostBySeat` 写入 `UpdateWinResults`。

### 日志

1. **硬卡**：场景日志一律 `Algorithm::FormatR(GetScenarioData()->GetRoundId(), "[Scenario] ...")`。未启用（`IsEnabled()` 为假）直接返回，不打日志。
   路径用 `LOGD`：收包、准备动作、派发 C→S、发包、流局、终局、上报字节数。失败用 `LOGE` 并带原因：序列化失败、解析失败、缺牌、当前 Step 为空、上报口为空、快速结束回调为空或返回假。
2. 牌组对不上时仍按 fixture 组包下发，打一行 `no matching comb`，把校验留给服务端。禁止逐张刷屏。

### 快速结束

1. **硬卡**：fixture 动作为 `kActExit` 时只请求退出，不注入 C→S。`HandleExitAction` 把状态改为待退出并清空待发队列。
   待退出期间：S→C 仍 `PostMessage`，不再分派 `OnMsg*`，也不再入队。队列排空后打 `exit: starting quick end`，回调为空或返回假都 `LOGE`。回调成功后才算已开始。
2. **硬卡**：快速结束回调必须实现，而且只在 AI 模式开关打开时绑定。`OnGameStart` 写入 `GetIsAIModel()`：回放或场景 `IsEnabled()` 为真才是开。开关为真时系列调用 `SetQuickEndCallback`，回调体是 `OnGameEnd(INVALID_ID, kQuick)`，内部 `OnEndResult(kEtQuick)`。开关为假不绑。不进对外 Scenario 接口。禁止写成某个系列或玩法的名字，禁止在 `Init`/构造函数里无条件绑。测试面 `1-env`/`replay_ready` L6 按此验。
3. 已开始后，普通消息仍走原路径，便于结算握手。`MsgEndGame` 不再 `Drive`，避免把快速结束打重。`MsgActionNotify`（815）被拒时先看下一条动作：下一条是退出就直接请求退出，不把退出动作缓存成下一步；下一条不是退出则缓存，保持原顺序。
4. 已开始的上报把 `end_type` 写成 `kEndDisband`，`content` 写成 `scenario_exit`。正常胡、流局仍写 `hu` / `draw`。

### 操作轨迹

1. **硬卡**：轨迹默认关，`operation_trace_enabled_` 初始 `false`。只在 AI 模式开关为真、快速结束回调已经绑上时调用 `SetOperationTraceEnabled(true)`（常在系列 `OnGameStart`）。开关为假不上报，`trace_rounds` 为空。禁止在构造函数里按系列名或玩法名写死打开。测试面 `1-env`/`replay_ready` L5 按此验。
2. 步号存在 `ScenarioData::current_trace_step_`，初值 `-1`。读到一条输入 `Action` 时 `SetTraceStep(action.step())`。同一 `step` 的权限和操作记在 `GetOperationTrace()`，座位按数字升序。
3. 入队一条 `action_item` 前先追加操作，`result` 初值 `pending`，牌和 `flag` 抄这条输入。出牌会把刚追加的那条改成实际发出的牌和 `AdjustPlayFlag` 的结果。`MsgPower` 到达时记权限：只收 `GetTraceActionTypes` 里、掩码命中的动作（出、吃、碰、杠、胡、过、听）；过再并上 `kPowerIdCancelC`。吃碰杠只收对得上的 comb，胡再附 `hu_mah`。
4. **硬卡**：成功广播只把该座最近一条同类型、且仍是 `pending` 的操作改成 `success`。出牌 `MsgPlayS`、吃 `MsgChowS`、碰 `MsgPungS`、杠 `MsgKongS`、胡 `MsgHuEx` 的 `hu_seat`、听 `MsgWaitS`。`MsgActionNotify`（815）按 `act_flag` 段改成 `failed` 并写入 `action_flag`。过没有成功广播，只在 `MsgCancel` 已派发、且没收到失败通知时改成 `success`。同一广播只改最近一条，禁止改更早的同类型。没有对应 `pending`、但失败码非 0 时，在当前步补一条 `failed`。
5. `FinalizeAndReport` → `BuildSettlementPayload`：开关开着才按步号升序写入 `Settlement.trace_rounds`。一步一个 `TraceRound`：`step`、按座 `TracePlayer`。座上 `powers` 是权限轨迹，`operations` 是操作轨迹（`action_type`、`card_values`、`flag`、`result`、`action_flag`）。`result` 只认 `pending` / `success` / `failed`。开关关着不写这个字段。`trace_rounds` 不参与对拍。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `ScenarioLogic` / `CommonGameScenarioLogic` / `GameScenarioLogic` | 三层；差异按系列和玩法归属 |
| `GetDeclarationAnswers` | 基类空表。详设有声明行才按详设落点覆写，分层同本卡。询问消息 → 应答消息；不走 `MsgPower`。表空不写 |
| `AdjustPlayFlag` | 按冻结协议和需求计算出牌附带值 |
| `GetInitialData` | Step 读缓存写 `BaseData` |
| `AIModelGameZhuangStep` / `AIModelGameChipStep` / `AIModelGameTakeFirstStep` | `GetIsAIModel()` 时替换环上已焊的定庄、骰子、发牌；普通局留原类 |
| `EnqueueClientMessage` / `DrivePendingClientMessages` | C→S 排队 |
| `RecordHuSettlement` | 系列结算消息里记一次 |
| `FinalizeAndReport` | 挂 `MsgEndGame` 后；禁止当框架钩子 |
| `Algorithm::FormatR` + `[Scenario]` | 场景日志；局号取 `GetScenarioData()->GetRoundId()` |
| `kActExit` / `SetQuickEndCallback` | AI 模式开关打开时系列必须绑定；回调 `OnGameEnd(INVALID_ID, kQuick)` |
| `kEtQuick` / `kEndDisband` | 桌内快速结算；上报内容 `scenario_exit` |
| `SetOperationTraceEnabled` | 随 AI 模式开关和快速结束回调打开；默认关；禁止按系列名写死 |
| `TraceRound` / `TracePlayer` | 上报一步；`powers` 权限，`operations` 操作；`result` 为 `pending` / `success` / `failed` |
| `GetTraceActionTypes` | 公共只有出、吃、碰、杠、胡、过、听，权限轨迹只记掩码命中的。`kActExit` 和开局声明不进这张表。系列扩展动作由该系列覆写本函数再加，公共表不写 |

## 4. 反例

1. 改 `ai_model/scenario/interface/` 或 `external_interface.h`，或 include 回放实现头。
2. Data 头持有 pb 类型，或 `SetInitialData` 里改 `BaseData`。
3. `OnMsgPower` 调用栈里同步 `SendClientMessage`。
4. 把具体玩法的出牌标记算法作为通用规则。
5. 框架 `MsgHuEx` 和系列结算消息各记一次结算。
6. 场景日志不带局号或不用 `[Scenario]`；未打开操作轨迹却上报 `trace_rounds`。
7. `kActExit` 仍注入 C→S 或待退出期间继续入队；快速结束回调为空仍当成功，或在 `MsgEndGame` 上再 `Drive` 一次。
8. 过在派发前就记成 `success`。
9. `DM_FORCE_DISABLE_SPECF` 下 `GetIsAIModel` 仍返回 true，或子类重写该读口。

## 5. RC-*

一类：`RC-AI-SCENARIO`。开局换步：`RC-AI-OPEN-STEP`。
