<!--
@xc.asset id: fw-mah-rule
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: rule
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 基础规则基线（game_simple / mah_frame）

> 拷贝源默认具备的规则能力（非某地区玩法细则）。
> 分类链：需求类 `BASE-` → `spec_basic.md` → 本分册 → design-arch `delta-rule`（见 [fw-meta-rule-class-map.md](../meta/fw-meta-rule-class-map.md)）。

## 1. 基线能力（①有）

| 项 | 基线默认（simple） | 说明 |
| --- | --- | --- |
| 人数 | 4 | 对局座位 0–3 |
| 花色 | 万/条/筒（`suit_count` 默认 3） | 字牌/花牌由玩法决定是否启用 |
| 牌张 | 由花色与是否含字牌/花决定 | simple 标准三门无字无花时约 108 |
| 定庄 | 首局可随机/房主（`FirstZhuangType`）；续局按 `next_zhuang_type` | 见 [fw-mah-config.md](fw-mah-config.md) |
| 吃 | 框架支持；simple 可不发吃权限 | 禁吃 = 不发 power，不删 lml 消息 |
| 碰/杠/胡/过/听 | 框架支持 | 见 [fw-mah-play.md](fw-mah-play.md) |
| 过手胡/碰、2 倍起胡 | 创房开关，默认关 | 见 config |
| 自摸加分 | `self_take_mult_type` 默认不计 | |

## 2. 基线不具备（③才扩展）

| 项 | 说明 |
| --- | --- |
| 财神 / 白板作癞 | 可用 `MsgJoker`；模式枚举进 define |
| 定缺 / 换三张 / 翻鸡 | 地区玩法；系列增量阶段+消息 |
| 吃碰禁手 / 拷响 / 跟庄等 | 玩法规则；优先配置+Logic，勿平行 Op 协议 |
| 字牌/风牌完整规则 | 开花色或玩法扩展牌墙 |

## 3. 与其它分册

- 结算 → [fw-mah-settle.md](fw-mah-settle.md)
- 行牌动作 → [fw-mah-play.md](fw-mah-play.md)
- 阶段序 → [fw-mah-flow.md](fw-mah-flow.md)
- 番种 → [fw-mah-fan.md](fw-mah-fan.md)
- 类落点 → [fw-mah-class-map.md](fw-mah-class-map.md)
