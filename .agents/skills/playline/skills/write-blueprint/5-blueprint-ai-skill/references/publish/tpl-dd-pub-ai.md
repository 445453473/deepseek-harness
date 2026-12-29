# AI（`dd_ai`）

> 只写回放 / 场景两套旁路；对局 Step、五类路由、`ServerMsgCategory` 细项按 `how-*` 落地，禁止另起写法。

## 1. 回放

### 1.1 协议分类

| 消息 | 类别 | 字段校验 | 初值反推 | 说明 |
| --- | --- | --- | --- | --- |
|  | `kStrictPush` / `kOptionalPush` / `kAutoReply` / `kReplayReply` / 不接管 |  |  |  |

### 1.2 分层与覆盖

- 骨架 / 系列 / 玩法三层各覆盖什么，哪些 override。
- `InitProtocolRegistry` 注册哪些系列消息。
- `ClassifyServerMsg`、`VerifyMsgFields`、`TryFieldCompareExtension`、`RewriteClientReplyAskId`、`ExtractSeatFromPowerResponse`、`IsAbnormalEndReplayEvent` 的策略。

## 2. 场景

### 2.1 声明回答

需求或概要点名了开局声明才填行。落点填 §3，和本篇其他符号同一套。没点名整表留空，§2.2 写沿用基类空表。

| 询问消息 | 应答消息 | 构造 / 字段 | 说明 |
| --- | --- | --- | --- |
|  |  |  |  |

### 2.2 出牌与结算

- `GetDeclarationAnswers` / `AdjustPlayFlag` / `GetInitialData` 的策略。
- `OnHandleServerMessage` 系列专属询问、结算记录、`RecordHuSettlement` 的口径。
- `FinalizeAndReport` 只在 `MsgEndGame` 之后。

## 3. 文件与落点

| 文件 | 类 | 方法 | 策略 |
| --- | --- | --- | --- |
| `common_ai_model/replay/` | `CommonGameAIModelLogic` |  |  |
| `common_ai_model/scenario/` | `CommonGameScenarioLogic` |  |  |
| `ai_model_game/replay/` | `GameAIModelLogic` |  |  |
| `ai_model_game/scenario/` | `GameScenarioLogic` |  |  |

## 4. 禁令

- 禁止改 `ai_model/*/interface/` 与 `ai_model/interface/external_interface.h`。
- 回放与场景禁止互相 include 实现头。
- 禁止把回放 / 场景逻辑写进 Step / Context。
- 禁止把 `EndGame` 当回放 / 上报钩子。

## 5. 验收

- 正常：回放严格消息逐条推进；场景声明 / 出牌 / 结算可跑通。
- 失败：字段不符、录像缺失、未知消息按 `kOptionalPush` / 兼容口径处理。
- 超时：询问无应答走建议值或空包，与超时同口径。
- 重连：`Relink*` 不阻断；场景与回放启用状态正确。
