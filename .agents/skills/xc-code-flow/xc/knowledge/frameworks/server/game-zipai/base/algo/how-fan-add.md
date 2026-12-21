# 新增番型（how-fan-add）

见对照。

## 1. 对照

- 对照：新增一个番型时，ID、谓词、倍率、开关、结算影响怎么落地。
- 不对照：番型的业务定义、结算公式细节。

## 2. 做法

1. **ID**：追加到 `HengYangShiHuFanType` 的 `kHyFanMingTangCount` 之前，不复用旧值。
2. **谓词**：在 `Algorithm::BuildFanIds` / `EvalHuFanMult` 或玩法 `GameAlgorithm` 中判定；输入只用 `hands`、`target`、`params`、`hu_data`。
3. **倍率**：`ServerConfig::InitConfigByBox/Gold` 里 `SetFanMult(id, mult)`；需要加囤/加胡息/加醒时 `SetFanExtraType(id, FanExtraType)`。
4. **开关**：配置字段（如 `enable_xxx`）+ `GameInit::InitAlgorithm` 的 `AddEnabledFanId`。
5. **互斥**：在 `BuildFanIds` 内先判互斥，再追加；不要靠结算阶段过滤。
6. **结算**：`CalcFanMultiplier` / `CalcHuPoint` 读取 `fan_items`；不要在 Step 里另算。
7. **测试**：至少覆盖命中、不命中、互斥、封顶、倍率模式 0/1/2。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `HengYangShiHuFanType` | 番型 ID |
| `BuildFanIds` / `EvalHuFanMult` | 谓词入口 |
| `SetFanMult` / `SetFanExtraType` | 倍率/贡献 |
| `AddEnabledFanId` | 开关 |
| `CalcFanMultiplier` | 倍率计算 |

## 4. 反例

1. 只在客户端展示番名，服务端不判。
2. 互斥靠后置过滤。
3. 番倍不封顶。
4. 新番不写测试。

## 5. RC-*

一类：`RC-ZIPAI-FAN-PREDICATE`。一类：`RC-ZIPAI-FAN-EXCLUSIVE`。
