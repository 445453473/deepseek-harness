<!--
@xc.asset id: fw-mah-ci-closing-short
@layer: fw
@stage: ci
@profile: game-mahjong
@purpose: code-implement FIFO closing card (profile-specific; not in skill agents)
@consumers: code-implement-skill
-->

# 写码收尾（game-mahjong · 贴 prompt 最后）

> 本卡是 **唯一允许全文贴进子任务 prompt** 的短卡（抗 FIFO）。通用机制仍在 implementer 收尾硬卡。
> 玩法差异只来自本卡 acceptance / domain_cards；本卡不点名具体玩法规则。

【profile 收尾 · 写完再看一遍】
- 仅当本卡策略为 ②：必须写 override；① 卡保持空 stub，禁止把 ① 写成假 ②。
- acceptance 未写的钩子禁止当本玩法差异实现。
