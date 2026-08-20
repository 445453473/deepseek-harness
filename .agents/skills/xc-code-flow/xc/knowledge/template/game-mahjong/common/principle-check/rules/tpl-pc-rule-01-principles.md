<!--
@xc.asset id: tpl-pc-rule-01-principles
@layer: tpl
@stage: common/pc
@profile: game-mahjong
@purpose: ten design principles as class rules
@consumers: principle-check-skill
-->

# 设计原则（一类 · 本模块检验面）

来源：最终设计方案 §1.3。本文件回答「合理是什么」；能脚本抓的形见 `tpl-pc-script-run.py` 探针码。

| ID | 原则 | 一类口径 | 探针（可增补） | 不由本模块重复的 |
| --- | --- | --- | --- | --- |
| P-01 | 父类优先 | 先复用再覆写最后新建；空壳玩法 proto 不 import 父协议凑数 | `PC-ART-03` | — |
| P-02 | 差异生成 | 只生成基线装不下的差；tools 禁止玩法字面量 | `PC-PIPE-02` 调 boundary | G1/G2 管写码落点 |
| P-03 | 契约先行 | 先冻协议/配置/时序再单端实现；phase 与产物一致；**上游产物比上次 mark_phase 戳新 → P1 WARN，不回退 phase** | `PC-ART-01` `PC-ART-02` `PC-ART-10` | `check_phase` 只管阶段序 |
| P-04 | 编号贯穿 | 并集：spec_index 在 hld∪design∪task 可追溯（**tasked 起 P0**）；hld 单层 80% 或 SPEC 追溯附录；design 单层缺口 P1（禁为凑号新开 M）；task 只认「覆盖:」且语义豁免入座/码牌/准备开始 | `PC-ART-04` `PC-ART-05` `PC-ART-08` `PC-ART-09` | `check_task_md` 管交付挂号 |
| P-05 | 写入受限 | 任务卡 `may_edit`；禁改框架/FGUI | — | **G1/G2 专管，本模块不重写** |
| P-06 | 分层治理 | 规则进 rules/meta；skill 只编排；**热路径体积见 HC-G5 / tpl-pc-rule-05** | `PC-PIPE-01` `PC-PIPE-03` | — |
| P-07 | 闸门驱动 | 关键规则有脚本；原则脚本走**本入口** | `PC-ART-06` `PC-ART-07` `PC-PIPE-04` | 现有 `check_*` / gate 不改 |
| P-08 | 断点续跑 | 任务落盘；失败只重跑受影响范围 | `PC-ART-01`（tasked 须有 task 文件） | — |
| P-09 | 分层验收 | **7 待补充** | 不检 | 不建 7 节点 |
| P-10 | 基线冻结 | **8 待补充** | 不检 | 不建 8 节点 |

标准句：Skill 回答「这类错为什么错」；脚本回答「已经能稳定抓住哪些形」。
