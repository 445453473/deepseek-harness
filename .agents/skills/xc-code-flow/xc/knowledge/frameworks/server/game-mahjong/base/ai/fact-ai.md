# AI 回放 / 场景（fact-ai）

见对照。

## 1. 对照

- 对照：回放和场景两套旁路有没有、目录在哪；两套骨架；三层目录；对外口能不能改。
- 不对照：对局 Step、五类路由怎么写；`ServerMsgCategory` 怎么分；`OnMsg*` 怎么排队。

## 2. 做法

1. 路径相对 `{code_root}/src/`。replay 与 scenario **禁止**互相 include。对外口只对表、**禁止**改：`ai_model/replay/interface/`、`ai_model/scenario/interface/`、`ai_model/interface/external_interface.h`。`IExternalInterface` 由 Logic `dynamic_cast`；`GetScenarioInterface` 默认 `nullptr`。

| 套 | 骨架 | 职责 |
| --- | --- | --- |
| 回放 | `ai_model/replay/` `AIModelLogic` | 录像回放 / 校验：收 S→C，按录像注入 C→S |
| 场景 | `ai_model/scenario/` `ScenarioLogic` | 场景驱动：按 `OnMsg*` 走协议路径 |

2. 上报走 `MsgEndGame` 后 `FinalizeAndReport`，**禁止**把 `EndGame` 当 AI 钩子。
3. **三层目录**：

| 层 | 目录 |
| --- | --- |
| 骨架 | `ai_model/{replay,scenario}/` |
| 系列 | `game_<series>/common_game/common_ai_model/{replay,scenario}/` |
| 玩法 | `game_<series>/<game>_server/ai_model_game/{replay,scenario}/`（默认空 stub） |

4. 玩法无差异 → 空继承交差。**禁止**为对称把回放应答或校验写进普通对局 Step / Context。
5. **有** AI 开局专用定庄、骰子、发牌：`AIModelGameZhuangStep` / `AIModelGameChipStep` / `AIModelGameTakeFirstStep`。`GetIsAIModel()` 为真时用这三只替换环上已焊的定庄、骰子、发牌；为假留环上原来的类。
6. 正式包宏 `DM_FORCE_DISABLE_SPECF` 存在时，`BaseData::GetIsAIModel` 固定返回 `false`。该读写口在 `mah_frame`，不走 `AutoProperty`，非虚函数。系列和玩法不得再声明。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `AIModelLogic` / `ScenarioLogic` | 两套骨架；禁止互 include |
| `IExternalInterface` / `GetScenarioInterface` | 对外口；场景默认 `nullptr` |
| `FinalizeAndReport` | `MsgEndGame` 之后；禁止当 `EndGame` 钩子 |
| `AIModelGameZhuangStep` / `AIModelGameChipStep` / `AIModelGameTakeFirstStep` | AI 开局替换环上已焊的定庄、骰子、发牌 |
| `DM_FORCE_DISABLE_SPECF` | 正式包宏；存在时 `BaseData::GetIsAIModel` 固定返回 `false`，且不可重写 |

## 4. 反例

1. 改 `ai_model/*/interface/` 或 `external_interface.h`。
2. replay 实现头 include scenario（或反过来）。
3. `EndGame` 框架钩子里上报。
4. 把回放应答或校验写进普通对局 Step / Context。AI 开局的定庄、骰子、发牌仍是环上的普通类。
