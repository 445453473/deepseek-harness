# 定庄事实（fact-zhuang）

见对照。

## 1. 对照

- 对照：首局与非首局定庄依据、连庄/换庄触发。
- 不对照：某玩法的庄规则数值。

## 2. 做法

1. `ZhuangStep::JudgeZhuang` 分派：首局 `JudgeFirstZhuang`，后续 `JudgeNextZhuang`。
2. 首局：`first_zhuang_type` = `kFZTRandom` 随机 / `kFZTOwner` 房主；随机用 `Algorithm::RandomInt`。
3. 后续：
   - `zhuang_type=kZtWinBanker`：赢家坐庄；
   - `zhuang_type=kZtTurnBanker`：轮流坐庄；
   - 荒庄：`huang_zhuang_count ≥ huang_zhuang_switch_count` 换庄；
   - 不连庄：`enable_no_lian_zhuang` + `lian_zhuang_max`。
4. 写 `zhuang`、`first_zhuang`、`lian_zhuang`、`last_banker`、`last_end_type`。
5. 剥皮等玩法可在子类重写 `JudgeNextZhuang` 前置处理，再调父类。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `ZhuangStep::JudgeZhuang` | 定庄入口 |
| `JudgeFirstZhuang` / `JudgeNextZhuang` | 首局 / 后续 |
| `first_zhuang_type` | 首局方式 |
| `zhuang_type` | 换庄方式 |
| `lian_zhuang` / `huang_zhuang_count` | 连庄 / 黄庄 |

## 4. 反例

1. 首局也用赢家坐庄。
2. 荒庄不累计次数。
3. 换庄不更新 `last_banker`。
4. 在 Step 里另存一份庄家。

## 5. RC-*

一类：`RC-ZIPAI-ZHUANG`。
