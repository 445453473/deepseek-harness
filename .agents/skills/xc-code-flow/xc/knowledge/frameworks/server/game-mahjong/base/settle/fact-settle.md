# 结算基线（fact-settle）

见对照。

## 1. 对照

- 对照：结算能发什么、总分怎么封、跨局累计落哪；行中流水袋有没有、是不是局终分项。
- 不对照：Result 环怎么挂、分项公式怎么写。

## 2. 做法

1. **基线能力**：

| 项 | 协议 |
| --- | --- |
| 胡牌即时分 | `MsgHuEx` / `WinLost` / `MsgPlayerScore` |
| 底分×倍数、封顶 | Config `GetBaseScore` / `GetMaxMult`（JSON key 不写死；未冻结则 Init 默认、不 clamp）。没点名禁止在分项里截总分，加总后再截；格子点名的分项才允许写入前单项截（`RC-SETTLE-ASSEMBLE`） |
| 流局 | `MsgDrawn` |
| 当局尾包 | `MsgEndGame`（Result 内；结算袋先于它） |
| 跨局累计 / 大结算 | `ILogic::CalcTotalScore`（房间调）；计数在 Data |

2. 局终附加分项明细：③不具备，走系列那一只局终袋。整场大结算无对外协议，禁止另开袋、禁止塞进局终袋。禁平行 Settle=1008 全家桶；禁 EndGame / 局终袋冒充整场。
3. 即时分走 `WinLost`/`MsgHuEx`；行中要展示原因 → 扩 ① `MsgPlayerScore` / `WinLost` 的 `score_type`。① 能表达就不要另开带号袋；① 装不下（一行一次得失 + 原因仍不够）才在系列加一只，且不得和局终袋抢职责。
4. 局终有一只带号系列袋；即时通道不替代袋。袋必须有 `end_type`，分项行叫 `SettleItem`，禁止对向座四标量（`RC-PROTO-SETTLE-BAG`）。本卡不规定 `OnResult` 里分项方法谁先谁后（`RC-RESULT-ORDER`），先后看需求。禁止因为本卡不规定先后就把 `OnResult` 整段删掉不写。`CalcTotalScore` 是整场，不在局终（`RC-ENDGAME-ROUND`）。
5. 需求包含的流局分项属于局终明细；已入账分项应按协议纳入结算展示。分项类型及字段以已冻结协议与需求为准。
   **硬卡（配置分项全覆盖）**：需求配置的计分项必须有对应结算处理；展示字段、分项公式及结算袋结构按需求和已冻结协议确定，禁止把某一玩法的字段或公式当作框架必选。
   **硬卡**：行中流水是按座 `FlowRecord` 袋。局终分项是 `SettleItem` 袋。两只袋分开写，禁止拿流水袋当局终分项，也禁止拿分项袋当流水。分项 `type` 与流水种类同一套成对 `kLT*`，禁止另开 `SettleItemType`。① 没有 `MsgFlow*`；`MsgPlayerScore` / `WinLost` 只推分，不算流水协议。需求写了行中流水展示 → 系列必须有一只带号流水袋，行字段对齐 `FlowRecord`。协议来源座字段抄已落盘协议（`repeated` 一对多），按人一条可挂多座，禁止一对一标量口径。禁止用流水袋顶局终分项，禁止用分项袋顶流水。全局总分快照若另有袋，也不顶流水袋的来源座 / 逐笔得失，流水袋也不顶它（`RC-PROTO-FLOW-BAG`）。局终袋按需求装当局展示数据（牌面、副露、结果标记、座次得失等）；缺字段扩本袋，禁止另开第二只袋或用 `MsgEndGame` 顶。
6. 冻结轴下不成立的分项必须显式分支（`RC-SETTLE-AXIS`）。
7. **硬卡**：跨局累计禁止在 `BaseData` 发明全家桶，禁止计入 `SetWinLost`。
   **跨局累计**：`mah_frame` **无**通用统计结构，**禁止**在 `BaseData` 发明全家桶。有整场出口 / `CalcTotalScore` 就必须在 Data 立项按座累计，禁止写「本局无跨局字段」交差。按座**一个**累计结构落 Data（字段 = 本系列已冻结的大结算项）。`ResetRound` 保留、`Reset` 清。Result 独立函数累进；`CalcTotalScore` 读出。**禁止**计入 `SetWinLost`。系列两款共用同一套计数 → `common_game`；玩法独有 → 玩法 Data。**不要**按胡/杠/财神各开统计类（除非独立复位或独立下发）。记牌器 `GetCardCounter` 从牌面派生，不另存袋。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `MsgHuEx` / `WinLost` / `score_type` | 即时分；有原因必须带 `score_type`；不算流水协议 |
| 系列流水袋 / `FlowRecord` | 行中流水对外袋；① 没有；行对齐 `FlowRecord`；协议字段抄已落盘；禁止顶局终袋；也不顶全局总分快照 |
| `GetBaseScore` / `GetMaxMult` | 封顶；未冻结不 clamp |
| `MsgEndGame` | 当局尾包；袋先于它 |
| `CalcTotalScore` | 整场大结算；房间调读 Data；无对外消息；禁止当局终袋 |
| `SetWinLost` | 当局总分；禁止塞跨局累计 |

## 4. 反例

1. 平行 Settle=1008 全家桶。
2. EndGame / 局终袋冒充整场大结算，或另开整场袋，或把局终袋削薄 / 嵌进 `EndGame`。
3. 行中原因只推总分、没有 `score_type`；或需求写了行中流水展示却用 `MsgPlayerScore` / `WinLost` / 全局总分快照顶流水袋；或反过来拿流水袋当全局总分推送。
4. 跨局累计计入 `SetWinLost`。
5. 在 `BaseData` 发明统计全家桶，或按胡 / 杠 / 财神各开一个统计类。
6. ① 能表达还另开带号行中计分袋。
7. 需求要求展示的已入账分项在局终明细中缺失。

## 5. RC-*

一类：`RC-PROTO-FLOW-BAG`。
