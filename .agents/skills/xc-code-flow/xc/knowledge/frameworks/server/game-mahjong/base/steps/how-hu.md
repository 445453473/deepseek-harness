# 胡权分层

见对照。

## 1. 对照

- 对照：`TestHu` 和 `CheckHu` 谁干什么；需求写了缺门不胡时，看墙还是看本座；已结束不再胡落 `TestHu`+`GetHuIdx` 还是另造标记；胡后应付 override 哪条虚函数；这一响的分什么时候入账；`GetHuFancnts` 出参还是返回值；`Judge*` 只转 `TestHu` 要删；不可过 / 只留胡 / 必须胡的「必须」不进 `TestHu`。
- 不对照：`OnResult` 排序；局终封顶；各非胡动作怎么 `Judge`；`IsFanType*` 怎么写真假；`HuChooseStep` 怎么写。

## 2. 做法

### 资格和记胡

1. `TestHu` 和 `CheckHu` 是两只口，禁止互相顶。发权（`Judge*` 调它）用 `TestHu`：能不能胡，比如花色还不满足、起胡、`min_fan`、过手。已胡能不能再胡看需求。Execute 里记胡用 `CheckHu`：记胡座、组 `MsgHuEx`；override 只为工厂或组包。禁止发权改调 `CheckHu`，禁止把资格写进 `CheckHu`。
   **硬卡**：看这句话在说什么，禁止只认字面「已胡不能再胡」。需求写了胡后退出本局 / 已结束不再参与行牌 / 胡者退出剩余继续 → 本口只 overlay `TestHu`：读 `GetHuIdx(seat)`，已胡（`idx != 0 && idx != 255`）false。禁止另造已胡标记。碰杠 / 出不走本口：`PungStep::Judge` / `*KongStep::Judge` / `JudgeJustPlay` 不调 `TestHu`；`JudgeSelf` / `JudgeDiscard` / `JudgeRobKong` 只转 `TestHu` 不是碰杠入口。可胡未胡的过手不是已结束，走已有过手口，禁止用 `GetHuIdx` 顶。没写退出、也没写不能再胡 → 禁止当惯例补上。按座读状态一律传 `seat` 实参，禁止字面 `0`；父类本次 `TestHu` 已算出的番点直接复用，禁止在 overlay 里再跑 `TestFan` / `CountFan`（`RC-API-HUIDX`）。
   **硬卡**：不可过、窗口只留胡、必须胡的「必须」不写进 `TestHu`。墙剩 / 强制胡开关不放宽 `GetMinFan()`，也不是资格条件：禁止在 `TestHu` 用总张减起手或「摸到第 N 张」。玩法的番数门槛、倍率与限制条件按需求确定。
2. 别把胡资格塞进 `CheckHu`，再让 `Judge*` 改调它。别让 `Judge*` 改调 `CheckHu`。
3. 别合成一条 `HuStep::Judge`。父类三条 `Judge*` 已齐且只差资格 → 只 overlay `TestHu`，禁止再写 `JudgeSelf` / `JudgeDiscard` / `JudgeRobKong`。
   **硬卡**：`JudgeSelf` / `JudgeDiscard` / `JudgeRobKong` 只转 `TestHu`，或只再查父类已查的 `IsDiscard` / `IsRobKong` → 空 overlay，删（`RC-INHERIT-P123`）。
   **硬卡**：点炮 / 抢杠口的 `seat` 是放炮者 / 杠者，父类已扫其他座 `TestHu`。子类对这个 `seat` 再 `TestHu` = 测错人。
4. 系列扩了 `*FanFuncParams`：发权必须 ② override `TestHu`（工厂进 `TestHu`）。`CheckHu` 可以不改，但不能拿它顶 `TestHu`。自摸胡也走 `TestHu`。
       **硬卡**：过手加番已在 `HuStep::TestHu`（`IsXunLimitHuAddFan` + `GetXunLimitHuPoint` + `GetXunBaseAll`）（锚：`HuStep::TestHu` 仍调用 `GetXunLimitHuPoint()`）。子类先调父类，禁止当「放宽」在调用前把 `is_xun_limit_hu` 置 false，禁止另造平行判断（`RC-XUN-QUERY`）。
   **硬卡**：只有父类没有的放宽，才在调用前处理；禁止父类返回 false 后再补例外。墙剩 / 强制胡开关不算可放宽的门槛。过手加番不是这类放宽。
5. `InitSuits` 只决定这副牌墙上有哪些花色：墙上没有的，谁都摸不到。全桌同一套，开局裁一次。手里握着这门能不能胡，不看墙上有没有这门。需求写了缺门不胡：墙照样有这三门，资格落 `TestHu`，怎么认缺看需求。禁止因为墙上有这门就把缺门不胡写进组墙。没写禁止当惯例。同句点名的吃碰杠落各 `Judge`，禁止塞进本口，也禁止没点名却补齐。
   **硬卡**：需求写了缺门不胡才 overlay `TestHu`；看本座不是看墙、不是看阶段完成标记；门数 / 怎么扫看需求。别在组墙里给整桌裁掉，也别写进 `CheckHu`。点名的吃碰杠落各 `Judge`，禁止塞进 `TestHu`，没点名禁止按惯例补。已结束不再胡不要另开一组资格口。

### 应付入账

1. 资格别写进 `IsFanType*`。过手、点炮、抢杠开关在 Config，父类 `Judge*` 已查 `IsDiscard` / `IsRobKong` 则子类不写 `Judge*`。过程标记（杠后、海底、天地胡）由 `MakeFanFuncParams` 填，不在 `TestHu` 展开。
2. 胡后应付走已有虚函数：转移、多响是否转。需求单份与框架 `point * GetBaseScore()` 相同时，先调 `HuStep::CalcWinLost()`。需求是先把番压到档位再做 2 的次方，或付款人、份数、减番和框架不同时，系列 `CalcWinLost` 按需求写谁付、付几份、单份多少，禁止只调父类。不写进 `TestHu` / `IsFanType*`，也不要把整表推给「结算侧」。
    **硬卡**：本步清单只点名资格 / 记胡 / 即时分编号（含这一响公式 / 底分 / 封顶）。流局 / 杠分号不进本步。蓝图写了 `CalcWinLost` 则编号列必须留结算字面。不可过 / 只留胡 / 必须胡的窗口半句不写进本类步骤。禁止只点名胡资格编号、把同响的操作 / 结算编号删掉。禁止用 `~` / `～` 合并编号。
   - `CheckHu` 记完胡，马上走 `CalcWinLost`，这一响的分当场入账：当局输赢口只认 `BaseData::SetWinLostItem(seat, WinLostItem)`。禁止第二参 `int64_t`。禁止另造 `AddWinLost`。必须 `AddSettleItem` 先落行再 `SetWinLostItem`。Data 未占行 → 停。出口 `WriteScoreInGame`。
   - 谁赢谁输、多响转不转，都在 `CalcWinLost` 里按需求写分支。别留到 Result 再写一笔「胡分」。擦挂是直杠当口，禁止在本口入账。
3. 本局 Config 已立项点杠花口时，`CalcWinLost` 必须按该口闭集三选一写分支，禁止缩成自摸 / 点炮两路。写码时蓝图步骤写了 `GetPointKongFlowerMode`，落点代码必须出现该字面，禁止只靠清单类名过门。
   **硬卡**：调 `MakeFanFuncParams` 必须逐字抄本局 Algorithm 已立项签名，禁止自造实参个数。读已胡番桶只认 `bool GetHuFancnts(int16_t seat, TFanCnts& ft_cnts)`。先声明 `TFanCnts` 再传入。禁止当返回值。需求单份就是各番点数的和或积再乘底分时，`CalcWinLost` 才用 `CountFanPoint` 写入 `real_point` 的值。先把番压到档位再做 2 的次方，或取套后再减番，都在系列 `CalcWinLost` 按需求写，禁止拿 `CountFanPoint` 的积当单份。禁止再裸 `MakeFanFuncParams` 喂 `TestFan`（`RC-FAN-RAW-PARAMS`）。`AddSettleItem` / `AddFlowRecord` 的 `type` 只抄 define 已占成对 `kLT*`，禁止 `kSettleItem*`。自摸与点炮已分列则各用已占行，禁止再造胡统称。过程袋类型与成员逐字抄 Data / define，禁止按中文职责另造。
   - 轴 B 接着打：这一响的即时分仍然当场走完；局终那套等 `CheckIsEndGame` 为真才进 Result。别因为还要接着打就把 `CalcWinLost` 空着。
### 各动作Judge

1. `JudgeDiscard` 查 `IsDiscard()`，`JudgeRobKong` 查 `IsRobKong()`。Init 默认都开；本局已冻结 JSON 才 `SetDiscard(false)` / `SetRobKong(false)`。没冻就别关，也别手搓平行开关。JSON key 不写死。父类已查这两口 → 不写 `Judge*`。
   **硬卡**：`IsDiscard` / `IsRobKong` / `IsDuoXiang` 在 `BaseConfig`，读 `GetSvrCfg()->IsDiscard()` / `IsRobKong()` / `IsDuoXiang()`。禁止 `GetSvrData()->Is*()`。禁止 `GetDuoXiang`。
2. 单个动作的限制走各 `*Step::Judge`。Action 只做跨动作分发（`RC-POWER-LAYER`）。别搞 `FilterCombos` / `CollectActions` / `BuildPower` 一族。框架入口就是 `Judge*`。需求有才写 Judge。缺门不胡、已结束不再胡，胡资格 overlay `TestHu`，不要另造一套过滤口。碰杠不在本口。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `TestHu` | 发权：能不能胡。资格差只 overlay 它。已结束不再胡才读 `GetHuIdx`；不可过 / 只留胡 / 必须胡的「必须」不写这里；overlay 必须写出 `GetMinFan` |
| `GetHuIdx(seat)` | 已结束不再胡时本口只 overlay `TestHu`；已胡=`idx != 0 && idx != 255`；禁止另造标记；禁止没写当惯例；碰杠不走 `TestHu` |
| `CheckHu` | Execute 记胡、组 `MsgHuEx`。不能顶 `TestHu` |
| `JudgeSelf` / `JudgeDiscard` / `JudgeRobKong` | 父类三条已齐则不写；只转 `TestHu` 也删；禁止合成一条 `HuStep::Judge` |
| `CalcWinLost` | 先调父类；先 `AddSettleItem` 再 `SetWinLostItem`；点杠花按 Config 口三选一；已胡番桶 `GetHuFancnts(seat, ftcnts)` 出参 |
| `GetMinFan` | overlay `TestHu` 的编号步骤必须写出 |
| `GetPointKongFlowerMode` | Config 已立项则 `CalcWinLost` 必须按闭集三选一；写码蓝图写了必须出字面 |
| `MsgHuEx` / `WinLost` / `WriteScoreInGame` | 这一响即时分通道；不进 `OnResult` |
| `MakeFanFuncParams` | 过程标记（杠后 / 海底 / 天地胡） |
| `IsDiscard` / `IsRobKong` / `IsDuoXiang` | `BaseConfig`；读 `GetSvrCfg()->Is*()`；禁止挂 Data；禁止 `GetDuoXiang` |
| `SetDiscard` / `SetRobKong` / `SetDuoXiang` | 只有本局已冻结 JSON 才能关 |
| `InitSuits` | 只裁墙上有哪些花色；需求写了缺门不胡时也不裁某座 |
| `HuChooseStep` | 轴 A 发权；轴 B 胡完是否接着打 |
| `IsFanType*` | 不写胡资格 |

## 4. 反例

1. `Judge*` 调 `CheckHu`；把胡资格写进 `CheckHu`。
2. 在某个 `IsFanType*` 里扫胡资格当发权。
3. `JudgeDiscard` / `JudgeRobKong` 手搓平行开关，或把 `IsDiscard` / `IsRobKong` 写成 `GetSvrData()->Is*()`；没冻却关点炮或抢杠。
4. 应付不走本步 `CalcWinLost`：整表推给结算侧、清单只留资格号；这一响留到 `OnResult` 再算；或轴 B 接着打就把 `CalcWinLost` 空着；或 `GetHuFancnts(seat)` 当返回值；或取到已存番桶后又裸 `MakeFanFuncParams` 再 `TestFan`；或写擦挂入账。
5. 缺门不胡写成 `InitSuits` 给整桌裁墙，或写进 `CheckHu`。
6. 合成一条 `HuStep::Judge`；或 `JudgeSelf` 只转 `TestHu` 仍 override；或 overlay `TestHu` 时先把 `is_xun_limit_hu` 置 false。
7. `TestHu` 用总张减起手或「摸到第 N 张」当墙剩 / 强制胡资格。
8. 需求写了胡后退出 / 已结束不再参与，却因没有字面「已胡不能再胡」就不 overlay `TestHu`；或把可胡未胡的过手写成 `GetHuIdx`；或以为 overlay `TestHu` 就拦住碰杠。

## 5. RC-*

一类：`RC-HU-TESTCHECK`。
