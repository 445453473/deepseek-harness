# 开局焊环与组墙

见对照。

## 1. 对照

- 对照：环上创建谁、边怎么焊、墙怎么组、番怎么挂；默认焊环全序；步骤链只写前后 Step；`WaitStep`；可选听牌 / 明牌锁定类别名 / 变体是否复用 `WaitStep`、何时另建独立窗口 Step、还是被误当新动作塞进闭集；步骤链已列、对账单没有这一行算不算未产出；`ZhuangSelfTakeStep`；②/③ 入口格（标题可带 `Step`）；主清单只占独立 Step；焊装与行牌钩子可同号但格子只写 `CreateStep` / `AddNext`；`派生依据` 抄焊层对账单；`InitFanType` 逐对 `AddFanFanRep`；`InitData` 必须调 `InitSuits`；`InitData` 读 `IGameInterface::GetSvrCfg()` / 系列 Config 口怎么转型；父类房数口 `GetSuitCount`。
- 不对照：各 Step 的 `Judge` / `Execute` / `MakePower` 钩子正文；`TestHu` / `OnResult`；JSON 怎么 parse；CMake 怎么挂。标题带 `Step` 的格子仍是 Init 入口格，必须写；禁止把钩子正文写进这格，也禁止因为标题带 `Step` 就把这组格子整组删掉。

## 2. 做法

### 焊环三轴

1. 四个口都要 `SetGameInterface`，禁止漏焊 AI / scenario。焊环 / `CreateStep` / 组墙 / 挂番只写 Init，禁止写进 Logic。
   **硬卡**：`InitBase`：`GetContext` / `GetDragonMah` / `GetAIModelLogic` / `GetScenarioLogic` 均 `SetGameInterface(gi)`。玩法无差异 → 空 stub。
2. Step 写在哪一层，串环就创建哪一层的类。写在系列，就创建系列那个类。
   **硬卡**：已经 override 的层必须 `CreateStep` 该层类，禁止跳层焊框架父类。`CreateStep` 只用清单「系列类」；玩法无独有环 / 钩差异时玩法类空。禁止因磁盘已有 common 脚手架改焊玩法类。
   **硬卡**：`CreateStep<T>` 按 `T::GetStateEnum()` 入表；同一 state 只能建一只，后建的会覆盖并释放前一只，链上还握着被释放的指针。没改 `GetStateEnum` 的子类，`CreateStep` 建的就是这只子类，用它换掉父类，只建这一只。禁止父类和子类各建一只，也禁止两只返回同一 state 的类各建一只再一起挂进 `AddNexts`。环上要再多一只对象，那一只必须是另一个阶段、另一只 state。同一阶段里的差别只留在这一只的 `Judge` / `MakePower`。
3. 清单填法：独立阶段必须占全表一行，禁止只写成焊装 FN。一行只写一个 Step；阶段总称（行牌循环等）不是 StepKey。展开键是 StepKey，必须以 `Step` 结尾。主清单只列独立 Step。
   **硬卡**：禁止用 `CommonGame*` 当详设文件名 / 展开键。展开键是 StepKey，必须以 `Step` 结尾（如 `ActionStep`），不是 `CommonGameAction` / `CommonGamePlay`。整场出口、组墙、挂番禁止占主清单行。StepKey 禁止空 / `—` / `-`。无框架 `*Step` 的已冻结阶段宏必须占行，策略调整或新增，禁止标 ①（`RC-INIT-WELD`）。
4. 详设 §2 蓝图只给焊装表每个 ②/③ 具名类各写一组 `###`，① 不写蓝图；每格写全 = 本组 `CreateStep` + Init 入口差异。焊装表是 `AddNext` / `AddNexts` 唯一出处。行牌钩子正文禁止进本格（`RC-INIT-WELD`）。

### 自建与默认图

1. `TakeFirstStep` 后必须挂 `ZhuangSelfTakeStep`（默认 ①）。`TakeFirst` 只发每人 `first_count - 1`。`take_first` 的唯一后继必须是 `zhuang_self`。
   **硬卡**：禁止把庄家第 14 张写进 `TakeFirst` 然后跳过本步。`派生依据` 写 `ZhuangSelfTakeStep::Execute`。禁止用 Relink 出口改名当派生依据。开局自建只焊在 `zhuang_self` 之后、入刚摸完之前，有几步、叫什么照抄步骤链。禁止 `take_first` 直接焊自建，禁止把自建插进 `take_first` 与 `zhuang_self` 之间（`RC-INIT-BANKER-TAKE`）。

   **硬卡（定庄前自建阶段）**：需求明写「开局准备 → 自建阶段 → 定庄」（如开局准备后的独立选值环节）时，按需求顺序焊在 `start → zhuang` 之间，该阶段必须独立占阶段宏并配 `Rec` / `C` / `S` 三跳；禁止把这段塞进 `StartStep`、禁止并进 `zhuang`、禁止因「默认环没有」就不焊。需求没写前置阶段时，默认环仍是 `start → zhuang`，禁止自行插入。
2. 默认焊环用下图阶段名，定庄用 `zhuang`（`ZhuangStep`），禁止另造同义名或写成玩法类实例。财神步骤受 `GetIsJoker()` 控制：为真才 `CreateStep<JokerStep>` 并把 `joker` 接入前后边；为假则不建该步骤、前后步直接相连，禁止关闭时仍建步骤让它空等。做牌同理受 `GetIsGod()` 控制。具体财神牌面与翻牌方式按本玩法 Config 与需求确定，焊环只担保步骤存在性。系列阶段按本系列实现与需求确定，禁止把补杠入账等玩法阶段当作框架固有阶段。
   **硬卡**：是否需要扩展状态、消息与重连，按该阶段实际职责及系列协议确定；没有玩家窗口不等于没有阶段状态。`WaitStep` 是基类听，默认要焊，用来计算听牌。没有报听提交时不另开 `MsgWaitC`。步骤链只列 Step 名与每步前后步，不写落点 / 派生 / 类层。顺序链「后一步」填唯一后继（`from->AddNext`）。进 hub 的「后一步」写成 `action {闭集}` / `hu_choose {闭集}`（`from->AddNexts(hub, {闭集})`）。Action / HuChoose 只当 hub：清单仍占一行供 `CreateStep`，前一步 / 后一步填 `—`，禁止当 from，禁止把闭集写在 hub 自己的后一步。结算只当候选时后一步填 `—`；听不是终点，后一步写 `action {play}`。
    ```
    start → zhuang → chip → [specf →] mix_card → [其它开局阶段 →] take_first → zhuang_self
                                                              ↓
                                    action {play, c_kong, t_kong, hu, wait}

    next_take / self_take → action {play, c_kong, t_kong, hu, wait}
    play → action {pung, m_kong, hu, next_take}
    pung → action {play, c_kong, t_kong, hu, wait}
    m_kong / c_kong / t_kong → action {hu, self_take}
    hu → result（基线直连且只结束）
    hu → hu_choose {next_take, result}（需要继续）
    action / hu_choose / result ：后一步 —
    wait → action {play}
    ```
    `[specf]` 只在做牌配置开时焊（`GetIsGod()`）；关闭时跳过做牌，好友房仍接洗牌，再接已启用的开局阶段和发牌。无开局自建则 `zhuang_self` 入刚摸完；有则 `zhuang_self →` 自建按链串完再入刚摸完。禁止把自建插到 `take_first` 与 `zhuang_self` 之间。胡后仅结束且基线直连 Result 时沿用直连。听进不进环只认已冻结步骤链：链上有 `wait` 行或刚摸完 / 碰后花括号含 `wait` → `CreateStep` `WaitStep` ①；没有则不创建。禁止为裁听去读 spec。禁止把 `Wait` 焊成打牌响应窗。`SetFirstStep(start)`，有结算则 `SetResultStep(result)`。步骤链中的 Action / HuChoose 只当 hub，清单仍是独立 Step：②/③ 必须有 `CreateStep<系列类>` 行。格子只写 Init 入口差异，不要写已胡裁权 / 有胡不可过 / `GetPowerAndCombs` / `CheckIsEndGame`。胡后 hub 的 ① 依据写 `HuChooseStep::CheckIsEndGame`，禁止写 `Execute`。清单 StepKey 与系列类不同名时写成 `### ActionStep / CommonGameAction`。
   **硬卡**：步骤链已写出的自建 / 听照抄步骤链，不是「写进默认图」。边行符号填 from 的类；禁止只写 `play->AddNexts(action, {…})` 交差；禁止把 hub 的 `ActionStep` 填进边行还省略格子。

### InitStep

1. 玩法无环差异时 `GameInit` 不要 override；环不一样必须在系列 `InitStep` 整段重焊。第二款只换玩法这一个，别把整条环再抄一遍。
   **硬卡**：禁止先调父类 `InitStep` 再 `AddNext` 插针。系列仍留 Chip / Joker、或默认听没焊 `WaitStep` = 脚手架，必须改 `common_game_init`，禁止把整段重焊写进 `GameInit`。系列 Init 读系列 Config，禁止打开玩法配置。
2. 表外不留未焊的 Chip / Joker；有听必须焊 `WaitStep`；禁止 `fc` 完还留脚手架；环禁止只焊到 TakeFirst。首行 `DelAllStep()`；创建后 `SetFirstStep` +（有结算环时）`SetResultStep`。用 `CreateStep<T>(gi)`，不要手写 `new` + `AddStep` 再 `delete`。`CreateStep<T>(gi)` 要求 `T` 已有 `T(IGameInterface*)`；系列派生（含 `Wait`）框架父类没有这只构造时本类必须补，禁止无参。按焊装表整段覆盖的是系列 `common_game_init`，不是玩法 `game_init`。好友房焊装表保留默认洗牌，需求写「不写洗牌道具」也保留；洗牌不是框架 Step，禁止复用其它系列的洗牌类。其余 `CreateStep` / `AddNext` 按表执行。
   **硬卡**：表外不留未焊的 Chip / Joker；有听必须焊 `WaitStep`；禁止 `fc` 完还留脚手架；环禁止只焊到 TakeFirst。
3. `CreateStep` 写详设「系列类」列的类名（与 `CreateStep<T>` 同一串）。Step 源文件由写码步建，本步不因类文件尚未落盘而停、禁止搜 CMake 找类。`CreateStep` 之后按调用焊边。脚手架里有类文件，边仍必须按调用焊；禁止因为磁盘上有类就把边当已焊好。Init 详设在各 Step 详设**之后**落盘。焊哪一层只认注入的焊层结论，本步禁止自判某只要不要派生、禁止读 `Judge` / `Execute` 钩子正文。
    **硬卡**：对账单策略列是「未产出」= 该行详设没落盘，停手报缺，禁止先焊。步骤链已列、对账单没有这一行：基类 Step 按 ① 焊（听 = `WaitStep`），禁止当未产出空回。边怎么焊仍认已冻结步骤链 + 闭集，与该结论无关。
### 闭集和边

1. 进 Action / 胡后只准四套闭集，禁止多条边抄同一串，禁止焊回 Action。进 Action / 胡后的边按**牌面状态**闭集焊，不按阶段名发明第 5 套。清单「下一跳」只描述顺序链，**不决定花括号**；写了「焊装花括号（庄家先打）」这类中文，括号里的字不算候选。对不上闭集 → 先改本卡加一类，禁止现场造 `play_hub` / 把互斥改成唯一后继链。谁走到 hub，谁带上这一次的候选：`from->AddNexts(hub, {候选})`，from 不能是 hub。Play 进环只靠刚摸完花括号里的 `play`，禁止为「Action 下一跳是 Play」再焊一条。花括号里的每项都是引擎能跳的下一步。本玩法没有的动作从花括号里删（没吃别写 chow，没听别写 wait）。表外 `Wait` = 听。闭集只有下面四套：
   - **刚摸完**：手里多一张、别人没刚出牌。下家摸、杠后补摸、顺序链走完入环（无自建阶段 = 庄家补摸结束；有则最后一个自建阶段结束）。换张 / 定缺 / 以后再加的阶段都算这一套，不另起花括号。`from->AddNexts(action, {play, c_kong, t_kong, hu, wait})`。禁止裸 `AddNext(action)`，禁止收成 `{play}`。禁止 `TakeFirst` 当刚摸完 from。没听删 `wait`。
     **硬卡（可选听牌 / 明牌锁定类变体复用 `WaitStep`，`RC-INIT-WAIT-REUSE`）**：逐回合听牌判定的差异按需求 overlay `WaitStep`，起手独立选择窗口按其实际职责建阶段（`RC-STEP-WAIT-PICK`）。关联的子决策按需求确定顺序与候选集合，禁止仅靠 `GetStep` 直跳代替焊边。
   - **刚打出一张**：这张已经出去了，轮到别人抢。`play->AddNexts(action, {pung, m_kong, hu, next_take})`。禁止改写成 Play→Wait→Action。禁止花括号只写碰杠胡，再另写「无人响应再回 next_take」。禁止 `AddNexts(CommonGameAction, {PungStep, MKongStep, HuStep})`。禁止 `action->AddNexts(play, {play})`。
   - **刚宣告杠**：先给别人抢杠胡。`m_kong` / `c_kong` / `t_kong` 均 `from->AddNexts(action, {hu, self_take})`。禁止只写 `{hu}` 再另写「无人抢回 self_take」。这一行只焊抢窗，**不**在焊装里写杠分；入账等窗口关闭且无人抢。
   - **胡后**：按基线和需求选择直连或分支。仅结束且基线直连：`hu->AddNext(result)`；基线使用 hub 且仅结束：`hu->AddNexts(hu_choose, {result})`；需要继续时：`hu->AddNexts(hu_choose, {next_take, result})`。续打默认 `next_take`，需求写明别的续打步才换。**禁止**焊回 Action。禁止把互斥出口写在 `hu_choose->AddNext` / `hu_choose->AddNexts` 上。
   **硬卡**：`next_take` / `self_take` 必须写进花括号；旁边「无人响应再回」不算焊上。清单「下一跳」中文不决定花括号。禁止 Play→Wait→Action；打牌响应窗是刚打出花括号里的 `next_take`，不是 `WaitStep`。禁止现场造第 5 套 `play_hub`。顺序链唯一后继必须 `from->AddNext(后继)`。刚摸完只焊在链走完的 from。禁止发牌 / 中间自建 from 焊刚摸完 `AddNexts` 当进入边。有继续禁止只焊 `{result}`。
2. `AddNext` 只记一条。互斥用 `AddNexts`。不要为阶段开/关再焊第二条。每个进环的 Step 必须先有 `CreateStep<T>` 行（T = 清单「系列类」，① 用框架类名），再允许它当 from / hub 出现在边上。边行不能代替创建行。
    **硬卡**：`AddNext` 只记一条；禁止同一源焊两次；禁止用第二条 `AddNexts` 焊开关；禁止 `action->AddNexts(play, {play})`。`AddNexts` 第二参写显式 `std::vector<Step*>{...}`，禁止依赖 initializer_list 隐式转换。
3. 清单「下一跳」只写开启时唯一后继（顺序链）。互斥分发行（进 Action / 胡后）下一跳填空或「焊装花括号」，**禁止**填单个候选 Step，也禁止在「焊装花括号」后面用中文改候选。可关阶段仍占一行、串在链上；未走完时下一跳禁止填「焊装花括号」。上游不要写成 `A` / `B`，也不要只因为下游可关就标 ②。禁止把闭集互斥改写成链：Play→Wait→Action、自建阶段→Play、HuChoose 当 from。禁止把顺序链改写成刚摸完闭集。
4. 焊环用到哪个 Step 头，那个收头的 include 里就得有。收头 include 在全部 Step 源文件落盘后收口写齐；Init 本步不因头未齐改 `CreateStep` 类名。轮庄、打满局数不焊进当局环，整场出口在 Logic。杠三型、摸两座、Action 按类各 `CreateStep` 一次，不要焊一个笼统类。同一 state 不因算法差别再加一只。
    **硬卡**：定庄 / 骰子 / 发牌 / `SendJoker` 禁止写进 `StartStep::Execute`。收头 include 漏了：回头补 include，禁止改 `CreateStep` 类名，禁止当成框架 API 变了。杠三型、摸两座、Action 按类各 `CreateStep` 一次。门风 / 入座业务禁止写进 `StartStep::Init`（`RC-STEP-INIT`）。

### 组墙挂番

1. `InitSuits` 不是 Step，禁止 `CreateStep`；先 `SetWallAll(0)`，每个花色只加一次 COUNT 再逐张 `AddAllMah`。组墙按本系列 spec 牌张构成，`WallAll` 对齐总张数。花色数量只裁数牌，不要抄地区花色表。创房要求开局整副牌少一门时，在 `InitSuits` 按该开关少加这一门，`WallAll` 跟着减。对局中才限制某人手牌的，不在这里裁。每个入墙花色先 `AddWallAll(DEF_*_COUNT)` 一次，再逐张 `AddAllMah`，并 `AddShunGroup` / `AddKeGroup` / `AddKongGroup`。
    **硬卡**：spec 写「不使用」的牌类必须带需求编号写进 `InitSuits`（不入墙）。禁止只 `AddWallAll` 不 `AddAllMah`；禁止一个循环加两种花色 COUNT。玩法无组墙差异 → 不要 override `InitSuits`，`InitData` 仍必须调。
2. 挂番格必须逐个写出 `AddFanType(完整枚举名)`；冻结清单每一行（含过程加倍 / 结算加倍）都要一条，禁止只挂结构基础。ident 与已冻结名单逐字相同。焊装在边之后必须追加组墙行、每个冻结 ident 一行 `AddFanType`、`InitFanType` 成对调用。`InitSuits` / `InitFanType` 不是 Step，禁止进主清单 StepKey，符号用 Init 类。`InitAlgorithm` 内部：`Algorithm::Init` → `AddFanType` → `InitFanType`。不要平行入口 `RegisterAllFans`。关则不挂还是关则裁，看需求。组合番只禁并入番，禁止现场推谓词是否互相蕴含。
    **硬卡**：禁止留下 `Xxx` / 星号。禁止写「抄 FAN 表 / 全挂 N 个 / 从甲至乙」。`AddFanFanRep` / `AddFanFanCon` 的两端必须写冻结表完整枚举名；禁止短名 `Rep(PengPengHu, PingHu)`，禁止留下 `A` / `B` / `Xxx`。成对表行必须带与 `TestFan` 清单同一批互斥总则编号字面；禁止只写被裁组合番的号。番类「基础番只取最高」必须把冻结清单里每一对结构基础 ident 写成 `AddFanFanRep(完整枚举, 完整枚举)`。禁止只登几对具名升级。禁止格子只写「两两 / 登完 / 政策句」。过程加倍 ident 与天地 ident 禁止进「基础只取最高」黑名单。天地只登天↔地一对。禁止用「不与任何番叠加」顶成对表。
    **硬卡**：禁止把 `InitFanType` 写进 FanType；禁止按枚举区间扫全表；禁止只写政策句留给写码展开。扩展番开关必须在 `AddFanType` 或裁命中集时读 `GetXxx`，禁止只填配置袋。`SetFanFanFlag(0)` 走 `AddFanFanCon` 白名单；`SetFanFanFlag(1)` 走 `AddFanFanRep` 黑名单。未登组要并存时必须用 `1`。**禁止** `SetFanFanFlag(0)` 却只登 Rep。死倍 / 默认档禁止在 Init `SetFanMult`；只在 Config `InitConfigByBox` 填。Init 只挂 ident 与互斥对。
3. `InitData` 必须调用 `InitSuits(gi, GetSuitCount())`（或先调父类且父类已调）。有听则 `SetWaitHuFan` 认需求，默认开。禁止系列再发明听开关口。Init 把配置值 `Set` 进 Data。覆盖框架默认的运行时常量禁止在本入口每局再 `Set`（`RC-DATA-RESET`）。
    **硬卡**：禁止只写组墙格子、入口不调（`RC-INIT-SUITS`）。禁止 Data 方法回头 `GetSvrCfg`（`RC-DATA-CFG`）。`IGameInterface::GetSvrCfg()` 返回 `BaseConfig*`。系列独有访问器必须先 `dynamic_cast<CommonGameServerConfig*>` 再调。禁止对基类指针直调。Step 的 `DEFINE_*_ACCESSORS` 已转型，禁止照抄 Step 写法（`RC-CFG-CAST`）。父类已有 `GetSuitCount`，禁止另造平行名读房数。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `CreateStep<T>(gi)` | 含 ① 都要；不要 `new` + `AddStep`；②/③ 还要 §2 格子；`T` 必须有 `T(IGameInterface*)`，框架父类没有则本类补 |
| `GetStateEnum()` / `AddStep` | `AddStep` 以 state 为 key；同 state 只能一只；重复 `CreateStep` 会覆盖并释放前一只 |
| `XxxStep::Execute` / `派生依据` | 逐字抄焊层对账单该行；复用本行 `XxxStep::Method`；禁止需求编号 / 序 / 空 |
| `ZhuangSelfTakeStep` | 发牌后庄家补摸；默认 ①；后继是开局自建或刚摸完 |
| `### ActionStep / CommonGameAction` | 清单落点 ② 的 Action 这一行，Init 详设 §2 用这串当标题。这格只写怎么 `CreateStep`、怎么入环。焊边写在焊装表，不要写进这格 |
| `### PlayStep` / `### NextTakeStep` | 其它 Step 的 Init 格子同样只写创建和入环，不要写该步 `Judge` / `Execute` / `MakePower` 正文 |
| `DelAllStep` / `SetFirstStep` / `SetResultStep` | 重焊起手；有结算环必须挂 Result |
| `AddNext` / `AddNexts` | 一条边 vs 互斥分发；from 进 Action / HuChoose 必须带候选花括号；hub 自己后一步填 — |
| `InitSuits` / `SetWallAll` / `AddWallAll` / `AddAllMah` | 组墙；`InitData` 必须调 `InitSuits(gi, GetSuitCount())`；COUNT 之后必须填牌池；不是 Step |
| `AddShunGroup` / `AddKeGroup` / `AddKongGroup` | 组墙时按花色登组；禁止省略 |
| `AddFanType` / `InitFanType` | 每个冻结 ident 一条 `AddFanType(完整枚举名)`；互斥在 Init 的 `InitFanType` 成对列出（层跟落点；`RC-INIT-FAN`）；禁止写进 FanType；禁止写进 Algorithm；禁止 `RegisterAllFans` |
| `SetFanFanFlag` / `AddFanFanRep` / `AddFanFanCon` | `0`+Con 白名单 / `1`+Rep 黑名单；两端写完整枚举名；未登组并存必须 `1` |
| `CommonGameInit::InitStep` | 首款焊环写这里；禁止改写 `GameInit::InitStep` 交差 |
| Chip / Joker / Wait | 表外不留未焊脚手架；Wait=听，默认焊；禁止焊成打牌响应窗 |
| 刚摸完 / 刚打出 / 刚宣告杠 / 胡后 | 进 Action、胡后分支闭集；胡后直连或分支按基线与需求确定 |
| `IGameInterface::GetSvrCfg()` | 返回 `BaseConfig*`；系列口先 `dynamic_cast<CommonGameServerConfig*>` |
| `GetSuitCount` / `SetSuitCount` | 父类房数口；禁止另造平行名 |

## 4. 反例

1. 在 Logic 里焊环 / `CreateStep` / 组墙 / 挂番。
2. 明暗补焊成一个 `KongStep`；下家摸和杠后补焊成一个 `TakeStep`；或同一 state 建两只 Step，再用已被覆盖的那只焊边或记账。
3. 进 Action 裸 `AddNext`；环只焊到 TakeFirst；发牌 / 中间自建 from 焊刚摸完 `AddNexts` 当进入边；跳过 `ZhuangSelfTakeStep`；需求没写却改默认焊环；或把默认链写成某只玩法类实例；胡后焊回 Action；或把胡后出口写在 `hu_choose->AddNext` 上；或有继续却只焊 `{result}`。
4. 把 `InitSuits` / `InitAlgorithm` 写成 StepKey；或 `InitData` 漏调 `InitSuits`。
5. 挂番格写「抄 FAN 表 / 全挂 N 个 / 从某 ident 至某 ident」，不逐个写 `AddFanType(完整枚举名)`；或互斥总则只登几对具名升级、不逐对写出 `AddFanFanRep(完整枚举, 完整枚举)`。
6. `SetFanFanFlag(0)` 却只 `AddFanFanRep`（未登组本该并存，变成全家互斥）。
7. Init 格子写 `JudgeDiscard` / `MakePower` / `GetPowerAndCombs` / `TestHu` / `CheckIsEndGame` / `RandomChip` / `MixMah` / 换牌方向；或为填满空行把焊装闭集再抄一遍；或把续打写进 Hu 格子；或 HuChoose ① 的依据写 `Execute`。
8. 把「报听」别名 / 变体塞进「刚摸完」花括号当第 6 项，或另起第 5 套闭集，或另建不继承 `WaitStep` / 不进 `GetPowerAndCombs` 的独立 Step；把它紧随的子决策前一步写成 `action` 而不是那个具体触发它的 Step；或把强制绑定的父子决策单元拆成两个独立终点，让子决策能被单独重新进入，或单元没走完就已经能回 `action` 闭集选别的候选。

## 5. RC-*

一类：`RC-INIT-WELD`。一类：`RC-INIT-SUITS`。一类：`RC-INIT-FAN`。一类：`RC-INIT-BANKER-TAKE`。一类：`RC-INIT-WAIT-REUSE`。
### 硬卡：先对照现有 Init 再焊环

- 焊环前只准读 `code_root` 现有 Init 与步骤链（禁止外部仓库）；现有链上的 Step、顺序与已存在的模式分支必须保留，只补需求差异。是否有金币场按基线事实与需求确定，本卡不预判。
- 禁止只按某一默认链少焊；缺环以现有实现为准，不得自行判定“不需要”。
- 具体玩法的 Step 清单不在本卡列举，按基线事实、需求和注册/绑定输入确定。
