# Action 只分发

见对照。

## 1. 对照

- 对照：`ActionStep` 把已焊候选分发出去；行牌 C→S 只在这里收；操作权在 Action 里裁不裁；仅胡 / 必须胡先算权再按需求收、条件不齐不收；`GetConActionWeight` / `GetSeatWeight` 入参是真实座还是相对座；父类已收敛时还要不要写 `DoActionEnd` / 无差异 `Init` / 空 ctor。
- 不对照：各动作 `Judge` 怎么判、焊环怎么串、胡两轴、出牌限制怎么算、本机选中态 / 点击方式进不进服务端 Step。

## 2. 做法

1. Action 就干分发。进来走 `Init(cur_power_steps)`，结束走框架无参 `DoActionEnd()`。
   **硬卡**：父类已收敛候选 → 系列禁止 override `DoActionEnd`。只调 `ActionStep::DoActionEnd()`（加注释也算）删掉。无吃 / 无听只改焊装花括号，不构成 Action 函数 overlay。无差异禁止空 ctor/dtor `.cpp`（`RC-INHERIT-P123`）。
2. 因缺口才 override `Init`：先调父类再 overlay。本玩法没有的动作类型在焊装花括号里删，**不要**进 Action 再 `erase` 当「永远没有吃 / 听」。**禁止**在 `Init` 里按座位剔已胡。父类已满足 → 不要 override `Init`。
   有胡不可过：拒 `MsgCancel` 的充要条件看需求，条件不齐走父类；认权用 `GetPowerAndCombs` 的 `power & kPowerIdHu`，禁止 `combs.empty()`，禁止为此抹出 / 碰 / 杠。
   **仅胡：框架 `GetPowerAndCombs` 是虚函数，系列 overlay。先调父类算完本座 `power`，再按需求滤本座 `power`。**
   **硬卡**：窗口只留胡 / 必须胡：先调父类算完本座 `power`。收窗口的充要条件看需求（开关、阈值、自摸还是点炮）。条件不齐（开关关、未到阈值、无胡权）禁止收，保持父类 `power` / `combs`。禁止空 `if` 只打日志再在外面无条件收。收窗口不是系统代胡。
   **硬卡**：开关读本局已冻 Config Get（`BaseConfig` 没有的口禁止臆造父类函数名）；墙剩只认父类 `CountWalls()`，阈值认需求「还剩几张」；本座已有胡权才收（`power & kPowerIdHu`）。禁止把墙剩折成「摸到第 N 张」，禁止用总张减起手推序号（房数不同总张不同）；正文、禁令和 Init 依据列都不许写这种推算。强制番倍走 `HuStep::MakeFanFuncParams` / 结算，不进本口。
   **禁止**在 `Init` 去掉非胡 step。按座滤，无胡权的座保持原 `power`。禁止用拒 `MsgPungC` / `MsgKongC` / `MsgCancel` 代替滤 `power`（`RC-POWER-LAYER`）。有胡必须胡 / 有胡不能出牌，在 `GetPowerAndCombs` 里连 `kPowerIdPlay` 一起滤掉（或让 `PlayStep::MakePower` 不产 Play 权）；不要在 `DoActionPlayC` 拦截。框架 `OnMsgPlayC` 已按 `HaveActPower(kPowerIdPlay)` 回 `kAFPlayNoPower`，能进 `DoActionPlayC` 说明权限检查已通过。
3. 过滤单个动作权限别在 Action 里裁。那是各 `*Step::Judge` / `TestHu` / `JudgeJustPlay` 的事，怎么判看需求（`RC-POWER-LAYER`）。别替各 `Judge` 或 `TestHu` 干活，也别在 Action 上新开 `JudgePung` / `JudgeKong` / `JudgeChow`——引擎调的是各动作自己的 `Judge()`。
    **硬卡**：需求编号按动作进对应 Step。碰进 `PungStep`，出牌进 `PlayStep`。跨动作窗口才进 Action，禁止把窗口名单写成闭集。禁止把单动作号写进 Action 交差。
    **硬卡**：只改本机选中态 / 点击方式、桌面合法集不变的，禁止进本步编号步骤，禁止为消整包差集在清单标调整（`RC-STEP-LOCAL`）。
    **硬卡**：禁止 `FilterCombos` / `BuildPower`；禁止发操作权再改候选。
4. 出牌限制不在 Action 里裁。吃碰杠权限仍走各 `Judge`。禁止因为有出牌限制就在 Action 里把吃碰杠裁掉。需求没点名某动作不能做，禁止在 Action 或 `Judge` 按惯例补。
5. 吃碰杠胡的 `Judge` / `Execute` 仍在各 `*Step`。C→S 不在那些类里收。别把吃填进 Action 基类。
6. 候选清单是 `InitStep` 焊进来的。Action 只分发已经焊好的，别在这里重写 `AddNexts`，也别按玩法阶段名改候选。Init 焊装也禁止 `action->AddNexts(...)`，只能 `from->AddNexts(action, {候选})`。
7. 摸后 / 打后当前步是 Action。行牌 C→S（`MsgPlayC` / `MsgChowC` / `MsgPungC` / `MsgKongC` / `MsgHuC` / `MsgCancel` / `MsgWaitC`）只进 `ActionStep::HandleMessage` → `OnMsg*C` → `DoAction*C`。有胡不可过只拒 `MsgCancel`，不要为此在 `Init` 抹出 / 碰 / 杠。吃碰杠按 `comb.flag` 找到对应 Step，`SetWill*`，再 `ChangeNextStep` 到该步 `Execute`。
   复用闭集动作的别名 / 变体：默认按独立动作处理；只有同时满足「同触发时机 + 同权限位 + 同 Step、原 `Msg*C` 有同语义提交字段或可在原包追加同语义字段、不需要独立 `Rec`/`S` 生命周期或独立超时」才复用原提交口；缺一就另开 `C` / Step，禁止硬并。复用时 `OnMsg*C` 按原字段分发到原 Step 的 overlay / 子决策。`MsgPlayC.flag` 是示范，不是所有动作都走 `flag`；禁止拿语义无关的 `flag` 顶用。权限 / 候选仍由 `GetPowerAndCombs` 收、随 `MsgPower.power` / `combs` 下发。
   状态与动作原子生效（同触发时机、同 Step，不需要独立 C→S / 回执 / 超时 / 重连恢复）时，协议让该动作的 C 消息携带状态字段；实现上 `GetPowerAndCombs` 同时给动作权与状态权，`OnMsg*C` 解析字段、校验候选后落状态并 `GetContext()->Send*` 通知，再交父类执行。
   状态有独立生命周期时另开 C / Step；禁止把独立状态塞进动作字段。
8. 系列 `Play` / `Chow` / `Pung` / `MKong` / `CKong` / `TKong` / `Hu` / `Wait` 别 override `HandleMessage`，别再解析这些包。
   行牌链走框架 `ActionStep::HandleMessage` → `OnMsg*C` → `DoAction*C`。系列 Action 不要再抄一遍 `switch`。
   **硬卡**：行牌 C→S（`MsgPlayC` / `MsgChowC` / `MsgPungC` / `MsgKongC` / `MsgHuC` / `MsgCancel` / `MsgWaitC`）只进 `ActionStep::HandleMessage` → `OnMsg*C` → `DoAction*C`。禁止系列 `PlayStep` / `ChowStep` / `PungStep` / `MKongStep` / `CKongStep` / `TKongStep` / `HuStep` / `WaitStep` 再 override `HandleMessage` 收这些包，也禁止再解析这些包。系列 Action 不要再抄一遍 `switch`（`RC-ACTION-MSG`）。`OnMsg*C` 已先做 `HaveActPower` 校验并回 `kAF*NoPower`；`DoAction*C` 是权限通过后的分发 / 组包，单动作“不能做”必须在 `GetPowerAndCombs` / `PlayStep::MakePower` / 各 `*Step::Judge` 裁，禁止写在 `DoAction*C`。
   父类 `Execute` 调 `Check*` / `Send*` / 跳下一焊边。系列只 overlay 各动作钩子（`GetPowerAndCombs` / `GetConActionWeight` / `MakePower` / `Judge` / `Check*` / `TestHu`）。广播只调 `GetContext()->Send*`。
   **硬卡**：`GetConActionWeight` 关一炮多响且 `level == kStepLevelHu` 时写成 `level + GetSeatWeight(seat)`。`GetSeatWeight` 入参是真实座位，内部认 `GetNowSeat()`。禁止先算相对座、禁止用 `GetJustPlaySeat` 当参照、禁止只返回座权丢掉 `level`。父类已满足 → 不 overlay（`RC-ACTION-WEIGHT`）。
9. 换张 / 定缺这种自建阶段才自己 `HandleMessage`：只转发到本步 `OnMsg*`，解析不堆在 `HandleMessage`；转发前对 `msg_id == MsgXxxC::ID`，`ParseFromString` 不当过滤器。`OnMsg*` 字段逐字抄本消息已冻结 proto，禁止用行牌 / 脚手架的 `mahs` 顶本消息字段。别把那套套到任何行牌动作上。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `ActionStep` | 分发 + 收行牌 C→S；头文件 `com_action.h` |
| `Init(cur_power_steps)` | 先调父类再分发；禁止按座 Trim；禁止 erase 非胡 step |
| `GetPowerAndCombs` | 虚函数；仅胡：先调父类算完本座 `power` 再按需求滤；条件不齐不滤 |
| `GetConActionWeight` / `GetSeatWeight` | 入参真实座；内部认 `GetNowSeat()`；关一炮多响是 `level + GetSeatWeight(seat)`；禁止相对座 / `GetJustPlaySeat` 当参照 |
| `kPowerIdHu` | 有胡权认这一位，禁止 `combs.empty()` |
| `DoActionEnd()` | 只在 `ActionStep`；`TKongStep` 没有这一口；父类已收敛则系列不写 |
| `HandleMessage` → `OnMsg*C` → `DoAction*C` | 行牌包走框架这条链 |
| `SetWill*` / `ChangeNextStep` | 按 `comb.flag` 跳到对应动作 `Execute` |
| `MsgPlayC` / `MsgChowC` / `MsgPungC` / `MsgKongC` / `MsgHuC` / `MsgCancel` / `MsgWaitC` | 只进 Action |
| `ActionFlag` / `MsgPlayC.flag` | 动作提交字段的示范；只在原 C 包已有该字段时复用，不是所有动作通用；玩法专属值进 `scenario_<series>_enums.proto` |
| `*Step::Judge` / `MakePower` / `Check*` / `TestHu` | 各动作自己的钩子，不在 Action 里新开 `JudgePung` 一类 |
| `AddNexts` | 焊环用，不在 Action 里重写 |
| `GetContext()->Send*` | 广播只走这 |

## 4. 反例

1. Action 里用 `FilterCombos` / `BuildPower` 裁权，或发操作权再改候选。
2. 在 Action 里焊边 / 重写 `AddNexts`；Init 写成 `action->AddNexts(...)`。
3. 出牌限制在 Action 里裁，或用出牌限制顶掉碰杠 `Judge`。
4. 各动作 Step 再写 `HandleMessage` 收 `Msg*C`。
5. `Init` 按座剔已胡，或把出 / 碰 / 杠抹掉当成有胡不可过；或仅胡却在 `Init` 去掉非胡 step，或用拒碰 / 杠 / 过代替滤 `power`。
6. 用 `combs.empty()` 当有胡权。
7. `OnMsg*` 用行牌 / 脚手架的 `mahs` 顶本消息已冻结字段。
8. 条件不齐仍收窗口；或空 `if` 只打日志再无条件收；或墙剩用总张减起手 / 「摸到第 N 张」、不读 `CountWalls()`；或把玩法开关写成父类已有口；或无胡权也收；或把强制番倍写进 Action；或把墙推算抄进 Init 依据列；或状态与出牌同一次提交却只走 `MsgWaitC`、不给该座同次 play 权，导致 `ActionStep` 对无 power 座反复超时。

## 5. RC-*

一类：`RC-POWER-LAYER`。一类：`RC-ACTION-MSG`。一类：`RC-ACTION-WEIGHT`。
