<!--
@xc.asset id: tpl-da-xspec-delta-protocol
@layer: tpl
@stage: da
@profile: game-mahjong
@purpose: tpl-da-xspec-delta-protocol
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 协议合并（已并入 framework-arch）

> 不再单独派 Agent。协议合并 + 组装 hld 见
> `extract-spec/tpl-da-xspec-01-shared-contract.md`。
> 本文件仅作判定规则备忘。

## 规则摘要

1. 合并各 delta「协议影响」，去重同义
2. **父类优先**：①`lml_protocol` → ②系列 proto → ③玩法 proto（可空）→ ④业务枚举进 define.h
3. `base/fw-mah-protocol.md` §3：复用 → 扩展 → 新增；驳回摸打碰杠胡同义双轨与平行全家桶
4. 号段不与 768–901 / 1280–1536 冲突
5. 与 `hld.md` 由同一 Agent 同轮落盘
