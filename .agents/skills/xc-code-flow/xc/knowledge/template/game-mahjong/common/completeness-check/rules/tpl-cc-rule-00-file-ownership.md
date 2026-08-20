<!--
@xc.asset id: tpl-cc-rule-00-file-ownership
@layer: tpl
@stage: common/cc
@profile: game-mahjong
@purpose: completeness-check file ownership
@consumers: completeness-check-skill
-->

# completeness-check 文件归属

本包在 **`template/<profile>/common/`** 下，**不是** 0～6 流程阶段。
人读规范进 `rules/`，机器探针进 `scripts/`，编排进 skill/command，通用 launcher 进 **`tools/common/`**。

| 位置 | 写什么 | 禁止 |
| --- | --- | --- |
| `rules/tpl-cc-rule-*.md` | **一类规则**：等权落点口径、与闸门隔离、不绑死玩法 | 把某一玩法路径、线上 diff 算法当规则全文 |
| `scripts/tpl-cc-script-*.py` / `tpl-cc-score.py` | 从 spec/design/task/生成代码计算落点完整度 | 写死某一 `game_*` / 子玩法目录；对照线上代码 |
| `bundle.yaml` | 规则清单、扫描布局占位符、豁免名单 | 把本模块挂进其它 stage 的 `validation.tools` |
| `.xflow/xc/tools/common/tool-common-completeness-run.py` | 只做参数解析 + 转发到 profile 脚本 | 麻将字面量 |
| `skills/completeness-check-skill/SKILL.md` | 何时跑、读哪份 report | 复述本目录 rules 正文 |
| `runtime/completeness_check/` | 本模块报告 / score（`report.md` + `report_ai.md` + `score.yaml`） | 覆盖 `runtime/gates/`、改 `task_server.md` / `hld.md` / 源码 |

新增规则：先改 `rules/` 一类 → 再在脚本加探针（可选）。禁止只加脚本不写 rule。
