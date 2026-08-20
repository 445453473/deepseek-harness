<!--
@xc.asset id: fw-mah-play
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: play
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 打牌行为基线（mah_frame / lml）

> 行牌动作与 `lml_protocol` 报文对应关系。失败码见 [../meta/fw-meta-error-code.md](../meta/fw-meta-error-code.md)。
> 分类链：`OP-` → `spec_play.md` → 本分册 → `delta-play`（见 [fw-meta-rule-class-map.md](../meta/fw-meta-rule-class-map.md)）。

## 1. 动作 ↔ 协议（①复用）

| 动作 | 请求 | 广播/结果 | 权限 |
| --- | --- | --- | --- |
| 摸牌 | — | `MsgTake` (781) | 常随 `MsgPower` |
| 出牌 | `MsgPlayC` (782) | `MsgPlayS` (783) | `MsgPower` + 可选 `MsgPlayLmts` |
| 过 | `MsgCancel` (784) | — | |
| 吃 | `MsgChowC` (788) | `MsgChowS` (789) | `MsgPower.combs` |
| 碰 | `MsgPungC` (790) | `MsgPungS` (791) | |
| 杠 | `MsgKongC` (792) | `MsgKongS` (793) | 含直/补/暗（comb.flag） |
| 胡 | `MsgHuC` (785) | `MsgHuEx` (787) | |
| 听 | `MsgWaitC` (797) | `MsgWaitS` (798) | 提示 `MsgWaitInfos` |

副露结构：用 `lml_protocol.CombInfo`，**禁止**自建 `XxxMeldInfo` 替代。

## 2. 能力边界

| 能力 | 基线 | 禁止 |
| --- | --- | --- |
| 可操作集合 | ①只通过 `MsgPower` 下发 | 自建 Notify.op_mask 平行通道 |
| 禁吃 | ①不发吃权限即可 | 删除/重造 lml 吃消息 |
| 杠后补牌 | ①`MsgTake`（flag 区分） | 另造「杠摸」XYID |
| 出牌限制 | ①`MsgPlayLmts` | 玩法侧再造禁打列表消息 |
| 动作广播 | ①`MsgActionNotify` 等 | 自建统一 OpNotify 替代全部分发 |

## 3. 行为要点

- 上表同义动作不应在玩法专属 proto 再造一套报文。
- 财神打出/特殊限制：优先扩 `MsgPlayLmts` / Power；装不下再 ③ 增量。
- Step 选型见 [fw-mah-class-map.md](fw-mah-class-map.md) §3。
