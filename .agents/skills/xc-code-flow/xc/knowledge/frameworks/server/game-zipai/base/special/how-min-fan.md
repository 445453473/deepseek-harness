# 起胡 / 门子下限（how-min-fan）

见对照。

## 1. 对照

- 对照：起胡息、门子数、毛胡/卡胡如何限制“能不能胡”。
- 不对照：番型倍率、结算公式。

## 2. 做法

1. 构造 `Algorithm::HuParams` 时传入：`qi_hu`、`qi_hu_alt`、`qi_hu_menzi`、`enable_maohu`、`enable_ka_hu`、`ka_hu_qi_huxi`、`qi_hu`（起胡基准）、`tun_*`。
2. 判定顺序：拆牌成功 → 门子数 ≥ `qi_hu_menzi` → 胡息 ≥ 起胡（毛胡允许 0）→ 其他限制（提偎后禁胡等）。
3. `qi_hu_alt > 0` 时：胡息在 `[alt, qi_hu)` 之间，需要自摸或番型 > 1 才可胡。
4. 毛胡：`enable_maohu=true` 时 `min_huxi=0`；飘胡按 `maohu_huxi` 代入。
5. 卡胡：`enable_ka_hu=true` 且 `huxi ≤ ka_hu_qi_huxi` 时按固定息算囤/分。
6. 阈值来源只读 `GetSvrCfg()`，不在 Step/HuStep 里写常量。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `HuParams.qi_hu` / `qi_hu_alt` / `qi_hu_menzi` | 起胡条件 |
| `enable_maohu` / `maohu_huxi` | 毛胡 |
| `enable_ka_hu` / `ka_hu_qi_huxi` | 卡胡 |
| `CheckHuLimits` | 统一限制入口 |
| `CountMenzi` | 门子数 |

## 4. 反例

1. Step 里写死 `min_huxi=10`。
2. 只判胡息不判门子。
3. 毛胡仍要求起胡息。
4. 卡胡改胡息原值（应只影响算分）。

## 5. RC-*

一类：`RC-ZIPAI-MIN-FAN`。
