# 生命周期与入口（how-logic）

见对照。

## 1. 对照

- 对照：`GameLogic` 在模块初始化、对局初始化、消息入口、重连、写分与结束各阶段做什么。
- 不对照：具体步骤内部规则、配置默认值。

## 2. 做法

1. **模块初始化**：`GameLogic::Init(ITablePtr)` 绑定宿主，只做一次；`InitEventListener()` 注册事件。
2. **对局开始**：`OnGameStart(config)` → `OnResetGameStart()`：
   - `InitContextData()` / `ResetRound()` / `Reset()` 配置与上下文；
   - `InitTableData()` 写人数、座位等；
   - `LoadGoldJsonConfig` 或 `LoadBoxJsonConfig` 加载规则；
   - `GameInit::InitBase` → `InitData` → `InitStep` → `InitAlgorithm`；
   - `StepManager::Start()` 启动。
3. **初始化顺序固定**：`InitBase` → `InitData`（含 `SeedRng(round_id)`、`BuildNoJokerDeck`、`ShuffleCards`）→ `InitStep` → `InitAlgorithm`。
4. **配置入口**：好友房 `LoadBoxJsonConfig`，金币场 `LoadGoldJsonConfig`；玩法差异只在对应函数里覆盖，不散落 Step。
5. **消息入口**：`HandleMessage` 只判断协议域并转 `GameContext`，不写业务；当前 `Step::HandleMessage` 处理阶段消息，`ActionStep` 汇总动作包。
6. **重连**：`OnGetScene(seat, ask_id)` → `StepManager::OnRelink(seat)` → 当前 Step 的 `OnRelink` / `GameContext::SendSceneOnRelink*`。
7. **结算/结束**：`ResultStep` 汇总，`GameLogic::WriteScore` 写分，`EndGame` 结束，`UpdateContext` 回写跨局信息。
8. **托管/离线**：`OnBotStatus` / `OnBotAction` / `OnBotAutoAction`；超时/托管最终回到 Step 的 `DealTimeOutAction` / `DealAutoAction`。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `GameLogic::Init` | 模块初始化 |
| `OnGameStart` / `OnResetGameStart` | 对局初始化 |
| `GameInit::InitBase/InitData/InitStep/InitAlgorithm` | 固定顺序 |
| `SeedRng(round_id)` | 随机可复现 |
| `LoadBoxJsonConfig` / `LoadGoldJsonConfig` | 配置入口 |
| `OnGetScene` / `StepManager::OnRelink` | 重连 |
| `WriteScore` / `EndGame` / `UpdateContext` | 结算收尾 |

## 4. 反例

1. 跳过 `InitData` 直接 `InitStep`。
2. 在 `HandleMessage` 里直接改手牌/组合。
3. 在 Step 里直接调宿主写分。
4. 重连时重发一轮 `OnGameStart` 或重复发牌。
5. 配置默认值写到 `GameLogic` 业务函数里。

## 5. RC-*

一类：`RC-ZIPAI-LIFECYCLE`。一类：`RC-ZIPAI-MSG-ENTRY`。一类：`RC-ZIPAI-RELINK-ENTRY`。
