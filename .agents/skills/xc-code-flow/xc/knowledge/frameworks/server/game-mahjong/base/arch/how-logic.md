# 对局入口编排（Logic）

见对照。

## 1. 对照

- 对照：本类只留哪些入口、收包怎么转、JSON 在哪解、整场出口放哪；房主座何时 `SetHostChairId`、写入后读哪口。
- 不对照：焊环、组墙、挂番、各 Step 钩子；业务 `SendXxx` 走 `SendMessage` 还是 `SendScene`。

## 2. 做法

1. **方法闭集**（基线 common，按职责对表，禁脑补「只有 OnGameStart」）：

| 块 | 方法 |
| --- | --- |
| 生命周期 | `Init` / `Reset` / `OnGameStart` / `OnGameEnd` / `OnGetScene` / `HandleMessage` / `CalcTotalScore` / `GetMax\|MinChairCount`（`CalcTotalScore` 读 Data 跨局累计，整场才调） |
| 托管/桌况 | `OnBotStatus` / `OnBotAction` / `OnBotAutoAction` / `OnBotAutoStatus` / `OnOnlineStatus` / `OnUseProps` / `GetClockTime` / `GetCardCounter` / `GetCurrentChairID`（框架直接调用、不走业务协议：状态开关进 `OnBotStatus` / `OnBotAutoStatus`，超时与自动出牌进 `OnBotAction` / `OnBotAutoAction`（内部 `DealTimeOutAction` / `DealAutoAction`）。`CommonGameLogic` 有默认实现；玩法仅在特殊状态或自动出牌策略时 override 这 4 只，禁止为托管新开 `Msg*`、禁止另立落点） |
| 金币/写分 | `GetGameMode` / `IsRobot` / `GetUserVirtualScore` / `WriteVirtualScore` / `WriteScore` / `WriteScoreInGame` / `GetUserScore` / `EndGame`（局终写分由 Result 编排，Result 调 `GetGameInterface()->GetGameMode() == kGameModeGold`，禁止裸 `GetGameMode()`、禁止比 `2`；禁止只传座位和分数；`CalcTotalScore` 是整场；`GetUserScore` 返回 `ScoreRecord::UserScore`，禁止再当 `ScoreRecord` 下标） |
| 发包/状态 | `SendMessage`（`GetIsAIModel` 时吞掉转 AI） / `SendScene` / `UpdateContext` / `SetGameState` / `GetGameState` / `GetStateName` |
| getter 纯虚 | `GetSvrData` / `GetSvrCfg` / `GetDragonMah` / `GetContext` / `GetAlgorithm` / `GetEventManager` / `GetAIModelLogic` / `GetScenarioLogic` / `GetGameInit` |
| 开局配置 | `InitTableData` / `InitContextData` / `LoadBaseJsonConfig` / **`LoadBoxJsonConfig` / `LoadGoldJsonConfig`** / `ParseEntranceConfig` |
| 其它 | `OnResetGameStart` / `InitEventListener` / `IsSubgameMessage`（玩法可 override） |

    **硬卡**：`DECLARE/IMPLEMENT_DYNAMICCREATE(GameLogic)` 只在玩法 `game_logic.cpp`。禁止玩法 `public BaseXxx` 跳过 `CommonGameXxx`。文件头宏写本文件自己的名字。版本常量只在 `version/<id>.cpp`。
    **硬卡**：本类禁止直接打业务包。`SendMessage` / `SendScene` 不在本类调（`RC-SEND-CHANNEL`）。
    **硬卡**：每局 `OnGameStart` 先 `OnResetGameStart`（`ResetRound` 已把房主座清掉），再在 `InitTableData` 用 `GetTablePtr()->GetMasterChairID()` 写入 `SetHostChairId`。写入后本局只读 `GetSvrData()->GetHostChairId()`。禁止对 `IGameInterface` 臆造 `GetMasterChairID`，禁止后步再调 `ITable::GetMasterChairID`。

2. **入口链**：`OnGameStart` → `OnResetGameStart` → `InitTableData` → `InitConfigByBox|Gold`（只默认）→ `LoadBoxJsonConfig` / `LoadGoldJsonConfig` → `InitData` → 调 Init。焊环、组墙、挂番不在本类。`OnGameStart` 只写调 Init 入口。
    **硬卡**：Logic §2 禁止出现 `CreateStep` / `AddNext` / `AddNexts` / `InitSuits` / `AddFanType`。写进格子就算越权，即使后面跟「在 Init」。
3. **整场出口不进当局环**：打满局数 / 末局判定在这里读 `GetRoundCount` 再入环，不放 Result，也不焊进当局 Step 链。单局轮庄行为归框架 `ZhuangStep::JudgeZhuang`，本类不重算、不按 `GetNextSeat` 本地递补。
    **硬卡**：打满局数相关需求编号必须在本类清单字面出现，禁止只写 `GetRoundCount` 不写号；轮庄不占本类编号。
4. 分类缓存 `SetBasicFanIds`/`SetAddonFanIds`/`SortFansByMult` 只在 `CommonGameAlgorithm`：须 downcast，禁对 `GetAlgorithm()` 基类指针直调。
5. **硬卡**：JSON 须逐 key `contains`，禁止塞进 `InitConfigByBox`（`RC-CFG-ATOMIC`）。已写出完整 key 且不是「不另开 key」的项，都必须在 Load 被消费。每个 `contains("key")` 到下一 `contains` 之间，必须出现配置清单该行访问器列的完整 setter；番倍再写完整 `kGftidXxx`。逐键对照合法值域，合法特殊值同样传入 setter；`max_mult` 的不封顶值不得因 `>0` 过滤。禁止字面 `SetXxx` / `kGftid*`，禁止只 contains 不 Set。禁止只举几个当代表。人数等已写完整 key、落点在 Data 的，同样要消费，禁止当「父类已消费」跳过。
    **硬卡**：「父类已消费」只当父类 JSON 字段名或父类 `SetXxx` 转蛇形与本 key **同字且同型**。同字同型先调父类，本口不重复。改名 key，或 JSON 是开/关而口是阈值（档位合同是计量而访问器是开关，或相反），必须本口 `contains` + 映射。禁止把近义父类字段当已消费。
    **硬卡**：系列 `LoadBoxJsonConfig` 先调基类同口，再逐 key 覆盖。注释或格子里的「占位」指这笔基类调用，不是未填花括号套查询名 / `TBD` / `???`。正文已调基类并逐 key 覆盖 = 已消费，禁止再标缺口（`RC-CFG-ATOMIC`）。
    必须另有 `LoadGoldJsonConfig` 格子：先调 Box，再只覆盖差异（`RC-CFG-LAYER`）。系列 Init / Step 只 `Get`，别自己解，也别去打开玩法那份配置。
6. **硬卡**：`HandleMessage` 只按 XYID 段转给 Context，禁止按单个 `msg_id` 特判。
   `HandleMessage`：收包接口。只按 XYID **段**（`MLXY_FIRST..LAST` / `SCMJ_FIRST..LAST` / `IsSubgameMessage`）交给 `GetContext()->HandleMessage`，由 Context 转 `GetCurStep()->HandleMessage`。基线这段就够；需求含换张 / 定缺时，其号已在系列段里。禁止再按单个 `msg_id` / 扩展态 `GetStep` 特判转发。Logic 不解析、不落 Data、不裁决。禁在 `*_logic.h` 内嵌 `CmdId`/`kRequestId*Enter/Ready`。
7. `GetStateName`：先 `GetGameStateString`，未命中再 `GetExtendedGameStateString`。中文名只在 define 名表，禁止 `switch` 返回字面量。
8. **不属于**对局 Logic：进房 Enter、准备 Ready、大厅匹配。
9. 文件头顶上那个宏写这个文件自己的名字，别抄别人的。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `OnGameStart` / `LoadBoxJsonConfig` / `LoadGoldJsonConfig` | 入口编排；JSON 只在这里 `contains`，同一段带齐该 key 的完整 setter / `kGftidXxx`；Gold 先调 Box，只覆盖差异；注释「占位」= 先调基类同口 |
| `InitConfigByBox` / `ByGold` | 只默认，不带 JSON |
| `HandleMessage` | 按 XYID **段**转 Context → 当前 Step |
| `GetStateName` / `GetGameStateString` / `GetExtendedGameStateString` | 禁止 `switch` 中文 |
| `CalcTotalScore` | 整场才调；不进当局环 |
| `GetRoundCount` | 整场出口在 Logic 读；不进当局环 |
| `DECLARE/IMPLEMENT_DYNAMICCREATE(GameLogic)` | 只在玩法 `game_logic.cpp` |
| `SetHostChairId` / `GetHostChairId` / `GetTablePtr()->GetMasterChairID()` | `InitTableData` 抄进 Data；之后只读 `GetHostChairId` |

## 4. 反例

1. `*_logic.h` 内嵌 1001~1009 CmdId + 按该表路由。
2. `InitConfigByBox(..., json)` 在 Config 内读完全部 CFG。
3. 在 Logic 里写 `CreateStep` / `InitSuits` / `AddFanType` / Step 名单。
4. `GetStateName` `switch` 返回中文。
5. 在 Logic 里解析 / 落 Data，或把行牌 / 换张 / 定缺 / 胡判定写进本类。
6. `HandleMessage` 按单个 `msg_id` `GetStep` 再转。
7. 打满局数 / 末局判定焊进当局环或写进 Result；单局轮庄在 Logic 重算或按 `GetNextSeat` 本地递补。
8. `LoadGold` 先调 `LoadBox`，又把 Box 同一批 key 再抄一遍；或 `LoadBox` 只举几个已冻 key 当代表；或把注释「占位」判成未填占位符。
