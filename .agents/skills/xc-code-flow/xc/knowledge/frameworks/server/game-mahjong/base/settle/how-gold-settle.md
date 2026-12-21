# 金币场结算与虚拟分

见对照。

## 1. 对照

- 对照：金币场结算与好友房的差异、虚拟分怎么入账、viewer 视角底分 / 台费、封顶与破产。
- 不对照：番型公式；好友房 `WriteScore`；房间税费配置。

## 2. 做法

1. 金币场用 `GoldResult` 覆盖 `CommonGameResult`，只改结算差异；分项仍由 common 的 `CheckXxx` 产出。
2. 封顶入口 `ApplyWinLostCap` 在金币场改为 `ApplyGoldWinLostCap`：**逐 viewer** 用自己的底分重折理论分，折入 `max_mult`，再按“余额 − 台费”截实际最大赢 / 输。
3. 整桌守恒：按 `Y1 == S1` / `Y1 < S1` / `Y1 > S1` 三情况做单侧多轮比例分摊；禁止只改单人分数。
4. 每个 viewer 写一份 `VirtualScore(viewer)`，真实入账取**对角线** `GetVirtualScores(seat).GetWinLostItem(seat)`；其他座分数只作展示快照。
5. 写分口用 `WriteVirtualScore(seat, score, tax, result, result_json, virtual_scores, is_normal_end)`；好友房才用 `WriteScore`。
6. `GetResultJson` 输出 `seat` / `hu_type` / `base` / `score` / `isbanker` / `scoreresult` / `liang`；`scoreresult` 按封顶 / 破产状态取值。
7. `is_normal_end` 只在正常结束为真；破产 / 被动结束按金币场规则传 false。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `GoldResult` / `ApplyGoldWinLostCap` | 金币场结算覆盖与 viewer 分摊 |
| `WriteVirtualScore` | 金币场入账唯一出口 |
| `GetVirtualScores(seat)` / `GetWinLostItem` / `GetTax` | 虚拟分、输赢项、台费 |
| `ApplyWinLostCap` | 封顶入口，金币场转调 Gold 版本 |
| `GetResultJson` | 金币场结算明细 JSON |

## 4. 反例

1. 金币场仍调 `WriteScore`，或好友房调 `WriteVirtualScore`。
2. 所有 viewer 共用一份底分 / 台费，未按 viewer 各算。
3. 只改赢家或只改输家，整桌不守恒。
4. 把 `VirtualScore` 的展示快照当真实入账。

## 5. 纪律

- 金币场结算只覆盖 `GoldResult`，不改 common 分项（`RC-GOLD-SETTLE`）。
- 金币入账只走 `WriteVirtualScore`，真实分取对角线（`RC-GOLD-VIRTUAL`）。
- 封顶 / 破产按 viewer 计算且整桌守恒（`RC-GOLD-CAP`）。
