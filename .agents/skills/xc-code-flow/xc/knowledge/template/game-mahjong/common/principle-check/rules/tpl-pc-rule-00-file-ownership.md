<!--
@xc.asset id: tpl-pc-rule-00-file-ownership
@layer: tpl
@stage: common/pc
@profile: game-mahjong
@purpose: principle-check file ownership
@consumers: principle-check-skill
-->

# principle-check 文件归属

本包在 **`template/<profile>/common/`** 下，**不是** 0～6 流程阶段。
人读规范进 `rules/`，机器探针进 `scripts/`，编排进 skill/command，通用 launcher 进 **`tools/common/`**。

| 位置 | 写什么 | 禁止 |
| --- | --- | --- |
| `rules/tpl-pc-rule-*.md` | **一类规则**：原则含义、7/8 类口径、与闸门隔离、范围（待补充项） | 把探针正则、错误码名单当规则全文 |
| `scripts/tpl-pc-script-*.py` | 已能稳定抓住的形（编号覆盖、冻结表、空壳 proto、口径漂移） | 改 G1–G10；写 `runtime/gates/` |
| `bundle.yaml` | 规则清单、报告路径、mode | 把本模块挂进其它 stage 的 `validation.tools` |
| `.xflow/xc/tools/common/tool-common-principle-run.py` | 只做参数解析 + 转发到 profile 脚本 | 麻将字面量 |
| `skills/principle-check-skill/SKILL.md` | 何时跑、读哪份 report | 复述本目录 rules 正文 |
| `runtime/principle_check/` | 本模块报告 / score | 覆盖 `runtime/gates/`、改 `task_server.md` / `hld.md` / 源码 |
| （只读）`runtime/artifact_stamps.json` | 由 `mark_phase` 打戳；本模块 `PC-ART-10` 只读比对 | 本模块写戳；回退 `change.yaml.phase` |

新增规则：先改 `rules/` 一类 → 再在脚本加探针（可选）。禁止只加脚本不写 rule。
