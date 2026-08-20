<!--
@xc.asset id: fw-mah-tk-closing-short
@layer: fw
@stage: tk
@profile: game-mahjong
@purpose: task FIFO closing card (profile-specific; not in skill agents)
@consumers: task-skill
-->

# 拆任务收尾（game-mahjong · 贴 prompt 最后）

> 本卡是 **唯一允许全文贴进子任务 prompt** 的短卡（抗 FIFO）。通用机制仍在 `tasker.md` 收尾硬卡。
> 玩法差异只来自本 shard 的 design FN；本卡不点名具体玩法规则。

【profile 收尾 · 写完再看一遍】
- 完成标准 ≤5 条、≤180 字；超长只许拆卡，禁止删 Msg*/Send*/k* 凑闸。
- Step 契约 depends: T020；本文件 FN 必须全挂。
- design 已标 ② 的 FN 禁止压成 ① 空卡交差。
- design 未声明的钩子禁止写进完成标准。
