# 结算装配（how-assemble）

见对照。

## 1. 对照

- 对照：新增结算项/支付关系时，在哪算、谁来付、怎么写分。
- 不对照：具体分值、客户端结算界面。

## 2. 做法

1. **判定归属**：胡牌分项 → `HuStep`；局终汇总 → `ResultStep`；荒庄 → `ApplyDrawnZhuangPenalty`。
2. **支付关系写清**：谁付、谁收、自摸/点炮、一炮多响、包付、赢家不扣（`enable_winner_no_deduct`）。
3. **封顶顺序**：先算原始分 → 番倍封顶 → 单轮封顶 → 大结算封顶 → 破产/财富封顶（金币场）。
4. **零和校验**：普通结算求和为 0；截断差额写明来源。
5. **跨局**：`ResetRound` 不清累计；`Reset` 才清。
6. **写分**：统一走 `GameLogic::WriteScore` / `WriteVirtualScore`；Step 不直接调宿主。
7. **JSON/回放**：新增字段同步 `GetResultJson` 与 `MsgResultHu`。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `HuStep::ApplyHuResult` / `ApplyWinLostSettle` | 胡牌分项 |
| `ResultStep::OnResult` | 局终 |
| `ApplyDrawnZhuangPenalty` | 荒庄 |
| `GoldCommGameHuStep::CalcWinLost` | 金币场结算 |
| `WriteScore` / `WriteVirtualScore` | 写分 |
| `WinLostState` | 截断状态 |

## 4. 反例

1. 一炮多响只给一家算。
2. 封顶把加分项也截断但需求未写。
3. 金币场不走破产保护。
4. 跨局字段在 `ResetRound` 清零。

## 5. RC-*

一类：`RC-ZIPAI-SETTLE-PAY`。一类：`RC-ZIPAI-SETTLE-ZERO`。
