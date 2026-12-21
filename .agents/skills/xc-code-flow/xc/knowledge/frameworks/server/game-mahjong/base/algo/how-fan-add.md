# 番加成与推荐

见对照。

## 1. 对照

- 对照：几个番加成一个点数（`TestFan`）；`InitFanType` 进不进本类清单 / `###`；写码读倍用 `GetFanPoint` 还是 `GetFanMult`；组合展示名是否先看构成基础番开关；已确定归 Algorithm 的推荐函数怎样写；Params 从桌面抄进 `MakeFanFuncParams`；`Recommend*` 体内能不能 `GetSuits` / `GetSvrData`；`Recommend*` 返回值是不是合法集里的一个。
- 不对照：听牌 / 拆牌 / 能不能胡；`IsFanType*`；应付分；吃碰杠 Judge、Result 排序；Step 开窗谁发 Rec；Init 成对表怎么填格子。

## 2. 做法

### TestFan

1. 拆牌 / 听牌用框架 `TestHuEx` / `SepHuStands` / `TestWaitEx`，别再写一套。听是差一张能胡（`TestWaitEx`）。胡是已经胡了：资格 `TestHu` + 加成 `TestFan`。禁止拿听口顶胡口，也禁止拿胡口顶听口。复用基类时详设编号跟牌型 / 听牌基线走，**禁止**占用番型编号。
    **硬卡**：禁止把 `IsFanType*`、打架表、`InitFanType`、`TestHu` 写进 Algorithm（含清单符号列 / `###`）。互斥总则编号挂 `TestFan`。禁止用番型编号去标 `TestHuEx` / `MakeFanFuncParams`。禁止声明 `TFanFuncParams` 派生名当入参类型。
2. 几个番加成一个点数：`Algorithm::TestFan(TFanFuncParams*, TFanCnts&, int64_t& point)`，`point` 是封顶前番点，不是单份分数。详设抄冻结表完整枚举名，禁止字面 `kGftid*`。写码读倍用本类 `GetFanPoint(ftid)`（Init 登记后的番倍）。禁止另造 `TestFan(THuParams&)` / `CalcFanPoint`。哪些番不能同时计，开局 Init 的 `InitFanType` 登表（层跟详设落点；`RC-INIT-FAN`），`TestFan` 按表裁，别在 Algorithm / FanType 再登一遍。互斥总则编号进 `TestFan` 清单，并与 Init 已写的成对表同一批对；禁止只在一边写政策句。
    **硬卡**：Algorithm 没有 `GetSvrData` / `GetSvrCfg`。`IsFanOn` / 桶累乘 / `TestFan` 取某番倍只认 `GetFanPoint(ftid)`。禁止 `GetSvrCfg()->GetFanMult`。创房 `GetFanMult` 只在 Config。互斥总则必须 Init 成对表与 `TestFan` 清单同一批，禁止只写一边（`RC-INIT-FAN`）。
    **硬卡**：结算类强制触发某展示加倍项（牌墙未到最后一张）时，`MakeFanFuncParams` 把同一过程标记填进基类字段，供谓词与本口消费。互斥总则编号在 `TestFan` 清单逐条写完整需求编号（三位数字）；禁止收成一行自造号；禁止用 `~` / `～` 把多号并成区间。Algorithm 步骤与禁令不要出现 `IsFanType*` 字面；划界写「谓词归 FanType」。
3. 能不能胡写在 `HuStep::TestHu`，不在本类（`RC-HU-TESTCHECK`）。吃碰杠走各 `*Step::Judge` + `MsgPower.combs`，别在这边新开一套。行中即时分 / 流局附加 / 转移走产生该事件的 Step 已有虚函数，不要在本类长应付 `Calc*`。
    **硬卡**：禁止在本类长应付 `Calc*`；禁止把 `TestFan` / `CountFanPoint` 当总分封顶。禁止另造 `CalcFanPoint`。禁止仅 `IsHu` 薄包装交差；禁止 server 再抄一套 `TestFan`。
### Recommend

1. 先按需求和基线判断是否有推荐、由谁承接；只有确定由 Algorithm 承接时才立项推荐函数。`MsgXxxRec` 或字段名不能单独决定业务职责。已立项的函数写完整返回值、名称和形参，清单与标题同字；协议只核对已决定的接口。
    **硬卡**：`RecommendXxx` 只返回推荐结果，禁止本函数改 Data / 发包（`RC-ALGO-RECOMMEND`）。已确定由 Algorithm 承接时 Step 调已立项函数并按协议发包。入参是调用方取出的快照，禁止只收 `seat` 再取桌面，禁止把 `GetSvrData()` / `GetSvrCfg()` 当入参。函数体内同样禁止 `GetSvrData()` / `GetSvrCfg()` / `GetSuits()`。禁止写「推荐以算法为准」交差；必须点名清单已有完整函数名。
    **硬卡**：`RecommendXxx` 的返回值必须是本阶段提交合法集里的一个。合法集只抄需求对本阶段 C 跳已经写下的约束（全集）。Recommend 只从中取一个做提示，禁止另造选法。`OnMsg*` 校验的是提交是否落在全集，禁止把 Rec 已发值当成唯一可提交项。本口仍只返回，禁止改 `GetHands` / 发包（`RC-ALGO-RECOMMEND`）。
2. 只返回推荐结果。禁止本函数再算或再返回换张方向。换张方向不在 `Recommend*`。写码实现 / 调用必须与已落盘 `###` 签名同字（参数个数、出参、返回值）。标题里已写成引用的出参必须抄 `&` 与定宽类型，禁止改成值参或另一种整型；禁止给入参加 `&`。禁止按「推荐就是返回牌组」改签名。张数只认已立项计量口，禁止把创房档位枚举当张数。框架没有推荐虚函数时按已确定的归属新增，不改 `mah_frame`。具体入参类型看已有签名。禁止为迁就 `GetHands` 改已立项类型；手牌与已立项类型不同时转换在调用方，本函数只收已立项类型。调用方接收类型、写入袋类型都抄已立项签名，禁止猜成某一种固定转换。
3. **硬卡**：系列共用的推荐写系列 Algorithm；系列 Step 只调系列 Algorithm，禁止 include 玩法头再转玩法类。玩法只补独有参数。
### Params

1. `class CommonGameAlgorithm : public Algorithm`；玩法默认空 stub。默认用基类 `TFanFuncParams`。本类**不定义**番专用字段、不统计番。**硬卡**：`HuStep` / `WaitStep` 栈上基类 `TFanFuncParams`，框架不调工厂。**禁止**再写 `NewFanFuncParams`（不是换落点，这条调用链用不上）。`MakeFanFuncParams` **先**调父类抄基类字段，再把过程标记填进基类已有字段，然后 `return`。**禁止** `dynamic_cast` 派生失败就 `return false`（对象本就是基类）。禁止改 `mah_frame`。
2. 判番入参就是栈上基类。系列方法先 `dynamic_cast<CommonGameAlgorithm*>`（或 Step 的 `DEFINE_*_ACCESSORS`）。**禁止**对 `GetAlgorithm()` 基类指针直调系列独有 setter。过程标记（庄、杠后紧接、海底末张）在 `MakeFanFuncParams` 填进基类字段，不在 `TestHu` 里展开。**禁止**谓词 `static_cast` 到系列扩展 Params（越界）。
3. 有 `TestFan` override 时：胡资格写在 `HuStep::TestHu`，不在本类（`RC-HU-TESTCHECK`）。**禁止** `CountFan` 后再 `CountFanPoint` 盖掉点数。
4. `TestFan` 需互斥 / 叠加才 override。拆牌 / 听胡用基类。Result 里不要内联听牌。四段是**写法**（登记桶 / 组合只 push ID / 叠加桶 / 表裁 + 表表达不了的后处理），不是必须存在的成员名。默认认基类 `ftids_` / `CanCon` / `TFanFuncParams` 已有字段。`sorted_basic_` 只系列已经有才用。已登记组合档就必须合成，不要空跳过。
    **硬卡**：已登记组合档必须合成，禁止 Phase2 空跳过。组合展示名须其构成基础番开关开才 `push` 该组合 ID；关则不合成。构成关系看需求。禁止只判结构命中就 push。禁止表一套、if 再写相反一套。禁止抄脚手架「基础段两两打架」全家桶。禁止 Result 里自己听牌。
   - Phase1：已登记基础番写入桶
   - Phase2：只 `push` 组合 ID；裁剪走 Phase4
   - Phase3：叠加桶；叠加改走结算叠乘时，Init 显式清空叠加并注明
   - Phase4：按已登的表 `CanCon` 裁；表表达不了的（降档之类）才允许裁完后再处理

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `TestHuEx` / `SepHuStands` / `TestWaitEx` | 拆牌 / 听牌，用基类 |
| `TestFan(TFanFuncParams*, TFanCnts&, int64_t&)` / `TFanFuncParams` / `MakeFanFuncParams` / `GetFanPoint(ftid)` | 加成入口；`point` 是封顶前番点，不是单份分数；先调父类再补字段；写码读倍 `GetFanPoint`；禁止 `GetSvrCfg()->GetFanMult`；禁止 `TestFan(THuParams&)` / `CalcFanPoint` |
| `RecommendXxx` | 仅已确定由 Algorithm 承接时立项；§1 与 §2 同字，写完整形参与返回值；返回合法集中的值；入参是快照，不发包、不改手牌 |
| `GetAlgorithm()->Recommend…` | 只点名清单已有函数；禁止本类现算 |
| `TFanFuncParams` | 默认且唯一入参；禁止 `NewFanFuncParams` 工厂；禁止派生 `static_cast` |
| `CanCon` / `ftids_` | Phase4 裁表 |
| `HuStep::TestHu` / `CheckHu` | 资格 / 记胡，不在本类 |
| `Calc*` 应付 | 不在 Algorithm |

## 4. 反例

1. 已确定算法承接却只交 `TestFan`，或标题只留 `Recommend*`、不写完整签名，或只在正文点名而未声明；或返回换张方向、擅改已立项签名、返回值与写入袋类型不匹配。
2. `Recommend*` 只收 `seat` 或体内 `GetSvrData()` / `GetSuits()` / `GetSvrCfg()` 再取桌面。
3. `Recommend*` 另造一套选法、返回值过不了本阶段提交校验；或把 Rec 已发值当成唯一可提交项。
4. 系列 Step include 玩法头，转成玩法 Algorithm 再调推荐。
5. `NewFanFuncParams` 当工厂，或谓词 `static_cast` 到系列扩展 Params。
6. 已登记组合档 Phase2 空跳过；只判结构命中就 `push` 组合 ID、不看构成基础番开关；互斥只写 Init 或只写 `TestFan`；清单用区间或自造号代替互斥总则号；总则不展开成 ident 对。
7. Result 里自己听牌；本类长应付 `Calc*`；把 `TestFan` 当总分封顶；另造 `CalcFanPoint`。
8. 用番型编号去标 `TestHuEx` / `MakeFanFuncParams`；仅 `IsHu` 薄包装交差。

## 5. RC-*

一类：`RC-FAN-WELD`。一类：`RC-ALGO-RECOMMEND`。
