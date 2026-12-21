# AI 代码落点

> 只写系列 / 玩法 AI 目录；骨架与 interface 只读。落点相对 `{code_root}/src/`。

## 1. 回放

| 文件 | 类 | 方法 | 说明 |
| --- | --- | --- | --- |
| `ai.common_ai_dir/replay/` | `CommonGameAIModelLogic` | `CreateData` / `CreateParser` / `CreateVerify` / `InitProtocolRegistry` / `ClassifyServerMsg` / `VerifyMsgFields` / `TryFieldCompareExtension` / `RewriteClientReplyAskId` / `ExtractSeatFromPowerResponse` / `IsAbnormalEndReplayEvent` | 系列增量 |
| `ai.game_ai_dir/replay/` | `GameAIModelLogic` | 按需 override | 玩法默认空 stub |

## 2. 场景

| 文件 | 类 | 方法 | 说明 |
| --- | --- | --- | --- |
| `ai.common_ai_dir/scenario/` | `CommonGameScenarioLogic` | `GetDeclarationAnswers` / `AdjustPlayFlag` / `OnHandleServerMessage` / `InjectSpecialAction` / `BuildSettlementPayload` | 系列增量 |
| `ai.game_ai_dir/scenario/` | `GameScenarioLogic` | 按需 override | 玩法默认空 stub |

## 3. 协议分类

| 消息 | 类别 | 落点 |
| --- | --- | --- |
|  | `kStrictPush` / `kOptionalPush` / `kAutoReply` / `kReplayReply` / 不接管 |  |

## 4. 自查

- [ ] 回放 / 场景未互相 include 实现头。
- [ ] 未改 `interface/` / `external_interface.h`。
- [ ] `FinalizeAndReport` 只在 `MsgEndGame` 后。
- [ ] `dd_ai.md` §2.1 有声明行时，`GetDeclarationAnswers` 已按 §3 落点覆写，路径只跟落点。未占 `MsgPower`。表空则未覆写。
- [ ] 结算只记一次，未重复 `RecordHuSettlement`。
