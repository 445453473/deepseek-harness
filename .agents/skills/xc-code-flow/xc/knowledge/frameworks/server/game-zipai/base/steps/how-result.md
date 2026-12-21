# 结算与结束步骤（how-result）

见对照。

## 1. 对照

- 对照：局终结算、荒庄扣分、大结算结束条件、写分顺序。
- 不对照：胡牌分项公式。

## 2. 做法

1. `ResultStep::OnResult(end_type)`：汇总本局输赢，生成各座结算 JSON。
2. `GetResultJson(seat)`：输出写分/回放数据；新增字段必须同步。
3. 荒庄：`end_type == kEtDrawn` 时 `ApplyDrawnZhuangPenalty()`，读 `drawn_zhuang_penalty`。
4. 大结算：`CanFinishMatch()`；`result_capping_score > 0` 时累计分触顶结束。
5. 写分：`GameLogic::WriteScore` / `WriteVirtualScore`；`tax` 从赢家收。
6. 结束后 `EndStep::Execute` → `EndGame`；`UpdateContext()` 回写跨局信息。
7. 金币场用 `GoldCommGameResultStep`，虚拟分结算。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `ResultStep::OnResult` | 局终 |
| `GetResultJson` | 结算 JSON |
| `ApplyDrawnZhuangPenalty` | 荒庄 |
| `CanFinishMatch` | 大结算条件 |
| `WriteScore` / `WriteVirtualScore` | 写分 |
| `EndStep` / `EndGame` | 结束 |

## 4. 反例

1. `ResultStep` 重算胡牌分。
2. 荒庄不扣庄家分（配置开启时）。
3. 大结算不判封顶。
4. 结束不 `UpdateContext`。

## 5. RC-*

一类：`RC-ZIPAI-RESULT`。
