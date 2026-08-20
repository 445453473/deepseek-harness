<!--
@xc.asset id: fw-mah-hu
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: hu
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 胡牌类型基线（mah_frame / lml）

> 胡相关请求/广播走 `lml_protocol`。字段细节见 [fw-mah-protocol-lml.md](fw-mah-protocol-lml.md)。
> 分类链：`HU-` → `spec_hu.md` → 本分册 → `delta-hu`（见 [fw-meta-rule-class-map.md](../meta/fw-meta-rule-class-map.md)）。

## 1. 协议（①复用）

| 项 | 协议 | 说明 |
| --- | --- | --- |
| 胡请求 | `MsgHuC` (785) | C→S |
| 胡结果 | `MsgHuEx` (787) + `MsgHuItem` + `WinLost` | 含一炮多响 `duo_xiang` |
| 权限 | `MsgPower`（`hu_mah` / `hu_point` / `hu_type`） | |
| 常见 hu_type | 自摸 / 点炮 / 抢杠 / 杠上花等（框架宏） | 玩法启用子集 |

## 2. 能力边界

| 能力 | 基线 | 禁止 |
| --- | --- | --- |
| 一炮多响 | ①`duo_xiang` + 多 `hu_items` | 自建多响平行消息 |
| 实时分 | ①`WinLost` / `MsgPlayerScore` | 另造 ScoreNotify 替代 HuEx 分 |
| 胡展示广播 | ①`MsgHuEx` | 自建 `HangzhouMahjongHuNotify` 替代骨架 |
| 胡后续打/整局结束 | ①由状态机默认行为 | 除非玩法差异，勿平行造结算环 |
| 玩法特殊胡因 | ③装不下再增量字段或系列扩展 | 整套替换 HuC/HuEx |

## 3. 弱模型口诀

- 胡类型/支付类型等业务枚举 → `*_define.h`，proto 用 `int32`。
- 设计时序写 `lml_protocol.MsgHuC` / `MsgHuEx`，不要写平行 Hu=1007。
