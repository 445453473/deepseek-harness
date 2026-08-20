<!--
@xc.asset id: fw-mah-mid-state-short
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: mid state short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 行牌中态 / 事件下发（短卡片）

写/改概要设计协议与 hld §1/§3 时强制。
总则同 `fw-mah-proto-short`：①用父类 → ②系列增量 → ③最后自建。
本卡蒸馏：**功能点何时要协议、要哪一类协议**；禁止默认「一袋塞满所有中态」。

## 0. 先分类，再选型（强制决策树）

对每个玩法功能点，先判**客户端到底需要什么**，再选通道：

| 类型 | 客户端需要 | 协议选型 | 服务端仍要做 |
| --- | --- | --- | --- |
| **A. 结果标记** | 只要局终结果（座位列表/附加分），行牌中不展示进度 | **不下发中态袋**；结果进**唯一结算扩展袋**模块/`extra_items`；可选弱提示见 B | 内部计数/标记照记 |
| **B. 轻提示事件** | 只要「谁触发了什么」飘字/音效，无结构化进度 | ① `MsgNotifyInfo`（仅 `flag`+`seat`）或 `MsgActionNotify`；**可全桌广播**（发送 API，不是字段限制）；发送侧遵循 `fw-mah-context-short` §7（统一出口优先） | flag 枚举进 `*_define.h` |
| **C. 全局规则态** | 全桌要立刻知道规则切换（如某规则态下禁吃碰） | 优先①：`MsgPlayS`/`MsgPower`/`MsgPlayLmts`；需要显式全局提示 → **B 全桌 Notify**（档位可编码进 `flag`） | 裁判裁剪 + Lmts |
| **D. 行牌 UI 进度** | 行牌中必须显示且**无法**从①牌面/出牌区推出 | ② **至多一个**中态快照袋（字段/子 message 分组）；禁止每功能一条③ `*Notify` XYID | 与 Relink 同一模型 |
| **E. 按座隐私限制** | 只影响本座可出牌/供选 | ① `MsgPower` / `MsgPlayLmts`（**单播**正常） | — |

**默认落点**：多数「过程进度、仅局终展示的结果」属 **A**；轻提示属 **B**；规则切换属 **C**；必须行牌中显示且无法从牌面推出的进度属 **D**；按座可出集合属 **E**。
具体功能点以需求/hld 标注的 A–E 为准，**禁止**用某一玩法特征集当默认中态袋字段清单。
**禁止**未经分类就把多个功能点塞进一个必选 `MsgGameState`。

## 1. `MsgNotifyInfo` 边界（看清定义）

```text
MsgNotifyInfo { uint32 flag; int32 seat; }   // seat = 操作/相关座位，不是「只发给谁」
```

- **能做**：轻提示；`flag` 区分事件（含档位枚举）；`Send*All` 即全桌通知
- **不能做**：摊计数表、跟庄进度、多人座位数组、复杂 payload
- **禁止**：误以为「有 seat 字段 = 只能单播」；也禁止用它替代结算结果袋

`MsgActionNotify` 同理（`seat` + `act_flag`），只做轻量动作提示。

## 2. 中态快照袋（仅类型 D）

仅当存在至少一个 **D** 类字段时，才允许系列侧定义**一个**快照袋（**标准名 `MsgGameState`**；禁止另起 `MsgMidState` 等同义袋）：

1. 袋 = **同步通道**，不是「把无关功能缝一条业务协议」
2. 字段只放 D 类；A/B/C/E **不要**为了凑数进袋
3. 可读性用**袋内子 message** 分组，不拆多个平行 XYID
4. 实时：变化时广播该袋（或只填变化字段）；重连：Relink **追加嵌套同一袋**
5. 若全玩法无 D 类 → **允许没有**中态袋；Relink 不强制嵌空 state
6. **不是阶段场景**：有独立 Recommend/Submit/Result（或等价固定交互）的阶段，重连走该阶段自己的 `MsgRelinkOn*`。D 类只承载**离开该阶段后仍挂在桌上、且无法从①牌面推出**的残留规则态。**禁止**用中态袋表示「当前正在某固定阶段」或把进行中进度塞进 `MsgRelinkOnTakeFirst` 交差

## 3. 重连还原（强制）

Relink **先保留** `common_protocol.MsgRelinkOn*` 的 lml 骨架（见 `fw-mah-proto-short`），再按需追加 Config /（仅有 D 时）state。

| 要还原的能力 | 主要靠什么 | 不要误以为 |
| --- | --- | --- |
| 可出牌限制 / 抓打 | 骨架内 `MsgPlayLmts` + `MsgPower` | — |
| 桌上出牌史 → 规则态 UI（如某牌打出后的全局规则态） | 骨架内 **`repeated MsgOutMah`**（及牌面）+ 服务端重算 Power/Lmts | **只靠 PlayLmts** 不够表达「全桌规则态」UI |
| 创房开关 | Relink 嵌 `MsgGameConfig`（有 Config 则必嵌） | 假定客户端仍持有开局包 |
| **财神 / 癞子揭晓后** | Relink **嵌 `lml_protocol.MsgJoker`**（读 BaseData Open/Jokers）；D 类中态仅补父类表达不了的 UI | **只**靠中态标量代替 MsgJoker；或 Data 平行标量当真相源却 Relink 不嵌 MsgJoker |
| A 类标记（摊/跟庄进度等） | **一般不进 Relink 中态**；局终结果在结算袋 | 为 A 类单独造 Relink 字段 |
| D 类 UI 进度 | Relink 嵌同一快照袋 | 削薄骨架只留 state |
| 固定阶段交互（Recommend/Submit/Result） | 该阶段自己的 `MsgRelinkOn*` + 一次 `SendScene` | 塞进 D 类中态或委托 `MsgRelinkOnTakeFirst` |

## 4. 与结算袋的分工

| 内容 | 落点 |
| --- | --- |
| 番 / 得失分骨架 | ① `MsgHuEx` / `WinLost` |
| 承包座位、跟庄片分、附加分项等**局终结果** | **一个**结算扩展 Msg 的模块 / `extra_items`（可带座位） |
| 行牌中 A 类过程 | 默认不广播；禁止平行 `MsgTanNotify` / `MsgChengBaoNotify` 替代结算结果 |
| **行中即时分**（开杠/中途附加分等，客户端要知道**为什么**加减） | ① `MsgPlayerScore` **只同步分值/总分，无原因字段**。要展示原因 → ② **一条**即时流水袋，必带 `score_type`（枚举进 `*_define.h`）+ 各座 delta；可同时发 `MsgPlayerScore` 刷新总分。胡分仍走 `MsgHuEx`。局终明细仍进结算袋 |

**禁止**：无 `score_type` 只丢 `MsgPlayerScore` 充当开杠/转移/附加分的解释；用即时流水替代 `MsgHuEx`；为每种分再造一条③ `*Notify` XYID；把结算袋当行中唯一通道（弹窗只发一次）。

## 5. 硬自检（arch 落盘前）

1. 每个中态功能点已标 A/B/C/D/E，并写进 hld §1 一行说明（通道选型）
2. 无「每功能一条③ `*Notify` XYID」
3. 未把纯 A 类字段塞进必选中态袋
4. 用了 `MsgNotifyInfo` 的，payload 不超过 `flag`+`seat`（档位用 flag 枚举）
5. Context 发包增量遵守 `fw-mah-context-short` §7：统一出口优先；空转发不算②；状态先落 Data 再调已有下发
6. 有 D 类才有中态袋；Relink 骨架含 OutMah/Power/PlayLmts，不削薄；有 Config 或 D 类快照袋时，**已存在的** `MsgRelinkOnTakeFirst` / `Action` / `SubHu` / `PlayEnd` **凡存在就嵌同一只**（禁止只补长阶段）。此条只约束框架已有 Relink 袋，**不**表示③新建阶段可以复用 TakeFirst 当场景包
7. A 类局终结果只出现在唯一结算扩展袋；行中要展示原因的分走带 `score_type` 的即时流水，不另起平行 Settle/Notify 主袋
8. §3 时序：C 类先动作广播（如 `MsgPlayS`），再可选 Notify / Power / Lmts；勿画「只发 Notify 不发动作」
9. 行中即时分若下发，hld/proto 须有 `score_type`：**§3.2 写 `kXxx=N`**（禁止只写见 `*_define.h`）；该袋进 §4.1 后 §5.3 mermaid 必须画出

## 6. 反例

- 默认生成塞满过程字段的 `MsgGameState`，却无任何 D 类 UI 需求
- 行牌广播状态袋，结算又平行再造一套结果 Notify 主袋
- 行中加减分只发无类型的 `MsgPlayerScore`，客户端无法区分原因
- 有 Config/D 类却只给 `MsgRelinkOnAction` 嵌 state，SubHu/PlayEnd 不嵌
- 把进行中的固定阶段（独立 Recommend/Submit/Result）进度塞进 D 类中态，或委托 `MsgRelinkOnTakeFirst` 当该阶段场景包
- 指望 `MsgNotifyInfo` 带结构化进度表
- 重连只补 `MsgPlayLmts`，不补 OutMah，却要求还原桌上规则态 UI
- 为每个中态功能各造 `MsgXxxNotify` XYID（闸门见 `fw-mah-proto-short` / mid-state）
- 仅为语义命名拆同构 Context `Send*`，或把空转发父类标成②（违反 `fw-mah-context-short` §7）

标准：本卡 + `fw-mah-proto-short` + `fw-mah-protocol-lml.md`。
