<!--
@xc.asset id: tpl-pc-rule-03-req-classes
@layer: tpl
@stage: common/pc
@profile: game-mahjong
@purpose: 7 vs 8 requirement classes
@consumers: principle-check-skill
-->

# 需求类口径（麻将 7 类）

「7 类 / 8 类」指 `1-spec-clarify` 拆出的 `spec_*.md` 分类，**不是**设计原则条数。

## game-mahjong = 7 类（本 profile 唯一口径）

| 前缀 | 文件 | 内容 |
| --- | --- | --- |
| `CFG-` | `spec_config.md` | 创房选项、开关、档位 |
| `BASE-` | `spec_basic.md` | 牌张、定缺、换张、杠种类 |
| `FLOW-` | `spec_flow.md` | 阶段、轮转、结束 |
| `OP-` | `spec_play.md` | 摸打碰杠胡过 |
| `FAN-` | `spec_fan.md` | 番成立、互斥、倍数 |
| `HU-` | `spec_hu.md` | 自摸/点炮/抢杠等 |
| `SETTLE-` | `spec_settle.md` | 算分、流局、封顶 |

麻将编排（AGENTS 麻将段、本 profile template、reviewer 在 `profile=game-mahjong` 时）禁止写死「8 类 spec」或把 `spec_track` 当麻将必产文件。

## activity-go = 8 类（另一 profile，勿改）

配置 / 准入 / 规则 / 结算 / 状态 / 奖励 / UI / 埋点（含 `spec_track.md`）。通用 skill 只写「类数以 bundle 为准」，不要把麻将改成 8，也不要把活动改成 7。

探针：`PC-PIPE-01`。
