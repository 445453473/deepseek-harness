# Step 需求落入口

见对照。

## 1. 对照

- 对照：这段需求写进哪个类、哪个入口；看这句话在说什么，别按需求编号的词头选类；本机选中态 / 点击方式、桌面合法集不变时进不进服务端 Step；同一编号职责不同可否进不同类；编号步骤点名入口写成什么形状；编号步骤是否点名 `JudgeFeng()` / `SetPlayLimit()` / `OnResult()`；`HandleMessage` 只转发；`OnMsg*` 按字段 `SetXxxRec` 还是把 proto 对象 Set 进 Data；`GetStep` 只用于跳转还是调另一只业务口；投骰点数进 `RandomChip` 还是开牌索引进 `MixMah`；需求含换张类子流程时换牌方向是换张谁跟谁换还是摸牌起点 / 杠后补牌方向 / 色子字段；需求用骰子分档时谁读已落盘 `GetChips()`；已冻 Rec 开窗及已立项推荐调用；调用形参抄邻篇已立项、未立项该句不写；房数跳过 `GetSuitCount`；需求写了打缺 / 缺门限制时，打缺扫 `GetHands` 还是兼 `GetDanFang`、无缺是清限制袋还是只 return、听提示打出后还握缺还是跟胡一样滤；仅胡 / 必胡 / 胡后选路；过滤单个动作权限落各 `Judge` / `TestHu` 还是 Action Trim / 出牌限制；行中配置袋落 `StartStep::Execute` 还是别的口；`SendStartGame` 能不能顶 `Send*Config`。
- 不对照：①②③ 落哪一层；场景用哪个基类的总表；accessor 几个参数；`AddNexts` 花括号；开局入口格。

## 2. 做法

### 落点入口

1. 需求没写的限制，不要当惯例补上。落哪个入口用下表。
   **硬卡**：过滤单个动作权限只在需求点名的入口（吃 `ChowStep::Judge`、碰 `PungStep::Judge`、杠各 `*KongStep::Judge`、胡 `TestHu`、出 `JudgeJustPlay`）。没点名禁止补。需求用创房开关改本入口的判定、组墙或扣牌时，本入口读已立项的 Config Get。只在 Load 里 Set、本入口仍走框架缺省，等于没接。这句需求与某个框架函数的效果相反时，禁止调用它交差。胡后退出本局 / 已结束不再参与行牌 / 胡者退出剩余继续 = 点名了本玩法会焊的吃碰杠出胡，不是只点名胡；碰杠 `Judge` 不调 `TestHu`，只 overlay `TestHu` 拦不住。只写已胡不能再胡、没写退出 → 只 `TestHu`，禁止给碰杠补。禁止按惯例绑动作包。禁止只拦一部分交差。禁止 `ActionStep::Init` Trim。禁止出牌限制顶操作权。禁止另造已胡或禁令标记。出牌限制替代不了碰杠操作权。有 `MsgPlayLmts` 时，碰 / 杠该派生仍派生，禁止因为有出牌限制袋就不派生碰 / 杠（`RC-POWER-LAYER`）。
2. 只改本机选中态 / 点击方式、桌面合法集不变的，不进服务端 Step 主写。
   **硬卡**：禁止进本步编号步骤，禁止为消整包差集在清单标调整（`RC-STEP-LOCAL`）。
3. 看这句话在说什么，别按需求编号的词头选类。有胡权就不给过 → 拒 `MsgCancel`。窗口只留胡 → 先算完 `power`，再 `GetPowerAndCombs` 收成只剩胡。两条都禁止写进 `TestHu`。需求写必须胡 / 必胡 / 强制胡，先按半句拆：收窗口进 Action；资格仍 `TestHu`；番倍 / 过程标记走 `MakeFanFuncParams` / 结算。禁止把「必须」写成放宽门槛或系统代胡。张数 / 开关认需求。发牌张数 / 庄家额外一张进发牌或补摸步。
   **硬卡**：牌面摆放、视角间距不进服务端 Step，禁止写进补摸步交差，除非需求写明服务端标记位置。
4. 同一编号可以进不同类，各写各的入口。本入口用到的需求号必须进该格编号列；只定义名词、本机点击不进主写；禁止为消差集另开格（`RC-ID-CLAIM`）。
   **硬卡**：禁止按词头只留一篇、把另一类改成只读引用交差。同一入口禁止两篇都写编号步骤；邻篇清单点名或只 Get 不算写了步骤。禁止两篇只写「执行 / 交环」共用一个号。写不清入口的那篇改成只 Get，禁止为此去改已点名入口的邻篇。编号步骤必须点名本类入口：庄 `JudgeFeng()`、出牌 `MakePower()` / `SetPlayLimit()` / `JudgeJustPlay()`、结算 `OnResult()` / `CheckXxx()`。本类入口写 `Method()`，禁止带类名（类名认本篇 StepKey，写成系列类还是玩法类无法判定）；要指别的类才写 `OtherStep::Method()`。两种都必须带括号：括号是「这是入口」的唯一标记，不带括号的名字算字段 / 类型 / 顺口提及，不算点名入口。下表入口列为省写，落盘时一律按本条补括号。暗杠入账只点名 `CheckCKong`，补杠只点名本篇补杠虚函数，禁止改写成归 `MKongStep`（`RC-STEP-DUTY`）。
### 收包和投骰

1. 行牌 C→S 只进 `ActionStep::HandleMessage` → `OnMsg*C` → `DoAction*C`。
   **硬卡**：行牌 C→S（`MsgPlayC` / `MsgChowC` / `MsgPungC` / `MsgKongC` / `MsgHuC` / `MsgCancel` / `MsgWaitC`）只进 `ActionStep::HandleMessage` → `OnMsg*C` → `DoAction*C`。禁止 `PlayStep` / `ChowStep` / `PungStep` / `*KongStep` / `HuStep` / `WaitStep` 再 override `HandleMessage` 收这些包（`RC-ACTION-MSG`）。自建阶段（换张 / 定缺这类，不是行牌动作）才自己写 `HandleMessage`：函数体只允许 `msg_id == MsgXxxC::ID` 转发 `OnMsg*`，对不上调父类。禁止在 `HandleMessage` 里 `ParseFromString` / `Set*` / `Send*` / 交环。解析、落袋、广播、收齐交环只进 `OnMsg*`。超时走 `DealTimeOutAction`，必须与 `OnMsg*` 同一条收齐 / 交环（`RC-STEP-ONMSG`）。
   **硬卡**：`OnMsg*` 解析后按字段写入 `SetXxxRec` / `SetXxxCommit` / `SetXxxResult`。禁止把 proto 对象 `Set` 进 Data（`RC-DATA-BAG`）。
2. 投骰 / 开牌 / 换张方向分开 overlay。
       **硬卡**：父类 `ChipStep::Execute` 已是 `RandomChip` → `MixMah` → `SendThrowChip` → `SendWallMah` → 交环（锚：该口仍调用 `RandomChip()` / `MixMah()`）。点数缺口只 overlay `RandomChip`（只 `ClearChips` + `SetChips`）。开牌座 / 抓牌索引缺口只 overlay `MixMah`，且先调父类再改 `SetAsc` / `SetFirstAsc`。需求含换张类子流程时，换牌方向 = 换张时谁跟谁换，不是摸牌起点，不是杠后补牌方向，也不是色子字段。方向袋与 `GetChips()` 分袋；方向由换张 `Step` 按需求写入换张方向袋。需求用本局骰子分档时，换张 `Step` 开窗前读已落盘 `GetChips()` 做一次映射写入。写码：`bool GetChips(std::vector<uint8_t>& chips)` 出参，禁止返回值式。禁止 `RandomChip` 里改墙索引、再 Send、写门风、存换牌方向。禁止把 `GetChips()` 当方向字段，禁止覆盖 `GetChips()`，禁止写进 `ChipStep`，禁止换张现场重掷（`RC-CHIP-HOOK`）。
3. 钩子里判已胡只读 `GetHuIdx` / `GetSureHuSeat`。开局后房主座只读 `GetSvrData()->GetHostChairId()`。
   **硬卡**：钩子里判已胡只读 `GetHuIdx` / `GetSureHuSeat`，禁止另造已胡标记。`GetSureHuSeat()` 必须无参，返回 `std::vector<int16_t>`，扫这份 vector 看座在不在；禁止 `GetSureHuSeat(seat)` 当 bool。`GetHuIdx(seat)` 返回 `uint8_t`：基类未给该座写过胡序时内部是 `-1`，落到 `uint8_t` 是 `255`。未胡 = `0` 或 `255`；已胡 = `idx != 0 && idx != 255`。禁止 `idx > 0`（`255` 会被当成已胡）。禁止只写 `idx != 0`（同样把 `255` 当已胡）。禁止 `>= 0`（unsigned 恒真）。禁止当成有符号、用 `-1` 当未胡（`RC-API-HUIDX` / `RC-API-ARITY`）。房主座只读 `GetSvrData()->GetHostChairId()`。禁止对 `IGameInterface` 臆造或调用 `GetMasterChairID`。禁止 Step 再向桌要 `ITable::GetMasterChairID`。

| 需求在说什么 | 落点类 | 入口 | 不要写进 |
| --- | --- | --- | --- |
| 行中配置袋（对局内同步规则） | `StartStep` | `Execute` 先 `GetContext()->Send*Config` 再调父类 `StartStep::Execute`；有本层配置袋必须 ②；禁止用 `SendStartGame` 顶；禁止只占 Context `Send*` 不调 | Logic；换张 / 定缺 Rec；Relink 嵌套交差 |
| 系列自建阶段（首款） | 该阶段 `Step` | `Execute` 按已冻协议开窗；需要且已立项算法推荐时才调用 `Recommend*`；按房数跳过只读 `GetSuitCount`；`HandleMessage` 只转发 `OnMsg*`；`OnMsg*` 字段逐字抄本消息已冻结 proto（禁止猜 `mah`）；有超时先 `StartWait`；超时 / Relink 只处理入参座；仅当需求写明改手牌：先 `DelHands` 换出再 `AddHand` 换入，然后才 `Send*S` / `ChangeNextStep` | 行牌 `Judge`；Logic 按单号 `GetStep`；Context 造 `Submit*`；`HandleMessage` 里解析 / 落账；另一只创房开关顶房数；超时扫全员；需求写明改手牌却只写过程袋 + 广播；没写改手牌却改 `GetHands` |
| 出牌只能打某些张 / 不能打某些张 | `PlayStep` | 先 `MakePower` 给出牌权，再 `SetPlayLimit`，Context `SendPlayLmts`；打出校验 `JudgeJustPlay` | 自建阶段；Action；`Judge()` 组白名单；`MakePower` 里滤 comb；不给出牌权 |
| 只改本机选中态 / 点击方式，桌面合法集不变 | 不进服务端 Step 主写 | — | `PlayStep` / `ActionStep` 编号步骤；清单为消差集硬标调整 |
| 这个座能不能做某个动作（过滤权限） | 点名的 `*Step` | 点名的 `Judge` / `TestHu` / `JudgeJustPlay`；怎么判看需求 | Action `Init` Trim；出牌限制顶；`CheckHu`；窗口只留胡；焊装 erase 当按座禁令；没点名按惯例补 |
| 花色还不满足就不能胡 | `HuStep` | `TestHu`（父类 `Judge*` 已扫全桌则不写 `Judge*`） | `CheckHu`；`IsFanType*`；再写一套 `Judge*` |
| 流局结束还握着不该握的花色 | `ResultStep` | `OnResult` 排顺序，分项写本类方法 | 发权 `Judge`；把公式整表推走 |
| 某门不能做需求点名的吃碰杠 | `ChowStep` / `PungStep` / `*KongStep` | 点名的各 `Judge` 从 `*_combs_` 删该门，删完仍有才 true（直杠+暗杠+碰都要滤；需求写明前序已排除，补杠可不重复） | 没点名禁止补；出牌限制顶；见到非法项就整函数 `return false`；按惯例补齐未点名的动作 |
| 手里还有缺门不能做需求点名的动作 | 点名的 `*Step` | 点名的 `Judge` / `TestHu`；怎么认缺看需求 | Action；`CheckHu`；`GetXxxCommit` 顶结果；必先打缺出牌袋顶；没点名却按惯例补齐 |
| 关掉某类动作 / 只留一种动作 | 焊装花括号 | 没有的动作别焊进 `AddNexts` | `ActionStep::Init` 里 `erase`；`TestHu` |
| 胡后退出本局 / 已结束不再参与行牌 / 胡者退出剩余继续 | 本玩法会焊的吃碰杠出胡 | 胡 `TestHu`；碰 `PungStep::Judge`；杠各 `*KongStep::Judge`；有吃才 `ChowStep::Judge`；出 `JudgeJustPlay`。碰杠 `Judge` 不调 `TestHu` | `ActionStep::Init` Trim；只 overlay `TestHu`；没写退出却给碰杠补 `GetHuIdx`；过手胡顶 `GetHuIdx` |
| 只写已胡不能再胡、没写退出 | `HuStep` | `TestHu` | 把碰杠 / 出也拦了 |
| 有胡权时不可过（必须胡的不可过半句同此） | `ActionStep` | 收 `MsgCancel` | `Init` 抹出 / 碰 / 杠候选；`TestHu` |
| 窗口只留胡 / 仅胡 / 有胡权则必须胡（墙剩、听后、条件触发同形） | `ActionStep` | 先各 `Judge*` 算出 `power`，再 `GetPowerAndCombs` 滤 | `Init` erase；拒 `Msg*C`；`TestHu`；放宽 `GetMinFan()`；焊装删边；系统代胡 |
| 胡后续续打或结束 | `HuChooseStep` | 只 overlay `CheckIsEndGame`，必须并荒牌谓词（宿主抄父类头，禁止 `GetSvrData()->IsDrawn()`） | `Execute` / `DoActionEnd` 选路；两口互调 |
| 已结束的人不再摸 | `NextTakeStep` / `SelfTakeStep` | 选座跳过（`RC-API-HUIDX`） | Action 真钩子顶摸牌 |
| 已结束的人不再出牌 | `PlayStep` | `JudgeJustPlay`（`RC-API-HUIDX`） | Action 裁权顶出牌；另造已胡标记 |
| 行牌出 / 吃 / 碰 / 杠 / 胡 / 过 / 听 的 C→S | `ActionStep` | `HandleMessage` → `OnMsg*C` → `DoAction*C` | `Play` / `Chow` / `Pung` / `*Kong` / `Hu` / `Wait` 再写 `HandleMessage` |
| 听提示 / 报听广播 | `WaitStep` / `ActionStep` | 基类已发：`WaitStep::Execute` → `SendWaitSeats` / `SetPlayLimit`；`ActionStep` 发权时 `SendWaitInfos`；已报听出牌后 `PlayStep` 改黑名单再 `SendPlayLmts`。禁止系列再发 `MsgWaitS` / `MsgWaitInfos`。缺门不胡同形的听过滤落 `WaitStep::Judge` | 自造 `SendWaitS`；系列再 `SendWaitInfos`；出牌限制袋顶听权 |
| 行中即时分 / 当局入账（明杠 / 暗杠） | 对应事件 Step | `CheckMKong` / `CheckCKong`：先调父类再写分 | `HandleMessage` 收 `MsgKongC`；自造 `SendKongS`；暗杠改写成归 `MKongStep` |
| 行中即时分 / 当局入账（补杠） | `TKongStep` | 窗关且无人抢后入账；写本步已有虚函数；禁止 overlay `TKongStep::DoActionEnd`（该口不在 `TKongStep`）；禁止写在父类 `Execute` 已调的 `CheckTKong` | `Execute` 一进就写分；`HandleMessage` 收 `MsgKongC`；`TKongStep::DoActionEnd`；补杠改写成归 `MKongStep` |
| 只掷出点数 / 留下骰子 | `ChipStep` | `RandomChip` 只 `ClearChips` + `SetChips` | `SetFirstAsc` / `SetAsc`；`SendThrowChip`；门风；换牌方向 |
| 开牌座 / 抓牌起点与基类不同 | `ChipStep` | `MixMah` 先调父类再改 `SetAsc` / `SetFirstAsc` | `RandomChip` 里改墙索引；自造 `FirstTakeIndex` 当入口 |
| 需求含换张类子流程时的换牌方向（含人数差、本局固定随机） | 换张 `Step` | 按需求写入换张方向袋；需求用本局骰子分档则开窗前读已落盘 `GetChips()` 映射一次 | `ChipStep`；把 `GetChips()` 当方向袋；摸牌起点；杠后补牌方向 |
| 方位庄=东、其余按座排 | `ZhuangStep` | `JudgeFeng`；父类已写则不 overlay | `StartStep::Init` / `ChipStep::RandomChip` 再 `SetMenFeng` |

比副露 / 杠候选只认 `TComb::mahs`（先 `empty` 再 `[0]` / `front()`），禁止 `.mah`，禁止改 `typedef.h`。
### 出牌听提示

1. `Judge` 滤 comb 从 `*_combs_` 删除非法项；删完仍有候选才 true。禁止见到非法项就整函数 `return false`。
2. 必须打某门 / 只能打白名单：仍 `MakePower` 给出牌权，再 `SetPlayLimit`。禁止在 `Judge()` 组名单，禁止因此不给出牌权。
   **硬卡**：`PlayStep::MakePower(TPowers& pow)` 返回 `int16_t` 权位。先调父类收返回值，出牌权认 `result & kPowerIdPlay`。`pow` 是 `TPowers`（`vector<TPower>`），禁止 `pow & kPowerId*`。需求写了打缺 / 缺门限制时：给出牌权后读该座已公开 `GetXxxResult`，再扫 `GetHands` 与 `GetDanFang`（刚摸张只在单方）。禁止读 `GetXxxCommit`。开关开且手牌或单方仍有缺门 → `SetPlayLimit` 白名单：`hands` 填手牌缺张、`dfs` 填单方缺张，再 `SendPlayLmts`。禁止只扫手牌。禁止手牌无缺就 return。禁止只在 `JudgeJustPlay` 现场按缺门算。开关关不写限制。手牌和单方都无缺 → 必须把限制袋写成空黑名单再 `SendPlayLmts`。禁止只 `return` 留下上一巡黑名单。禁止用空白名单清袋：空白名单会白转黑，把整手打进黑名单；`dfs` 空则白转黑会把整张单方打进黑名单。
3. 需求点名听提示 / 报听，且写了缺门不胡时同形：`WaitStep::Judge` 先调父类收 `wait_infos`，再扫打出前 `GetStands`（含单方）。怎么认缺看需求。对每条 `play_mah`：从 stands 删这张后剩余仍有缺门 → 丢掉该条。滤完为空则 false。仅剩一张缺时，打出该缺后剩余无缺，这条听保留。禁止出牌限制袋顶听权；禁止只在 `CalculateWaitFan` 里滤；禁止 `TestHu` 顶听。
### 开窗和交环

1. 服务端裁定 = 合法集 + 抽取：必须写如何从合法集取一个（随机 / 固定枚举值），禁止只写「裁定」。
   **硬卡**：自建阶段超时代选必须写出合法集与取哪一个，禁止只写 `SetXxxCommit` 不写取值。合法集由需求对本阶段提交约束定义（全集）。`Recommend*` / 超时代选从中取一个；`OnMsg*` 校验提交是否落在全集。禁止把 Rec 已发值当成唯一可提交项。禁止推荐/超时另造选法、提交才按需求拦。
2. 已冻 `Msg*Rec` 按实际协议发包；是否推荐、由谁产生按需求和基线确定，不因 Rec 自建算法函数。已确定由 Algorithm 承接时取快照调用已立项 `Recommend*`，再按协议发包。
   **硬卡**：禁止用 Data 未立项当不发已冻 Rec。`RecommendXxx` 只返回推荐结果，禁止本函数改 Data / 发包。`SetXxxRec` / `Send*Rec` 词根 = 消息名去掉 `Msg` 与 `Rec`。禁止 `SetMsgXxxRec` / `SendMsgXxxRec`。按房数跳过只读 `GetSuitCount`。禁止只传 `seat` 让 `Recommend*` 内部再取桌面，禁止把 `GetSvrData()` / `GetSvrCfg()` 整包塞进 `Recommend*`。调用 `Recommend*` / `GetIs…AllSubmitted` / `Send*Rec` / `Send*S` 必须逐字抄本局 Algorithm / Data / Context 已立项签名：禁止自造 `seat` 入参或无参重载；邻篇 §2 还没有对应格子 = 未立项，禁止自编形参交差，该句调用不写、报缺。本篇蓝图必须写出完整调用（函数名 + 形参）；写码只抄本篇已落盘签名（参数个数、出参、返回值），标题里已是引用的出参 `&` 与定宽类型必须同字，禁止给入参加 `&`，禁止只点函数名。`Send*Rec` 已立项是 `(ask_id, seat)` 时禁止实参写成 `(seat, ask_id)`。禁止改 Algorithm 已立项签名。手牌快照是 `TMahs`。入参 / 返回值 / 写入袋的类型逐字抄已立项签名，类型不同时由调用方按实际类型转，禁止猜成某一种固定转换。禁止把 `TMahs` 直接传入不同类型的口，禁止改 Rec 袋类型或 `Recommend*` 返回值去对齐（`RC-ALGO-RECOMMEND`）。张数只认已立项计量口，禁止把创房档位枚举当张数。禁止把档位 `Get` 原值传给 `Recommend*` / 提交校验 / 超时代选的张数形参，即使形参名与访问器同字；档位→张数映射在调用方（`RC-ALGO-RECOMMEND` / `RC-REC-STEM`）。
   **硬卡**：`OnMsg*` 字段逐字抄本消息已冻结 proto，禁止猜 `mah`。
3. 交下一格走 `ChangeNextStep`；当局结束走 `OnEndResult`。
   **硬卡**：闸门只认需求有没有写改手牌。写了手牌进出 / 换出换入落账：收齐后必须先按座 `DelHands(seat, 该座换出)`，再对该座换入逐张 `AddHand(seat, mah)`，然后才 `Send*S` / `ChangeNextStep`；过程袋 `SetXxxResult` 不能顶 `GetHands`。没写改手牌：禁止 `DelHands` / `AddHand`。禁止看见 Rec/C/S 袋里的 `TMahs` 就改手牌（`RC-STEP-HAND`）。
   **硬卡**：有本层行中配置袋时 `StartStep` 必须 ②。`Execute` 先 `GetContext()->Send*Config`，再调父类。禁止标 ①，禁止用 `SendStartGame` / JSON 顶配置袋，禁止把调用写进 Logic / 换张 / 定缺（`RC-STEP-CONFIG`）。父类 `Execute` 末尾已 `ChangeNextStep` / 已调 `Check*` / 已发本步那只包 → 子类禁止再写 `Execute`；差异写 `Judge` / `Check*Kong` / `JudgeJustPlay`。胡后续打或结束只 override `CheckIsEndGame`，必须并上荒牌谓词。禁止 `GetSvrData()->IsDrawn()`。禁止只写未胡人数。禁止用 `Execute` / `DoActionEnd` 里 `ChangeNextStep` / `OnEndResult` 选路。禁止 `DoActionEnd` 与 `Execute` 互调。操作 Step 交下一格写 `ChangeNextStep(合法座, GetNextStep())`，当局结束写 `OnEndResult()`。禁止按 `GameState::k*` 手写 `JumpToStep`。禁止拿 `GetNextStep()` 当当局结束。流局谓词只抄本步父类头，禁止臆造 Data 口。拓扑不在本步写。禁止 `GetStep` 再调另一只业务口（`RC-STEP-PEER`）。本类禁止 `AddNext`。资格类编号必须写完整，禁止用 `~` / `～` 合并。
4. 本步钩子写在本格，边界点名本步函数；禁止把收分 / 标记 / 推荐写成「细则在别处」。重连只调 `GetContext()->SendSceneOnRelink*`。
   **硬卡**：重连认基类已有的 `OnRelink`。`ZhuangSelfTakeStep` 父类已有 → 本步 ①，禁止再派生、禁止按类名另造平行口。吃碰杠胡听只调 `SendSceneOnRelinkAction`。出牌重连抄 Context 已立项 `SendSceneOnRelinkPlay`。禁止 `SendSceneOnRelinkWait` / `SubPlay` / `Sub*`（`RC-PROTO-RELINK-SKEL`）。只换出口名 = 空 overlay（`RC-INHERIT-P123`）。


### 父类没有副作用才覆写

- `NextTakeStep`：要看摸牌后是否已清漏胡/过手（`AddXunBaseAll`）。父类方法体已经做了，或本玩法不要这段：复用。父类没有这段：才覆写。
- `HuChooseStep`：要看荒庄谓词是否已是 `IsDraw`，海底有人胡是否不算荒庄。父类已经这样，或本玩法不要这段：复用。父类没有：才覆写。
- `TKongStep`：要看是否已在抢杠窗关闭后再入账。父类已经这样，或本玩法不要这段：复用。父类仍在窗口未关时入账：才覆写。
- `ResultStep`：要看分项是否已按规则展开，而不是把公式塞进 `OnResult`。父类已经这样，或本玩法不要这段：复用。父类没有：才覆写。
- 有子窗口/子态的阶段：重连下发对应 `SendSceneOnRelinkSubXxx`。本玩法没有子窗口：不写这一口。
- 判定复用：看父类方法体是否真的执行本玩法副作用；只看同名不算复用。禁止只因这四个 Step 名就覆写。

### 牌局状态栈（kMahState）

- 动作确认后 `AddAllState(kMahState*)` 追加；`GetAllState(0)` 是最新一次，序号越大越旧；`ClearAllStates` 清空，`ResetRound` 时一并清。
- 入栈时机：摸、打、碰、吃、杠、补、胡、过等动作确认之后；被拒绝 / 取消的动作不入栈。
- 判定读法：只关心"最近一次动作"读 `GetAllState(0)`；"是否处于某类动作之后"遍历整栈，禁止假设固定深度。
- 禁止：自造状态值（必须用 `kMahState*` 语义常量）；跨阶段复用旧栈；用数字下标代替语义判断。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `MakePower(TPowers&)` / `kPowerIdPlay` / `SetPlayLimit` / `MsgPlayLmts` / `GetHands` / `GetDanFang` / `GetStands` / `WaitStep::Judge` | 返回 `int16_t` 权位，出牌权 `result & kPowerIdPlay`；`pow` 是容器禁止按位与；手牌 `void GetHands(int16_t seat, TMahs& mahs)` 出参，禁止返回值式；先给出牌权再写限制袋；需求写了打缺 / 缺门限制时白名单手牌进 `hands`、单方进 `dfs`，无缺写空黑名单清袋；听过滤先父类，写了缺门限制再按打出后剩余缺门滤 `wait_infos`；禁止只扫手牌；禁止 `Judge()` 组出牌名单；禁止滤 comb 当限制 |
| `OnMsg*` | 自建阶段解析 / 落袋 / 广播 / 交环只放这里；`HandleMessage` 只对 `msg_id` 转发；按字段 `SetXxxRec`，禁止 Set proto 对象 |
| `DelHands` / `AddHand` | 仅当需求写明改手牌；先 `DelHands` 再逐张 `AddHand`；禁止只 `SetXxxResult` / `Send*S`；没写改手牌禁止调用 |
| `RandomChip` / `MixMah` | 掷骰只 `SetChips`；开牌索引只 `MixMah`；禁止 `RandomChip` 里 `SetFirstAsc` / `SendThrowChip` |
| `GetChips` | 写码：`bool GetChips(std::vector<uint8_t>& chips)` 出参；禁止返回值式；禁止当换张方向字段；需求用骰子分档时换张 Step 可读已落盘快照映射进方向袋；禁止 Chip 块存换张方向；禁止覆盖 `GetChips()`；声明不在本卡 |
| `TComb::mahs` | 牌在 `mahs`；先 `empty` 再 `[0]`；禁止 `.mah` |
| `GetAlgorithm()->Recommend…` / `GetContext()->Send*Rec` / `Send*S` | 按实际职责调用；已冻 Rec 按协议发包，算法推荐仅在已立项时调用；形参与返回值抄邻篇；推荐 / 超时取一个，OnMsg 认全集 |
| `Send*Config` / `StartStep::Execute` | 行中配置袋只在开局 `Execute` 先发再调父类；禁止 `SendStartGame` 顶；禁止只占出口不调 |
| `ChangeNextStep` / `OnEndResult` | 交下一格 / 当局结束；父类 `Execute` 已交环则子类不写 `Execute`；配置袋缺口除外 |
| `CheckIsEndGame` | 续打/结束只 overlay 这一口并上荒牌；荒牌宿主抄父类头，禁止 `GetSvrData()->IsDrawn()`；禁止 `Execute` / `DoActionEnd` 选路或互调 |
| `SendSceneOnRelink*` | 重连只调这个；吃碰杠胡听只调 `SendSceneOnRelinkAction` |
| `SendWaitSeats` / `SendWaitInfos` | 基类已发；系列禁止再发 |
| `GetHuIdx` / `GetSureHuSeat` | 需求写了已胡 / 已结束才用；退出本局时碰杠 `Judge` 也读，不调 `TestHu`；钩子里只读这两口；没写禁止当惯例 |
| `JudgeFeng` / `SetPlayLimit` / `OnResult` / `CheckXxx` | 庄 / 出牌 / 结算编号步骤必须点名；禁止只写执行 / 交环 |
| `GetSvrData()->GetHostChairId()` | 房主座只读这一口；禁止臆造 `IGameInterface::GetMasterChairID` |

## 4. 反例

1. 服务端裁定只写「裁定」，不写合法集怎么取一个。
2. 窗口只留胡、不可过或必须胡写进 `TestHu`；或为消同号把窗口步骤从 Action 删掉。
3. 本步蓝图重写焊环，或把 `CreateStep` / `AddNext` 当本步清单符号。
4. 自建阶段在 Logic 按单号 `GetStep` 转发；或 Step 里 `GetStep` 再调另一只业务口；或给 Context 造 `Submit*`。
5. 已确定算法承接推荐却不调已立项函数，或不发已冻 Rec；或推荐 / 超时代选与提交不认同一合法集；或调用参数、返回值与已立项类型不匹配。
6. 出牌限制写在 `Judge()` 里组名单，不走 `SetPlayLimit`；或把 Play 限制写进 `JudgeDiscard`（那是胡点炮口）；或必先打缺只在 `JudgeJustPlay` 现场算、不按定缺刷新限制袋；或只扫 `GetHands` 不扫 `GetDanFang`；或无缺只 return 留下上一巡黑名单；或听提示不过缺门、打出后仍握缺也出听。
7. 资格编号只用范围符，清单和步骤里看不到完整需求编号；或两篇编号步骤只写「执行 / 交环」，不点名本类入口；或点名入口不带括号、或给本类入口硬加类名。
8. 需求写明改手牌，却只 `SetXxxResult` + `Send*S` 交环、未 `DelHands` / `AddHand`；或需求没写改手牌，却顺手改 `GetHands`。

## 5. RC-*

一类：`RC-STEP-ONMSG`。一类：`RC-STEP-DUTY`。一类：`RC-CHIP-HOOK`。一类：`RC-STEP-LOCAL`。一类：`RC-STEP-CONFIG`。一类：`RC-STEP-HAND`。
