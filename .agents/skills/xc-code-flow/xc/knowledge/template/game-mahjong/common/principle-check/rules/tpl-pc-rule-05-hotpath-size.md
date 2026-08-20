<!--
@xc.asset id: tpl-pc-rule-05-hotpath-size
@layer: tpl
@stage: common/pc
@profile: game-mahjong
@purpose: hot-path file size as core class rule
@consumers: principle-check-skill
-->

# 热路径体积（核心规则 · P-06 / HC-G5）

弱模型只窄读。手册进 `*-full` / stage 拆文件，**禁止**把长文塞进写码热路径。

| 对象 | 预算 | 超限级别 | 处置 |
| --- | --- | --- | --- |
| `base/mahs/*-short.md` | ≤ **100** 行 | **P1** | 细则迁同目录 `*-full.md`；`domain_cards` 仍只挂 `*-short`（HC-I2） |
| `skills/*/SKILL.md` | ≤ **400** 行 | P2 | 拆到 profile `rules/` |
| `template/<profile>/**/rules/**/*.md` | ≤ **350** 行 | P2 | 按主题拆（如 task `01` / `01c` / `01d`） |
| `*-full.md` | 不限 | 不检 | **禁止**写入任务卡 `domain_cards` |

探针：`PC-PIPE-03`。本规则是一类口径，**不**进 G1–G10。
