<!--
@xc.asset id: tpl-sc-rule-00-file-ownership
@layer: tpl
@stage: spec-check
@profile: game-mahjong
@purpose: spec-check file ownership
@consumers: spec-check-skill
-->

# spec-check 文件归属

人读规范进 `rules/`，机器探针进 `scripts/`，编排进 `spec-check-skill`。
**软模式**：脚本只出 `runtime/spec_check/mechanical.md`，**禁止**挂进 `validation.tools` 当硬闸门。

| 位置 | 写什么 | 禁止 |
| --- | --- | --- |
| `rules/tpl-sc-rule-*.md` | 一类：机械 vs reviewer 分工、软模式 | 把探针正则当规则全文 |
| `scripts/tpl-sc-script-*.py` | 悬空引用、index 缺口、TBD 占位、`source_doc.md` 卫生 | 改 G1–G10；写 `runtime/gates/` |
| `bundle.yaml` | 规则清单、产物路径 | `validation.tools` 非空（会变成硬闸门） |
| `report.md` | 人读四维报告骨架 | 机械探针结果冒充四维结论 |
| `runtime/spec_check/` | 机械探针报告 | 覆盖 `spec_check_report.md` |
| `skills/spec-check-skill/SKILL.md` | 何时跑脚本、何时派 reviewer | 复述本目录 rules 正文 |
