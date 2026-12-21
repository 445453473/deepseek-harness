# 结算组装：分项各自算、局终只加总

见对照。

## 1. 对照

- 对照：分项怎么入账、局终怎么加总、封顶落在哪个分项；清单编号列跟谁当场算、同职责流程节点号是否同格。
- 不对照：Result 环怎么挂、`OnResult` 谁先谁后、整场大结算协议袋长什么样。

## 2. 做法

### 入账加总

1. 行中胡 / 杠在**产生该事件的 Step 钩子**算完并落分项行；局终只加总已有行，再算流局附加。各项只写 Data。**不要**在分项里 `AddWinLost` / `SetWinLost`，也**不要**每项对总分封顶。倍数封顶只在 `mult > GetMaxMult()` 且 `GetMaxMult() > 0` 时截，相等不截、`0` 不截，截断后才乘底分回写该行 `score`。
   **硬卡**：分项行必须正负成对；加总后校验 Σ 分项 = 0（台费不进分项行）。不为 0 时核对已立项的付款方和收款方，禁止给赢分座补负行抹平差额、禁止静默补行。加倍项与换档只许一处生效；具体公式、计数和付款范围按需求确定。

2. `OnResult` 函数要写：里面只调已经写好的分项方法（先调哪个、再调哪个）。分项公式（底分、倍数、封顶、谁付谁收）不要写在 `OnResult` 函数体里，写在 Data 的分项方法里。
   **硬卡**：本卡不规定 `OnResult` 里分项方法的先后（`RC-RESULT-ORDER`），顺序与各分项公式按需求确定。禁止省略 `OnResult`，禁止把分项公式写进 `OnResult`，禁止在分项方法里 `AddWinLost` / `SetWinLost`，禁止没点名就在分项里对总分封顶。
### 分项流水

1. 当局输赢口只认 `BaseData::SetWinLostItem(seat, WinLostItem)`。行中胡 / 杠必须 `AddSettleItem` 先落行，再 `SetWinLostItem`。行中即时分在**产生该事件的 Step 钩子**末尾算完，再调 Logic 写分出口，不进局终序。行中分项类型走 `SettleItem.type =` define 已占成对 `kLT*`（赢家 / 输家各一行，禁止再造胡统称，禁止 `kSettleItem*`）再 `AddSettleItem`。`WinLostItem.state` 是框架输赢封顶态，禁止填 `kLT*`。不要把 Logic 写分出口当成 Step 清单符号。行中胡 / 杠与流局分项入袋：**付款方负、收款方正**。
   **硬卡**：禁止第二参 `int64_t`。总分口只有单座形态 `SetWinLost(int16_t seat, int64_t wl)`（另有 `AddWinLost(seat, wl)`、`GetWinLostBySeat(seat)`），**没有批量口**；跨座写分必须逐座写，禁止假设 `SetWinLost(vector)` 一类接口。禁止另造 `AddWinLost`。Data 未立项当局分项袋（清单无 `AddSettleItem` 行 / Reset 未写清袋 / §2 无行结构与读口）或 define 未占成对 `kLT*` 行 → 邻篇停。禁止只在 Data §2 写标题、禁止 define 只点名类型名不写 `kLT*`。写码（不是详设占行）：系列 `*_define.h` 正文已有运行时 `struct SettleItem` 与 `enum LiuShuiType`，才写 `SettleItem xxx` / `kLT*`；禁止靠协议头过编译（`RC-DATA-BAG`）。禁止只 `SetWinLostItem`。流水袋不算分项袋。局终 `SetWinLost` 只加总已有行（含流局已落行），禁止用空账盖成 0，禁止只拿行中即时分账当合计。写码时蓝图步骤写了 `AddSettleItem`，落点代码必须出现该字面，禁止只靠清单类名过门。未占行禁止只 `SetWinLostItem` 交差。
2. 行中入账同时落流水：先 `GetFlowRecordId(true)` 再 `AddFlowRecord(seat, FlowRecord)`。
   **硬卡**：`GetFlowRecordId(bool advance = true)` 返回当前号再自增，**首号 1**；`advance = false` 只读不自增；取号即占号，`ResetRound` 复位为 1。`FlowRecord.mah` 牌类动作写动作牌值，非牌类（结算 / 上楼 / 买马）留 0。`type` 的类型是 `LiuShuiType`，值只抄 define 已占完整 `kLT*`，禁止按类型名拼 `kLiuShuiType*`。落袋成员名抄 Data / define 已立项行结构，名单复数跟已冻结协议：容器 `from_seats`，标量 `from_seat`。容器写 `record.from_seats`，`clear` 后 `push_back`。禁止把容器当标量赋。按行归属座一条，一条可挂多个来源座，禁止按来源座再拆条。袋仍是两只。禁止用 `GetFlowRecords` 顶 `GetSettleItems`。同时走系列流水袋出口；禁止用流水袋顶局终袋（`RC-PROTO-FLOW-BAG`）。
3. 结算编号跟「谁当场算」走，不按号段写死到某个函数名。行中即时分进产生该事件的 Step 钩子；胡牌基础分进记胡后当场入账的钩子；流局分项进 Result 分项方法；番倍 / 互斥进 `TestFan`。同一结算编号可以在产生事件的钩子写行中入账、在 Result 写加总 / 流局分项。
   **硬卡**：禁止把行中分项号只写在 Result。禁止两处都写公式，禁止按号段把行中入账写死到 Result。蓝图写了即时分 / `CalcWinLost` / 赔付，产生该事件的 Step 清单编号列必须写出该结算编号字面（含公式 / 底分 / 封顶 / 倍数构成）；禁止只写操作号或只把号写在政策句 / 括号里。流局号只进 Result。Result 已写流局分项 / 顺序步骤时，同职责的流程节点号必须写进该格编号列。禁止另开步骤格，禁止只留结算号。禁止另起一份结算详设把行中号推走。
### 杠分

1. 直杠 / 暗杠在 `CheckMKong` / `CheckCKong` 先调父类再当场入账：`AddSettleItem` 落行（行带来源座容器）再 `SetWinLostItem`，出口 `WriteScoreInGame`。补杠「事件成立」= 抢杠窗口关闭且无人抢；宣告只开窗口。**补杠抢杠窗必须有具名牌值读口**（`Get`/`Set` 一对，无宣告用 `MV_NONE`）。
   **硬卡**：收款方一条正分、付款方各一条负分（来源座容器挂对方）；禁止只落收款方正分行。禁止只改副露，禁止只 `SetWinLostItem`。补杠仍等窗关且无人抢。擦挂是直杠当口加收，只落 `CheckMKong`；禁止写进 `HuStep::CalcWinLost`。禁止 `Execute` 一进就 `CheckTKong`。父类 `Execute` 已调 `CheckTKong` → 子类禁止再写 `Execute`；窗关后才入账的分禁止写在这次 `CheckTKong`。抢杠成立则本次补杠取消，不写杠分、不补牌。
2. 需求写了退税时，按需求确定退税对象、计算与付款范围；所需原始入账记录及结果应与冻结协议一致。
### 封顶番倍

1. 行中要展示原因必须带 `score_type`，禁止只推总分。
   **硬卡**：禁止 Result 里 `FillMsg*`，禁止绕过 `GetGameInterface()` 直调 `ITable::WriteScore`。跨局累计禁止塞进 `SetWinLost`。
2. 局终 `SetWinLost` 只加总已有行；总分封顶在加总之后、一次写入之前。
   **硬卡**：没点名禁止在分项里对总分封顶，加总完成后再截总分。需求点名某分项封顶时，只允许该分项写入 Data 前对该项截，禁止拿单项截当总分 cap。没点名参与的分项原样入账、不进总分 cap。已单项截过的行，加总后禁止再对该行单独 clamp。契约没冻封顶倍数或 `<=0` 就不 cap。
3. 加成入口是 `Algorithm::TestFan(TFanFuncParams*, TFanCnts&, int64_t& point)`，`point` 是番倍。钳制走 `Algorithm::CountFanPoint(ftcnts, real_point, max_mult)`。禁止另造 `CalcFanPoint` / `TestFan(THuParams&)`。这两口都不是总分封顶。**不要**先 `SetWinLost` 再分项 `AddWinLost` 把 cap 顶破。
### 写分和轴

1. 本卡不规定 `OnResult` 里分项方法谁先谁后（`RC-RESULT-ORDER`）。写分按 `GetGameInterface()->GetGameMode() == kGameModeGold` 二选一，禁止两套全调、禁止只传座位和分数（好友房 6 参、金币场 7 参）。禁止裸 `GetGameMode()`，禁止比 `0` / `1` / `2`。父类默认只调 `WriteScore`。不要在 Logic 里再排一套局终序。胡的即时分走 `MsgHuEx` / `WinLost`，不走局终序。
2. 别塞进 `OnResult` 序：`WriteScoreInGame`（局中即时分）；`CalcTotalScore`（整场 / 解散）。
3. **冻结轴**：需求冻了轴（A 多响 / 单响，B 接着打 / 马上结束），且某分项在该轴下不成立，算分时必须写明分支。**不要**把单响 / 单终局写成无条件执行。没声明这根轴，本条不管。


### 变体钩子与杠分

- 好友房/金币场差异用虚函数（`ApplyKongInGameScore` / `ApplyWinLostCap`），禁止公共层 `if (gold)`。
- 杠分实时入账：先 `AddSettleItem` 正/负行，再 `SetWinLostItem`；局终只加总。
- 抢杠窗未关不得入账；关窗后再结算并交补摸。

### 结算分项闭集

- 分项类型只从枚举闭集取；付款方、倍数、封顶按运行期矩阵填，说明写 notes。
- 每项都要有付款方与倍数来源；无来源视为未实现。
- 封顶只作用于「番型 × 加倍项」，加分项不参与封顶。


## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `SetWinLost` | 加总后一次写；输入是分项合计（含流局已落行）；总分封顶在加总之后、写入之前；禁止分项方法里截总分；禁止分项里 `AddWinLost`；禁止空账盖 0；禁止只拿行中即时分账当合计 |
| `SetWinLostItem(seat, WinLostItem)` | 当局输赢袋；第二参是 `WinLostItem`；行中分必须先 `AddSettleItem` 再写这一口；禁止另造 `AddWinLost` |
| Σ 分项 | 加总后校验是否为 0（台费不进分项行）；不为 0 时核对付款方和收款方 |
| `SettleItem.type` / `kLT*` / `AddSettleItem` | 分项 `type` 复用成对 `kLT*`；自摸 / 点炮已分列禁止胡统称；禁止 `kSettleItem*`；行结构抄 Data 已立项成员；流水袋不算分项袋；写码蓝图写了 `AddSettleItem` 必须出字面 |
| `AddFlowRecord` / `GetFlowRecordId` / `LiuShuiType` / `kLT*` | 行中入账同时落按座流水；`type` 只准 `kLT*`；来源座名单复数跟协议：容器 `from_seats`，标量 `from_seat`；按人一条可挂多座，禁止把容器当标量赋；袋仍是两只；禁止顶分项袋 |
| `WinLostItem.state` | 输赢封顶态；禁止填 `kLT*` |
| `TestFan(TFanFuncParams*, TFanCnts&, int64_t&)` / `CountFanPoint` | 加成 / 番倍钳制，不是总分 cap；禁止另造 `CalcFanPoint` |
| `WriteScore` / `WriteVirtualScore` | 按 `GetGameInterface()->GetGameMode() == kGameModeGold` 二选一；禁止裸 `GetGameMode()`；禁止比 `0` / `1` / `2`；禁止两套全调、禁止只传座位和分数 |
| `WriteScoreInGame` | 行中即时分；不进 `OnResult` |
| `CalcTotalScore` | 整场 / 解散；不进 `OnResult` |
| `SendEndGame` / `EndGame(is_normal_end)` | 本卡不规定 `OnResult` 里分项方法谁先谁后（`RC-RESULT-ORDER`） |

## 4. 反例

1. 分项里 `AddWinLost`；没点名就在分项里截总分；点名单项却拖到总分口当总 cap；或只落收款方正分行，付款方只写 `SetWinLostItem` / 即时分，加总后 Σ≠0 仍继续发结算。
2. 把 `TestFan` / `CountFanPoint` 当总分 cap，或另造 `CalcFanPoint` 当独立入口。
3. 行中要展示原因只推总分、没有 `score_type`。
4. 冻了轴却无分支仍入账；轴 B 接着打，第一人胡就 EndGame。
5. `OnResult` 两套写分全调，或把 `WriteScoreInGame` / `CalcTotalScore` 塞进来；或裸调 `GetGameMode()`；或跟 `2` 比。
6. 补杠 `Execute` 一进就 `CheckTKong`；抢窗无具名牌值读口。
7. `kSettleItem*` 赋给 `WinLostItem.state`，或未占行就当已有枚举用；或 Data 只写 §2 标题、define 只点名 `SettleItemType`；或 define 头正文没有 `enum` / `struct` 却写短名 `SettleItem` / `kSettleItem*`；或容器来源座写成 `record.from_seat`。
8. 把行中分项号只写进 Result，或 Step 清单只有操作号 / 只写在蓝图括号里；跨局累计塞进 `SetWinLost`；另起结算详设把行中号推走。

## 5. RC-*

一类：`RC-SETTLE-ASSEMBLE`。一类：`RC-SETTLE-AXIS`。
