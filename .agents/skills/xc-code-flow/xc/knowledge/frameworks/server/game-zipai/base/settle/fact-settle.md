# 结算事实（fact-settle）

见对照。

## 1. 对照

- 对照：一局结算由哪些数据组成、谁写、写到哪里。
- 不对照：某玩法该用什么公式、封顶值。

## 2. 做法

1. **结算数据**：`HuData`（胡息/囤/醒/番/分）、`WinLostItem`（`seat/score/mult/tun/xing/state`）、`ScoreRecord`（宿主大结算）。
2. **分项来源**：
   - 胡牌分：`HuStep::CalcSeatScoreUnit` / `ApplyWinLostSettle`；
   - 局终汇总：`ResultStep::OnResult(end_type)`；
   - 荒庄：`ResultStep::ApplyDrawnZhuangPenalty()`。
3. **写分**：`ResultStep` 生成结算 JSON → `GameLogic::WriteScore(seat, score, tax, ResultKind, data)`；金币场用 `WriteVirtualScore`。
4. **封顶/破产**：`max_mult`、`capping_score`、`result_capping_score`；金币场另有 `GoldCommGameHuStep` 的破产保护与财富封顶（`WinLostState`）。
5. **零和**：普通结算各座分之和为 0；封顶/破产截断产生的差额必须有来源说明。
6. **大结算**：`GameLogic::CalcTotalScore`；跨局累计字段在 `ResetRound` 保留。
7. **结算 JSON**：`ResultStep::GetResultJson(seat)` 必须覆盖新增字段。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `HuData` | 胡牌结算数据 |
| `WinLostItem` | 单座输赢 |
| `ResultStep::OnResult` | 局终汇总 |
| `WriteScore` / `WriteVirtualScore` | 写分 |
| `max_mult` / `capping_score` | 封顶 |
| `WinLostState` | 破产/封顶状态 |

## 4. 反例

1. 结算两套公式。
2. 封顶后不校验零和。
3. 大结算重复累加。
4. 结算 JSON 漏新增字段。

## 5. RC-*

一类：`RC-ZIPAI-SETTLE-SOURCE`。一类：`RC-ZIPAI-SETTLE-CAP`。
