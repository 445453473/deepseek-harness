<!--
@xc.asset id: fw-mah-protocol
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: protocol
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 协议基线（lml + common_protocol + 玩法专属段）

> mah_frame / game_simple 协议分层与整局消息映射。
> lml 明细：[fw-mah-protocol-lml.md](fw-mah-protocol-lml.md)。类落点：[fw-mah-class-map.md](fw-mah-class-map.md)。
> **弱模型**：先读本文件 §1–§3 + lml 清单；不要通读工程 proto 全文。

## 1. 分层

| 层 | package / 文件 | 号段（参考） | 约定 |
| --- | --- | --- | --- |
| 框架摸打碰杠胡 | `lml_protocol`（mah_frame） | 768–901 | 只 import，不重定义、不另造同义 XYID |
| 阶段重连组装 | `common_protocol`（game_simple / 系列可仿） | 1280–1536 | 重连快照，非行牌主路径 |
| 系列增量 | `<series>_protocol` | 登记段 | 框架没有的真共享消息 |
| 玩法专属 | `{playKey}_protocol` | 如 simple：1936–2136 | **仅**基线+系列无法承载的增量；可空 |

`simple_protocol` 形态（玩法侧常为空 FIRST/LAST；**空壳不 import**）：

```proto
syntax = "proto3";
package {playKey}_protocol;

// {playKey} 玩法协议说明
enum {PLAYKEY}_XYID {
    {PLAYKEY}_NONE  = 0;
    {PLAYKEY}_FIRST = {专属段起始};  // 起始标记，不实际发送
    // 仅本玩法新增 …
    {PLAYKEY}_LAST  = {专属段结束};  // 结束标记，不实际发送
}
```

标准摸打碰杠胡全部走 lml；对照 `dtgmj_protocol` / `simple_protocol` 可空。
**禁止**把系列公共枚举注释（`未知协议（protobuf3…）` / `系列协议起始ID`）套到玩法空壳。有独有袋时再 import 系列（必要时嵌 `lml_protocol.*`）。

---

## 2. 整局流程 × 基线协议

方向：`S→C` / `C→S` / `S↔C`。`lml` = `lml_protocol`，`common` = `common_protocol`。

### 2.1 开局 → 发牌

| 流程节点 | 协议 | XYID | 方向 | 说明 |
| --- | --- | --- | --- | --- |
| 开局 / 座位 / 底分税 | `lml.MsgStartGame` | 769 | S→C | seat、wall_all、first_count、base_score、tax、clock… |
| 局数据 | `lml.MsgJuData` | 772 | S→C | |
| 牌墙 | `lml.MsgWallMah` | 773 | S→C | |
| 骰子 | `lml.MsgThrowChip` | 774 | S→C | |
| 发牌 | `lml.MsgTakeFirst` | 775 | S→C | |
| 等待结束 | `lml.MsgEndWait` | 776 | S↔C | |
| 财神 / 癞子 | `lml.MsgJoker` | 777 | S→C | 无癞子可不发 |
| 补花后补发 | `MsgReplace` / `MsgReplaceFirst` | 780 / 796 | S→C | 有花牌时 |

### 2.2 做牌（若启用）

| 流程节点 | 协议 | XYID | 方向 |
| --- | --- | --- | --- |
| 做牌权限 / 数据 | `MsgSpecfPower` / `MsgSpecfData` | 807 / 808 | S→C |
| 做手牌 / 抓 / 财神 / 墙 | `MsgSpecfHand/Take/Joker/Wall` | 809–811, 816 | C→S |

### 2.3 行牌循环

| 流程节点 | 协议 | XYID | 方向 | 说明 |
| --- | --- | --- | --- | --- |
| 可操作权限 | `lml.MsgPower` | 779 | S→C | power + combs |
| 摸牌 | `lml.MsgTake` | 781 | S→C | |
| 出牌 | `MsgPlayC` + `MsgPlayS` | 782 / 783 | C→S / S→C | |
| 过 | `lml.MsgCancel` | 784 | C→S | |
| 吃 | `MsgChowC` + `MsgChowS` | 788 / 789 | C→S / S→C | 禁吃则不发权限 |
| 碰 | `MsgPungC` + `MsgPungS` | 790 / 791 | C→S / S→C | |
| 杠 | `MsgKongC` + `MsgKongS` | 792 / 793 | C→S / S→C | |
| 胡请求 | `lml.MsgHuC` | 785 | C→S | |
| 胡结果 | `lml.MsgHuEx` | 787 | S→C | `fan_ids` / 一炮多响 |
| 听 | `MsgWaitC` + `MsgWaitS` | 797 / 798 | C→S / S→C | |
| 听牌提示 | `lml.MsgWaitInfos` | 812 | S→C | |
| 出牌限制 | `lml.MsgPlayLmts` | 795 | S→C | |
| 动作通知 / 分数 | `MsgActionNotify` / `MsgPlayerScore` | 815 / 814 | S→C | |
| 通用通知 | `lml.MsgNotifyInfo` | 813 | S→C | |

### 2.4 流局 / 局终

| 流程节点 | 协议 | XYID | 方向 |
| --- | --- | --- | --- |
| 流局 | `lml.MsgDrawn` | 778 | S→C |
| 结束游戏 | `lml.MsgEndGame` | 770 | S→C |
| 实时分 | `MsgHuEx` / `MsgPlayerScore` | 787 / 814 | S→C |

### 2.5 重连

| 流程节点 | 协议 | XYID | 方向 |
| --- | --- | --- | --- |
| 重连进入 / 空闲 | `MsgRelinkEnter` / `MsgRelinkOnIdle` | 771 / 900 | S→C |
| 阶段重连组装 | `common.MsgRelinkOn*` | 1400–1406 | S→C |

旁观/重连牌面：`MsgPlayerMah` / `MsgOutMah` / `MsgTurnData` / `MsgFlower`（801/803/804/800）。

---

## 3. 扩展原则（①→②→③）

**判定顺序（强制）**：① `lml_protocol` 复用 → ② 系列 proto 扩展 → ③ 玩法专属新增；业务枚举进 `*_define.h`。

| 判定 | 动作 |
| --- | --- |
| 同义摸打碰杠胡/权限/开局/重连 | **①复用** §2 表，不在专属段重造 |
| 仅缺字段且有 reserved/可追加位 | **②扩展** 系列或 common，禁止两处重复 |
| 基线状态机没有的阶段/结构 | **③新增** 专属 XYID |
| 创房规则开关 | 走创房 JSON（[fw-mah-config.md](fw-mah-config.md)），不为开关造行牌 XYID |

**禁止**：

- 平行全家桶 Enter/Ready/Start/Deal/Op/Notify/Hu/Settle=1001~1009
- 业务枚举大表进 `.proto`
- 系列 Config/Settle 与玩法 TableInfo/SettleNotify 双份袋
- 空 import（import 了 lml 却 0 处 `lml_protocol.*`）

### 3.1 能力 → 框架类型（蒸馏）

写协议按**能力**查表；任务验收写「符合 `fw-mah-proto-short`」。细则短卡：[cards/fw-mah-proto-short.md](mahs/fw-mah-proto-short.md)。

| 能力 | ① 必须复用（lml） | ② 系列可增量 | ③ 禁止平行自建 |
| --- | --- | --- | --- |
| 开局/底分骨架 | `MsgStartGame` | 创房开关快照 → `MsgGameConfig` | 自建 Enter/Start 全家桶 |
| 财神 / 癞子揭晓 | `MsgJoker` / `MLXY_JOKER` | —（模式枚举进 define.h） | `MsgCaiShenUnveil*` |
| 摸打吃碰杠过听权限 | 对应 `MLXY_*` Msg | — | 平行 Op/Notify 号段 |
| 胡结果 / 番 id | `MsgHuEx` + `MsgHuItem` | 结算袋仅补框架没有的字段 | 用 `FanItem` 袋替代 HuEx |
| 单座得失分 | `WinLost` | — | 自建 `ScoreItem{seat,score}` |
| 流局 | `MsgDrawn` | — | 仅用 bool 假装流局全家桶 |
| 副露 / 供选 | `CombInfo` | — | `XxxMeldInfo` / `XxxOpInfo` |

---

## 4. 玩法专属 proto 写法

1. 顶层 `enum {PLAYKEY}_XYID`，注释含中文名与方向
2. 每个可收发 message 内嵌 `enum MSGID { NONE = 0; ID = <与 XYID 同值>; }`
3. 字段：proto3 + tag + 语义注释；跨包类型写全限定名
4. 号段不与 `lml`（768–901）/ `common`（1280–1536）冲突
5. 不得在专属段分配与 §2 表同义的摸打碰杠胡消息

---

## 5. common_protocol 重连清单（1280–1536）

> 行牌过程在 lml；此处为阶段重连快照。全文见工程
> `game_simple/common_game/protocol/common_protocol.proto`（或系列仿制，如 gzmj）。

| 枚举 | 值 | message | 说明 |
| --- | --- | --- | --- |
| `COMMON_FIRST` | 1280 | — | 段起始 |
| `COMMON_RELINK_GAME_IDLE` | 1400 | `MsgRelinkOnGameIdle` | 重连空闲 |
| `COMMON_RELINK_ON_START` | 1401 | `MsgRelinkOnStart` | 重连开始 |
| `COMMON_RELINK_ON_SPECF` | 1402 | `MsgRelinkOnSpecf` | 重连做牌 |
| `COMMON_RELINK_ON_TAKEFIRST` | 1403 | `MsgRelinkOnTakeFirst` | 重连发牌 |
| `COMMON_RELINK_ON_ACTION` | 1404 | `MsgRelinkOnAction` | 重连行牌 |
| `COMMON_RELINK_ON_SUB_HU` | 1405 | `MsgRelinkOnSubHu` | 重连胡牌 |
| `COMMON_RELINK_PLAY_END` | 1406 | `MsgRelinkOnPlayEnd` | 重连打牌结束 |
| `COMMON_LAST` | 1536 | — | 段结束 |

字段多为嵌套 `lml_protocol.Msg*`；reserved 位：解 reserved 扩展，或走专属 proto，二者择一。

---

## 6. simple / 玩法专属段示例

| 枚举 | 值 | 说明 |
| --- | --- | --- |
| `SIMPLE_FIRST` | 1936 | 起始标记，不实际发送 |
| `SIMPLE_LAST` | 2136 | 结束标记，不实际发送 |

新玩法自选未占用号段，仅分配基线没有的消息。
