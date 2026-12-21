# 番型事实（fact-fan）

见对照。

## 1. 对照

- 对照：番型 ID、倍率、贡献类型、计算模式在哪定义、怎么生效。
- 不对照：某玩法该开哪些番、具体倍率。

## 2. 做法

1. **番型 ID**：`zi_frame/define/base_define.h` 的 `HengYangShiHuFanType`：`kHyFanZiMo=1`、`kHyFanHaiDiHu=2`、`kHyFanXiaoHong=3`、`kHyFanYiDianHong=4`、`kHyFanDaHong=5`、`kHyFanHeiHu=6`、`kHyFanTianHu=7`、`kHyFanDiHu=8`、`kHyFanDianPao=9`、`kHyFanPiaoHu=10`、`kHyFanKaHu=11`、`kHyFanYiKuaBian=12`、`kHyFanSanShiHu=13`、`kHyFanPengPengHu`…`kHyFanRedHu`；上界 `kHyFanMingTangCount`。
2. **倍率表**：`BaseConfig::SetFanMult(fan_id, mult)`；`Algorithm::InitFanMultTable(GetFanMultMap(), GetFanCalcMode())`。
3. **启用集合**：`AddEnabledFanId(fan_id)` / `GetEnabledFanIds()`；`Algorithm::InitEnabledFanIds(...)` 在 `GameInit::InitAlgorithm` 装配。
4. **贡献类型** `FanExtraType`：`kFanExtraNone`（参与倍乘）、`AddHuxi`、`CalcHuxi`、`AddTun`、`AddXing`、`AddFan`、`CalcXing`、`AddScore`；`SetFanExtraType` / `InitFanExtraTypes`。
5. **计算模式** `FanCalcMode`：`0` 全加、`1` 全乘、`2` 自摸/炮乘其余加。
6. **结果**：`HuData.fan_items`（`FanItem{fan_id, mult, fan_type}`）、`fan_mult`；`FanItem` 也可在 `card_types.h`。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `HengYangShiHuFanType` | 番型 ID |
| `kHyFanMingTangCount` | 番型上界 |
| `SetFanMult` / `GetFanMult` | 倍率 |
| `FanExtraType` | 贡献类型 |
| `FanCalcMode` | 计算模式 |
| `HuData.fan_items` | 结果 |

## 4. 反例

1. 番型 ID 与倍率表 key 不一致。
2. 不设 `FanExtraType`，默认当倍乘。
3. 只开倍率不 `AddEnabledFanId`。
4. 新番越过 `kHyFanMingTangCount`。

## 5. RC-*

一类：`RC-ZIPAI-FAN-ID`。一类：`RC-ZIPAI-FAN-EXTRA`。
