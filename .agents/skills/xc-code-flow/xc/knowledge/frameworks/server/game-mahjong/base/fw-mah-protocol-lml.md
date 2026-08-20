<!--
@xc.asset id: fw-mah-protocol-lml
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: protocol lml
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 通用报文（lml_protocol）

> `mah_frame` 框架层报文与号段。流程映射见 [fw-mah-protocol.md](fw-mah-protocol.md)。不贴 proto 全文。

## 1. 约定

- 玩法专属包 **只 import** `mah_frame/protocol/lml_protocol.proto`，不重定义下列 message
- `mah_frame` **不可改**；框架级新报文须走底座变更
- 阶段重连组装包在 `common_protocol`（1400–1406），不是下表单包
- 行牌动作成对：`MsgXxxC`（C→S）+ `MsgXxxS`（S→C 广播）。②③新增同类动作跟这一对，**不要**再配 `MsgXxxInfo`；轻提示用本表 `MsgNotifyInfo` / `MsgActionNotify`。细则：`fw-mah-proto-short` §1.2

## 2. 行牌主路径 XYID

| XYID | 枚举 | message | 方向 | 语义 |
| --- | --- | --- | --- | --- |
| 769 | `MLXY_START_GAME` | `MsgStartGame` | S→C | 开局 |
| 770 | `MLXY_END_GAME` | `MsgEndGame` | S→C | 结束 |
| 772 | `MLXY_JU_DATA` | `MsgJuData` | S→C | 局数据 |
| 773 | `MLXY_WALL_MAH` | `MsgWallMah` | S→C | 牌墙 |
| 774 | `MLXY_THROW_CHIP` | `MsgThrowChip` | S→C | 骰子 |
| 775 | `MLXY_TAKE_FIRST` | `MsgTakeFirst` | S→C | 发牌 |
| 776 | `MLXY_END_WAIT` | `MsgEndWait` | S↔C | 等待结束 |
| 777 | `MLXY_JOKER` | `MsgJoker` | S→C | 财神 |
| 778 | `MLXY_DRAWN` | `MsgDrawn` | S→C | 流局 |
| 779 | `MLXY_POWER` | `MsgPower` | S→C | 权限+供选 |
| 780 | `MLXY_REPLACE` | `MsgReplace` | S→C | 补花 |
| 781 | `MLXY_TAKE` | `MsgTake` | S→C | 摸牌 |
| 782 | `MLXY_PLAY_C` | `MsgPlayC` | C→S | 出牌请求 |
| 783 | `MLXY_PLAY_S` | `MsgPlayS` | S→C | 出牌广播 |
| 784 | `MLXY_CANCEL` | `MsgCancel` | C→S | 过 |
| 785 | `MLXY_HU_C` | `MsgHuC` | C→S | 胡请求 |
| 787 | `MLXY_HU_EX` | `MsgHuEx` | S→C | 胡结果 |
| 788–789 | `MLXY_CHOW_*` | `MsgChowC/S` | C→S / S→C | 吃 |
| 790–791 | `MLXY_PUNG_*` | `MsgPungC/S` | C→S / S→C | 碰 |
| 792–793 | `MLXY_KONG_*` | `MsgKongC/S` | C→S / S→C | 杠 |
| 795 | `MLXY_PLAY_LMTS` | `MsgPlayLmts` | S→C | 出牌限制 |
| 796 | `MLXY_REPLACE_FIRST` | `MsgReplaceFirst` | S→C | 补花后发牌 |
| 797–798 | `MLXY_WAIT_*` | `MsgWaitC/S` | C→S / S→C | 听 |
| 812 | `MLXY_WAIT_INFOS` | `MsgWaitInfos` | S→C | 听牌提示 |
| 813 | `MLXY_NOTIFY_INFO` | `MsgNotifyInfo` | S→C | 通知 |
| 814 | `MLXY_PLAYER_SCORE` | `MsgPlayerScore` | S→C | 分数 |
| 815 | `MLXY_ACTION_NOTIFY` | `MsgActionNotify` | S→C | 动作通知 |

### 做牌 / 重连辅助

| XYID | message | 方向 | 语义 |
| --- | --- | --- | --- |
| 771 | `MsgRelinkEnter` | S→C | 重连进入 |
| 800 | `MsgFlower` | S→C | 花 |
| 801 | `MsgPlayerMah` | S→C | 玩家牌面 |
| 803 | `MsgOutMah` | S→C | 出牌区 |
| 804 | `MsgTurnData` | S→C | 巡数据 |
| 807–811, 816 | `MsgSpecf*` | 见名 | 做牌 |
| 900 | `MsgRelinkOnIdle` | S→C | 重连空闲 |
| 768 / 901 | `MLXY_FIRST` / `MLXY_LAST` | — | 段界 |

## 3. 关键字段提示

| message | 可承载差异 |
| --- | --- |
| `MsgPower` | 权限位、供选 `combs`、胡牌/倍数/类型 |
| `MsgHuEx` / `MsgHuItem` | 一炮多响、`fan_ids`、胡类型、`WinLost` |
| `MsgPlayLmts` | 可打/禁打手牌列表 |
| `MsgStartGame` | 底分、税、牌墙总数、初始张数、时钟 |
| `MsgDrawn` / `MsgEndGame` | 流局/结束类型与亮牌 |

字段仍不够 → 玩法专属段新增，不改 mah_frame。

## 3.1 常用嵌套类型（①复用）

| 类型 | 用途 | 禁止替代 |
| --- | --- | --- |
| `CombInfo` | 副露/供选组合 | 自建 `XxxMeldInfo` |
| `WinLost` | 单座得失分 | 自建平行 ScoreItem 袋替代骨架 |
| `MsgHuItem` | 胡明细（含 fan_ids） | 自建 FanItem 平行全家桶替代 HuEx |
| `MsgPlayerMah` / `MsgOutMah` | 重连/旁观牌面 | 自建整桌 Notify 替代 |

## 4. 号段

| 包 | 参考段 |
| --- | --- |
| `lml_protocol` | 768 … 901 |
| `common_protocol` | 1280–1536 |
| 玩法专属 | 自选未占用段（如 simple 1936–2136） |
