# 回放旁路怎么写

见对照。

## 1. 对照

- 对照：回放分层、五类路由、节奏钩子。
- 不对照：场景旁路、普通对局焊环。AI 开局三步换类只留下面这一句。

## 2. 做法

1. **硬卡**：禁止改 `ai_model/replay/interface/` 与 `ai_model/interface/external_interface.h`（对表源码，不发明虚函数）。禁止 include `ai_model/scenario/` 实现头。`InitBase` 里给 `GetAIModelLogic()` 做 `SetGameInterface`，禁止在 Step 里焊。`GetIsAIModel()` 为真时，系列 `InitStep` 只换环上已焊的定庄、骰子、发牌三处 `CreateStep` 为 `AIModelGameZhuangStep` / `AIModelGameChipStep` / `AIModelGameTakeFirstStep`，为假留原类，其余边不改（`RC-AI-OPEN-STEP`）。
    **分层**：骨架 `AIModelLogic` + `AIModelData` / `Parser` / `Verify` + `ProtocolRegistry` 为 ①。系列 `CommonGameAIModelLogic`：simple **空 stub**。玩法 `GameAIModelLogic`：空 stub。
2. 外部入口：`IExternalInterface` → `GetAIModelInterface()`（`CommonGameLogic` 转 `GetAIModelLogic()`）。启用：`SetModelInitialData` 成功后 `IsEnabled()`。
3. 系列增量只 override：`CreateData` / `CreateParser` / `CreateVerify`、`InitProtocolRegistry`、`ClassifyServerMsg`（默认读 registry）、`VerifyMsgFields` / `TryFieldCompareExtension`、`RewriteClientReplyAskId` / `ExtractSeatFromPowerResponse`、`IsAbnormalEndReplayEvent`。
4. LML 分类在构造里 `RegisterLmlProtocolRegistry`。基类 `InitProtocolRegistry` **默认空**；系列号在此注册，**禁止**改 LML 那份闭集交差。
5. **五类路由**（对表 `ai_model_types.h`）。未登记 / `kUnknown` → `kOptionalPush`。

| 类 | 行为 | lml 代表（对表 `lml_protocol_registry.cpp`） |
| --- | --- | --- |
| `kStrictPush` | 记 actual + 强字段比对 + 推进游标 | `StartGame`/`JuData`/`TakeFirst`/`Take`/`Drawn`/`PlayS`/`ChowS`/`PungS`/`KongS`/`WaitS`/`HuEx` |
| `kOptionalPush` | 记 actual；兼容可跳 | `WallMah`/`Joker`/`PlayLmts`/`WaitInfos`/`Notify*`/`Relink*`/`PlayerMah`/`OutMah`/`TurnData` |
| `kAutoReply` | 不找录像 C→S，直接构造回包 | `MsgEndWait` |
| `kReplayReply` | 三步注入 C→S（弱比对） | `MsgPower` / `SpecfPower` / `SpecfHand` |

6. **硬卡**：C→S 禁止在 `SendMessage` 调用栈同步注入。
   `kReplayReply` 三步：录像直取 → `InferActionReplyFromResult` → `BuildCancelReply`。`MsgPower` 失败可 `TryPickPowerClientReplyFromReplay` / fallback。换张/定缺等批量：系列 `HandleAutoReply` 注入后调 `AutoDispatchBatchedReply`。**禁止** Step 感知应答序。C→S **禁止**在 `SendMessage` 调用栈同步注入（走 `EnqueuePendingAutoReply` + `DriveNextClientEvent`）。
7. **硬卡**：禁止把 `EndGame` 当回放钩子。
   **节奏**：`SetModelInitialData` → `AIModelParser::ParseReplay` → `IsEnabled`。`OnGameStart` 写 `GetSvrData()->SetIsAIModel`。`DM_FORCE_DISABLE_SPECF` 存在时 `BaseData::GetIsAIModel` 固定返回 `false`；该读写口在 `mah_frame`，非虚函数，系列和玩法不得再声明。`Logic::SendMessage`：`GetIsAIModel` 时先 scenario、再 replay，**不**真下发。`MsgEndGame` → `FinalizeAndReport`（`PostAutoTestModelResult`）。**禁止**把 `EndGame` 当回放钩子。牌局初值反推：`ReplayCardData` 对表 `ai_model_types.h`；extractor 在 registry 登记。`VerifyMode`：`kCompatible` 默认可跳版本差；`kStrict` 字节一致。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `AIModelLogic` / `CommonGameAIModelLogic` / `GameAIModelLogic` | 三层；系列 / 玩法默认空 stub |
| `ServerMsgCategory` | `kStrictPush` / `kOptionalPush` / `kAutoReply` / `kReplayReply` |
| `RegisterLmlProtocolRegistry` | LML 闭集；禁止塞系列号 |
| `InitProtocolRegistry` | 基类默认空；系列号在此注册 |
| `EnqueuePendingAutoReply` / `DriveNextClientEvent` | C→S 异步注入 |
| `FinalizeAndReport` | 挂 `MsgEndGame` 后；禁止当 `EndGame` 钩子 |

## 4. 反例

1. 改 interface 头或给 `IAIModelInInterface` 加方法。
2. include scenario 实现头。
3. 改 `RegisterLmlProtocolRegistry` 塞系列号。
4. Step 里 `BeginDeferredAutoReply`。
5. `OnHandleServerMessage` / `HandleReplayReply` 栈内 `SendClientMessage`。
6. `EndGame` 里调 `FinalizeAndReport`。
7. `GetIsAIModel()` 时定庄、骰子、发牌仍是环上的普通类。
8. `DM_FORCE_DISABLE_SPECF` 下 `GetIsAIModel` 仍返回 true，或子类重写该读口。

## 5. RC-*

一类：`RC-AI-REPLAY`。
