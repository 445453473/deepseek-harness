<!--
@xc.asset id: fw-mah-dd-closing-short
@layer: fw
@stage: dd
@profile: game-mahjong
@purpose: design-detail FIFO closing card (profile-specific; not in skill agents)
@consumers: design-detail-skill
-->

# 详设收尾（game-mahjong · 贴 prompt 最后）

> 本卡是 **唯一允许全文贴进子任务 prompt** 的短卡（抗 FIFO）。通用机制仍在 `designer.md` 收尾硬卡。
> 玩法差异只来自本模块 `spec_*` / `hld`；本卡不点名具体玩法规则。

【profile 收尾 · 写完再看一遍】
- ②/③ 每条 FN：5～15 行编号实现步骤，禁止三行提纲。不足 5 行 W3 闸门 FAIL。
- SPEC/hld **已声明**的动作限制 → 必须 ② Judge FN，禁止 ① 行写「Judge 内联」交差。未声明 → 禁止当本玩法差异启用。
- 碰/杠/吃单动作 Judge 必须开在该动作自己的 `*Step::Judge`（`PungStep`/`M·C·TKongStep`/`ChowStep`），**禁止**挂在 `ActionStep`/`CommonGameActionStep` 上；FN 标题 `ClassName::Method` 须与 M-flow Step 全表该行「类名」逐字一致，且该行策略须②/③（标①禁止任何模块为该类开 Judge FN）。
- 零件波不得把 W0 的 ① 私自当完成。
- 轴 A（谁胡）以 spec/hld 为准，与轴 B（胡后路由）正交。仅当 spec/hld 明确「单响 / duo_xiang 关」时才写 `SetDuoXiang(false)` 冻结位；禁止把通则卫生句写成玩法默认。
- 首款 ③ Data/Config/Logic 类名落 `CommonGame*`；`<game>_server` 默认空 stub。禁止玩法名前缀 `*ServerData` 当首款实装。
- Config JSON key 必须与 hld §3.1 / 已落盘 `MsgGameConfig` 字段逐字一致，禁止另起一名。
- L0 模块表只索引波次已宣告且已落盘的 M-*；禁止点名不存在的文件。
- Data 用途不得与 spec「一人一胡/至多胡一次」相反（禁止「可多次胡」除非 spec 写明血流）。
- 胡发权禁止合成 `HuStep::Judge`；须分 `JudgeSelf`/`JudgeDiscard`/`JudgeRobKong` 或沿用现有发权/落地分层。
- 同构 `IsFanType*` 合并为少量 FN（模板+差异列），禁止一潘一条长 FN。
- 有冻结 `MsgGameState` 时用 `FillMsgGameState`，禁止自造 `FillMsgMidState`。
