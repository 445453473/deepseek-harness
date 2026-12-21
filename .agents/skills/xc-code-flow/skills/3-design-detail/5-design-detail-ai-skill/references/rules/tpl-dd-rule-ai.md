# AI 详设规则

1. **协议全覆盖**：`hld_proto.md` 冻结表的每条消息都要在 §1.1 出现；不接管的写“不接管”，禁止漏项。
2. **分类口径**：只认 `kStrictPush` / `kOptionalPush` / `kAutoReply` / `kReplayReply` / 不接管；未登记按 `kOptionalPush`。
3. **三层落点**：骨架 `ai_model/*`、系列 `common_ai_model/*`、玩法 `ai_model_game/*`；玩法默认空 stub，增量写系列。
4. **硬卡**：禁止改 interface；回放 / 场景禁止互相 include 实现头；禁止把逻辑写进 Step / Context。
5. **上报点**：`FinalizeAndReport` 只在 `MsgEndGame` 之后；禁止 `EndGame` 钩子。
6. **场景口径**：开局声明走 `GetDeclarationAnswers`，不占 `MsgPower`。需求或概要点名了开局声明时，§2.1 按询问、应答、构造各写一行，§3 按第 3 条三层落点填写，和本篇其他符号同一套。不在本条写死落哪一层。没点名则 §2.1 留空，§2.2 写沿用基类空表，不编消息。出牌 flag 只认系列哨兵；结算按 `RecordHuSettlement` 记一次；C→S 走 `EnqueueClientMessage` / `DrivePendingClientMessages`。
7. **字段来源**：消息名、字段名只从 `hld_proto.md` 取，禁止臆造。
8. **验收**：正常 / 失败 / 超时 / 重连四类都要有结论。

## 交卷硬卡

- `hld_proto.md` 冻结表每条消息在 §1.1 恰出现一次。
- 标题层级照 publish；消息 / 字段名只从 `hld_proto.md` 取。
- 无 TBD；不改 interface。
