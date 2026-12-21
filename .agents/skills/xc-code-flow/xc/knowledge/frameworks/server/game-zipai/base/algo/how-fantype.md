# 番型判定与胡息（how-fantype）

见对照。

## 1. 对照

- 对照：番型判定依赖哪些胡牌结果、胡息/囤/醒/番倍如何串起来。
- 不对照：某个番的业务定义。

## 2. 做法

1. **顺序**：拆牌 `SepHuHands` → 胡息 `CalcTotalHuxi` / `CalcCombHuxi` → 番型 `BuildFanIds` → 倍率 `CalcFanMultiplier` → 分 `CalcHuPoint`。
2. **胡息**：门子胡息按组合类型算（对子 0、绞 1、顺 3/6、坎 3/6、偎 3/6、提 6/9、跑 9/12，王坎/王提按需求）。
3. **囤**：`tun = max(1, (huxi - tun_base_huxi) / tun_divisor) + tun_base_tun`；`settle_by_huxi=true` 时直接按胡息计分；卡胡/飘胡按配置代入。
4. **醒**：`CalcXingCount(walls, asc, hands, combs, target, ...)`；`enable_double_xing` 与 `continuous_xing_threshold` 控制二次翻醒。
5. **番倍**：`InitFanMultTable` 载入；`FanCalcMode` 决定加/乘/混合。
6. **特殊番**：天胡/地胡/海底胡、小红/一点红/大红/黑胡、飘胡/卡胡、碰碰胡/耍猴/行行息等按 `Huang`/`hong_hei_dian`/`tian_di` 开关与谓词判定。
7. **结果落 `HuData`**：`huxi`、`tun`、`xings`、`red_count`、`fan_items`、`fan_mult`、`point`。
8. **硬卡**：冻结清单只收需求已有独立编号的行，逐字抄冻结表（名称/编号/倍数）；倍率列只认已写数字，缺值不默认补。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `SepHuHands` | 拆牌 |
| `CalcTotalHuxi` / `CalcCombHuxi` | 胡息 |
| `CalcTun` | 囤数 |
| `CalcXingCount` | 醒 |
| `BuildFanIds` | 番型 |
| `CalcFanMultiplier` / `CalcHuPoint` | 倍率/分 |
| `HuData` | 结果 |

## 4. 反例

1. 先算番倍再算胡息。
2. 飘胡/卡胡不代入固定胡息。
3. 醒数只算第一张，忽略双醒阈值。
4. 番倍结果不写回 `HuData`。

## 5. RC-*

一类：`RC-ZIPAI-FANTYPE-ORDER`。一类：`RC-ZIPAI-FANTYPE-XING`。
