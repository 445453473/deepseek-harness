<!--
@xc.asset id: fw-mah-proto-short
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: proto short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 协议（短卡片）

> 能力全表 / Relink 骨架下限 / 反例见 `fw-mah-proto-full.md`（不进 `domain_cards`）。§ 编号与详版一致。

写/改 `*_protocol.proto` 时强制。总则：①用父类 → ②扩展 → ③最后自建。

## 0. 协议上的 ①②③

| 顺序 | 来源 | 用法 |
| --- | --- | --- |
| ① 用父类 | `lml_protocol` | 开局/发牌/摸打吃碰杠胡/权限/听/重连 → 直接复用 |
| ② 扩展 | 系列 `<series>_protocol.proto` | 框架没有、系列真共享的增量 |
| ③ 自建 | 玩法 `<game>_protocol.proto` | 仅①②都没有；可空 FIRST/LAST |
| 落点旁路 | C++ `*_define.h` | 业务枚举；proto 字段 `int32` |

链：`mah_frame` ← `common_game` ← `<game>_server`。父不依赖子。空壳 ③ 仅 FIRST/LAST：禁 import、禁 `Msg*Stub`。
禁先自建 `Enter/Op/Notify/Hu/Settle=1001~1009` 再空 import 父协议。

## 0.1 能力 → 框架类型

按**能力**查详版全表。任务验收写「符合 proto-short」，禁写死玩法金句。

硬拦摘要：财神→`MsgJoker`；得失分→`WinLost`；胡番→`MsgHuEx`+`MsgHuItem`；副露→`CombInfo`；中态先判 A/B/C/D/E（`fw-mah-mid-state-short`）；Relink **扩不削**（骨架类型下限见 full）；有 Config 或 D 类快照袋 → **已存在的** `TakeFirst`/`Action`/`SubHu`/`PlayEnd` **凡存在必嵌同一只**（禁止只补长阶段；**不**表示③新建阶段复用 TakeFirst 当场景包）；行中要展示原因的分 → ② 即时流水必带 `score_type`（hld §3.2 `kXxx=N`，禁只写见 define.h；冻了该袋须画进 §5.3）；结算一个扩展袋。

**XYID**：普通 `FIRST+1↑` 且 `< relink_begin`；重连从 `relink_begin = floor((LAST-50)/10)*10` 起。禁 Relink 堆段首。闸门 `RELINK_XYID_BAND`。

有财神：Action/SubHu/PlayEnd Relink 须嵌完整 `MsgJoker`（禁只靠 `joker_mah` 标量）。

arch 落盘前自检 1–9 见 full §0.1。

## 1. 格式硬要求

### 1.0 注释

文件头说明职责；每个 message/enum 上一行 `//`；每个业务字段有中文短注；XYID 项旁注方向。无注释不得 mark_phase。

### 1.1 其余格式

`syntax=proto3`；package=文件 stem。XYID 只在 `.proto`，业务 ID ∈ `(FIRST, LAST)`，禁复用 common `1400–1406`。对外消息带 `MSGID`。有 payload 才 import 父协议。改 proto 走生成脚本。段须已 `id_registry` 登记；作者态在 design-arch。

玩法空壳 XYID（对照 `simple_protocol`）：`NONE=0` **无** protobuf3 旁注；`FIRST`/`LAST` 旁注「起始/结束标记，不实际发送」。禁套用系列枚举注释。闸门 `PLAY_SHELL_XYID_STYLE`。

### 1.2 ②③ 新增动作命名（不改①、不改已冻结名）

只约束**同一动词的请求+主结果**成对新增。①已有名与已落盘消息一律不动。

| 后缀 | 方向 | 何时用 |
| --- | --- | --- |
| `MsgXxxC` | C→S | 客户端请求 |
| `MsgXxxS` | S→C | 该动作主结果。①里 S **已是全桌广播**（`MsgPlayC`/`MsgPlayS`），不要再配第三条 |
| 通知 | S→C | **可选**。仅当与 S 的 payload 不同才拆；轻提示优先① `MsgNotifyInfo` / `MsgActionNotify` |

禁止：每个 C/S 配一条新 `MsgXxxInfo` XYID；用 Info 给开局/配置/重连/结算/嵌套袋（`CombInfo`）起名；阶段三跳（Recommend/Submit/Result）硬套 C/S/Info。XYID 旁注仍写 `C→S`/`S→C`（§1.0）。

## 2. 反例

平行全家桶 / 空 import / Stub 占位 / 削薄 Relink / 每态一条③ Notify / 每个动作强制三件套 C/S/Info / 任务卡写死 Msg 名：见 full §2。标准：本短卡 + `fw-mah-protocol-lml.md` / `fw-mah-protocol.md`。
