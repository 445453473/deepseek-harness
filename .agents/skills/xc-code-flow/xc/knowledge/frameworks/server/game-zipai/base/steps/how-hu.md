# 胡牌步骤（how-hu）

见对照。

## 1. 对照

- 对照：胡牌来源怎么分、胡牌结果与输赢怎么生成。
- 不对照：番型谓词、结算封顶细节。

## 2. 做法

1. 来源入口：
   - 自摸：`HuStep::JudgeTake(seat)`；
   - 偎/提后摸牌：`JudgeLastTake(seat)`；
   - 点炮：`JudgeDiscard(seat)`；
   - 亮张：`JudgeLiangHu(seat)`；
   - 三提五坎天胡：`JudgeStwkTianHu(seat)`。
2. 判定统一走 `Algorithm::TestHu` / `TestHuDetail` / `BuildHuParams`；不在 `HuStep` 里重写拆牌。
3. 结果：`BuildHuResult` 生成 `HuData` / `TSepHand`；`ApplyHuResult` 写胡序；`CalcWinLost` 算输赢。
4. 单座分：`CalcSeatScoreUnit(seat, mult, state)`，封顶状态写 `WinLostState`。
5. 分配：`ApplyWinLostSettle`；金币场由 `GoldCommGameHuStep::CalcWinLost` 覆盖。
6. 胡后交环：`HuStep → ResultStep`。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `JudgeTake` / `JudgeDiscard` / `JudgeLiangHu` | 来源 |
| `BuildHuParams` / `BuildHuResult` | 构参 / 构结果 |
| `ApplyHuResult` | 写胡牌结果 |
| `CalcWinLost` / `CalcSeatScoreUnit` | 输赢 |
| `ApplyWinLostSettle` | 分配 |
| `GoldCommGameHuStep` | 金币场 |

## 4. 反例

1. `HuStep` 里重写拆牌。
2. 只判自摸，漏点炮/亮张。
3. 胡序用有符号 `-1` 语义。
4. 胡后不交 `ResultStep`。

## 5. RC-*

一类：`RC-ZIPAI-HU-ENTRY`。一类：`RC-ZIPAI-HU-POINT`。
