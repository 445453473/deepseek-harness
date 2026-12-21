# 起胡 / min_fan

见对照。

## 1. 对照

- 对照：起胡门槛读哪个字段；没到门槛在哪拦；墙剩 / 强制胡开不开放宽门槛。
- 不对照：过手巡、总分封顶、番怎么加成；过手 `IsXunLimit*`；`CountFanPoint` 当总分 cap；某张番真假。

## 2. 做法

1. 门槛走 `BaseConfig::SetMinFan` / `GetMinFan`（成员 `min_fan_`）。有没有创房项、JSON key 叫什么，认本局已冻结创房 JSON，禁止写死 key。门槛数字认需求已写数字，禁止写死倍数。
    **硬卡**：创房 JSON 是开/关、口是阈值时：关 `SetMinFan(0)`，开 `SetMinFan(需求已写门槛)`。禁止 `SetMinFan(true)`，禁止把 JSON 的 `1` 当门槛。即使 key 与父类字段同字，仍须本口 `contains` 后按上句映射，禁止当已消费跳过。
2. 算法侧 `MahHuParams.min_fan` / `Algorithm::TestHu` 读的是同一道门槛（调用方填进去）。
3. 发权写在 `HuStep::TestHu`：`current_fan >= GetSvrCfg()->GetMinFan()` 才发权；没到发 `kNIFNotMinFan`。
   **硬卡**：墙剩张数 / 强制胡开关不构成放宽 `GetMinFan()`。没到门槛仍不发权。必须胡 / 窗口只留胡不走本卡。
   **硬卡**：overlay `TestHu` 时编号步骤必须写出 `GetMinFan`。禁止只写类名当门槛已写。
   **硬卡**：写码时蓝图步骤写了 `GetMinFan`，落点代码必须出现该字面，禁止只靠清单类名过门。
4. 别把起胡写进 `CheckHu`（记胡组包）或单个 `IsFanType*`。
5. `Algorithm::CountFanPoint(ftcnts, real_point, max_mult)` 是**番倍钳制**，不是起胡门槛，也不是总分封顶。加成入口是 `Algorithm::TestFan(TFanFuncParams*, TFanCnts&, int64_t&)`。禁止另造 `CalcFanPoint`。
6. `GetMinFan()` 单值表达不了的现算门槛，禁止只 `MakeFanFuncParams` 后直接 `TestFan`。先 `Algorithm::TestHu(&params, sep_types, shungroup, kegroup, is_all_hu_combs, shs)` 拆出 `shs`，再 `CountFan` 取 `ftcnts`，或 `CountFanPoint` 折算。裸 `params` 只能过给 `TestHu`，不能过给 `TestFan`。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `SetMinFan` / `GetMinFan` / `min_fan_` | 唯一门槛；写码蓝图写了 `GetMinFan` 必须出字面 |
| `MahHuParams.min_fan` | 算法侧同一道门槛 |
| `HuStep::TestHu` | 发权：`current_fan >= GetMinFan()` |
| `kNIFNotMinFan` | 没到门槛 |
| `TestFan(TFanFuncParams*, TFanCnts&, int64_t&)` / `CountFanPoint` | 加成 / 番倍钳制，不是起胡；禁止另造 `CalcFanPoint` |
| `MakeFanFuncParams` | 只搬手牌 / 已公开副露；禁止直接喂 `TestFan` |
| `Algorithm::TestHu(params, septypes, shungroup, kegroup, is_all_hu_combs, shs)` | 拆分入口，产出 `shs`；≠ `HuStep::TestHu` |
| `Algorithm::CountFan(params, hucombs, ftcnts, shs)` | 用 `shs` 取最高番位 `ftcnts` |

## 4. 反例

1. `Judge*` 调 `CheckHu` 做起胡。
2. 起胡倍数当展示番旁路乘，不进 `fan_ids`。
3. Config 再声明一个平行 `qi_hu` 字段，不走 `min_fan_`。
4. 用墙剩 / 强制胡开关跳过 `GetMinFan()`。
5. 把 JSON 开/关的 `1` 填进 `SetMinFan` 当门槛，或 `SetMinFan(true)`。
6. overlay `TestHu` 不写 `GetMinFan`；或蓝图写了 `GetMinFan`，代码只落类名。
7. 现算番位拿裸 `MakeFanFuncParams` 直接 `TestFan`。

## 5. RC-*

一类：`RC-MIN-FAN`。一类：`RC-FAN-RAW-PARAMS`（现算番位绕过拆分，直接对裸 `MakeFanFuncParams` 结果调 `TestFan`）。
