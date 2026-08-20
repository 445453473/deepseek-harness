<!--
@xc.asset id: fw-mah-da-closing-short
@layer: fw
@stage: da
@profile: game-mahjong
@purpose: design-arch FIFO closing card (profile-specific; not in skill agents)
@consumers: design-arch-skill
-->

# 概要收尾（game-mahjong · 贴 prompt 最后）

> 本卡是 **唯一允许全文贴进子任务 prompt** 的短卡（抗 FIFO）。通用机制仍在 `architect.md` 收尾硬卡。
> 玩法差异只来自本模块 `spec_*` / delta；本卡不点名具体玩法规则。

【profile 收尾 · 写完再看一遍】
- 线上 int 枚举（`score_type`、换张方向若上线）本阶段写入 §3.2 `kXxx=N`；禁止只写「见 `*_define.h`」交差。
- proto 带 `score_type` 的袋必须进 §4.1；§5.3 mermaid 杠/胡后必须画出该消息。禁止只在冻结表点名、时序里删掉。
- `score_type` 不得丢落点是 §3.2（另用 §5.3 钉消息名）；禁止标 `M-flow` 甩给详设。
