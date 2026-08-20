<!--
@xc.asset id: fw-mah-settle
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: settle
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 结算基线（game_simple / mah_frame）

> 底座实际具备的结算相关能力。扩展原则见 [fw-mah-protocol.md](fw-mah-protocol.md) §3。
> 分类链：`SETTLE-` → `spec_settle.md` → 本分册 → `delta-settle`（见 [fw-meta-rule-class-map.md](../meta/fw-meta-rule-class-map.md)）。

## 1. 基线能力（①有）

| 项 | 基线 | 协议 |
| --- | --- | --- |
| 胡牌即时分 | 有 | `MsgHuEx` / `WinLost` / `MsgPlayerScore` |
| 底分 × 倍数、封顶 | 创房 `base_score` / `max_mult` | 无独立包 |
| 流局 | 有 | `MsgDrawn` |
| 当局结束尾包 | 有 | `MsgEndGame`（`ResultStep` 内发；系列结算袋若有则**先于** EndGame） |

## 2. 能力边界

| 项 | 基线 | 做法 |
| --- | --- | --- |
| 局终附加分项明细（杠分流水/鸡豆/承包…） | ③不具备 | 系列 proto 增量或扩展 HuEx/EndGame 旁路 |
| 整场大结算/排行榜包 | ③不具备 | 系列/玩法增量或大厅（勿用 `MsgEndGame` 冒充整场；勿替代胡事件 HuEx） |
| 配置快照下发 | ③ simple 无统一 Config 包 | 系列可增 `MsgGameConfig` |
| 平行 Settle=1008/Final=1009 全家桶 | — | **禁止**替代上表骨架 |

## 3. 弱模型口诀

- 胡牌即时分优先复用 `WinLost` / `MsgHuEx`；`MsgPlayerScore` 只同步分值/总分。
- 行中入账且客户端要展示「为何加减」→ ② 即时流水袋必带 `score_type`（见 `fw-mah-mid-state-short` §4）；**禁止**无类型只推 `MsgPlayerScore`。局终明细仍进唯一结算扩展袋。
- 系列已有 Settle/Config 消息 → 玩法 **禁止**再抄一份 TableInfo/SettleNotify。
- 结算 Step 优先挂框架 `ResultStep` / 系列 BoxResult（见 [fw-mah-class-map.md](fw-mah-class-map.md)）。

## 4. 局终编排（强制 · RC-SETTLE-ASSEMBLE）

> 一类主语是「分项独立 + 总分封顶一次」。分项叫什么由 SPEC 定（HC-G6：禁把玩法专名当规则主语）。

局终分项（胡基础分、杠净额、转移/流水回读、流局附加项…）**独立**算明细，只落 Data。
**禁止**分项内 `AddWinLost`/`SetWinLost`，**禁止**分项各自封顶。

编排：

1. 各分项写入明细袋（可含未入账的即时流水回读）
2. 按座加总成总分
3. `max_mult>0` 时**一次**总分封顶：`min(总分, 底分×max_mult)`
   更稳：先帽**应收**，应付按帽后应收摊（正负各 clamp 不一定守恒）
4. 一次 `SetWinLost`

`TestFan` / `CalcFanPoint(..., max_mult)` = **番倍钳制**，不是总分封顶。
**禁止**先 `SetWinLost` 再分项 `AddWinLost` 顶破 cap。

闸门：**G8** `G8_SETTLE_ITEM_ADDS_WINLOST` / `G8_SETTLE_CAP_THEN_ADD`。

## 5. 轴例外必须显式分支（强制 · RC-SETTLE-AXIS）

> 一类主语是「已冻结的轴 × 结算副作用」。分项叫什么由 SPEC 定（HC-G6：禁把玩法专名当规则主语）。

hld/spec 已冻结的轴（轴 A 多响/单响，轴 B 续打/即终局）若声明某分项在该轴下**不成立**，落地函数必须对该轴做显式分支。
**禁止**把单响/单终局路径写成无条件执行。

- 无该轴声明 → 本条不触发（不脑补例外）。
- 闸门：**G6** `G6_SETTLE_AXIS_NO_BRANCH`（探针/可增补：多响轴下，函数名含转移/转付结构形且体有入账，却无多响/胡座分支）。
