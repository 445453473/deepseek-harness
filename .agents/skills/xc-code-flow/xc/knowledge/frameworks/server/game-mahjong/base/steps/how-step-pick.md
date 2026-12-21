# Step 选类与文件名

见对照。

## 1. 对照

- 对照：场景用哪个基类；可选听牌 / 明牌锁定类动作选 `WaitStep` overlay 还是独立 Step；StepKey；§2 标题抄谁；源文件名；本层收头 `include_*_com.h` 路径；ctor `SetName` 走 `GetStateName()` 还是字面量；有系列派生还要不要重写 `Init` / `Execute` / `DoActionEnd` 等口。
- 不对照：`Judge` / `Execute` / `MakePower` 钩子怎么写；需求落哪张入口表；`AddNext` 焊哪几条边。

## 2. 做法

1. 先按场景选基类。吃用 `ChowStep`；胡后需要分支时选 `HuChooseStep`，只有结束且基线直接接 Result 时沿用基线。杠要挂三次，禁止对调字母。
   **硬卡**：`MKong` / `m_kong` = 直杠，`CKong` / `c_kong` = 暗杠，`TKong` / `t_kong` = 补杠。场景表、清单、类名必须同这一套（`RC-STEP-IDENTITY`）。
   **硬卡**：步骤单元不预制名单。名字由焊环步骤链已有的 Step 推出：`UNIT-S-` 加上去掉下划线后的大写（`tkong` → `UNIT-S-TKONG`，`banker_level` → `UNIT-S-BANKERLEVEL`）。没有独立步骤的能力挂到步骤链里已经写着该原卡的步骤上，禁止按能力名另建单元（`RC-UNIT-FROM-STEP`）。配置、番型、数据、定义这些非步骤落点不在本卡展开。

| 场景 | 基类 |
| --- | --- |
| 开局 / 定庄 / 投骰 / 发首牌 / 结算 | `StartStep` / `ZhuangStep` / `ChipStep` / `TakeFirstStep` / `ResultStep` |
| 翻财神 | `JokerStep`（**唯一**能 `SendJoker` 的） |
| 做牌 | `SpecfHandStep` |
| 摸牌 | `NextTakeStep` / `SelfTakeStep` / `ZhuangSelfTakeStep` |
| 出牌 / 听 | `PlayStep` / `WaitStep` |
| 多路动作 | `ActionStep`（只管分发） |
| 吃 / 碰 | `ChowStep` / `PungStep` |
| 明杠 / 直杠 | `MKongStep` |
| 暗杠 | `CKongStep`（Concealed；**不是**补杠） |
| 补杠 | `TKongStep`（碰后加杠；**不是**暗杠） |
| 胡 / 胡后路由 | `HuStep` / `HuChooseStep` |

   **必须**先分档：可选听牌 / 明牌锁定类动作，禁止一律 overlay，也禁止一律自建 Step（`RC-STEP-WAIT-PICK`）。
   - 逐回合触发（摸 / 补 / 出牌后），只改听判定、权限或展示 → `WaitStep` overlay。同一触发条件只许一个承接 Step；**禁止**在具体摸牌步再实现一遍权限判定。
   - 起手 / 一次性、多座同时选择、自有 Rec/C/End 与独立超时 → 独立 Step，禁止塞进 `WaitStep`。
   - overlay 只在某个具体结果之后带子决策：子决策由该 `WaitStep` 顺序 `AddNext` 触发，绑成同一处理单元，禁止与 `play` / `hu` / `kong` 并列进闭集。

2. **硬卡**：StepKey 必须以 `Step` 结尾；禁止另起词根。
   上表才是 Step。一行一个 Step；阶段总称不是 StepKey。覆盖已有阶段的系列类 = `CommonGame` + 场景表类名去掉末尾 `Step`（`PlayStep` → `CommonGamePlay`）。自建阶段：StepKey = 已冻结阶段宏去掉 `kGameExState` 再加 `Step`（`kGameExStateExchangeTiles` → `ExchangeTilesStep`），系列类 = `CommonGame` + 该 StepKey 去掉末尾 `Step`。禁止跟协议包名对齐。清单「系列类」列和类名同一串。系列 common 的 Step 类一律不带 `Step`，覆盖与自建同一规则：`SelfTakeStep` → `CommonGameSelfTake`，`ZhuangSelfTakeStep` → `CommonGameZhuangSelfTake`，`PiaoStep` → `CommonGamePiao`。
   **硬卡**：`series == step_key` 的 ① 只对框架 Step 合法；自建 StepKey 不能标 ①，系列类命名按本系列约定。落点跟类文件所在层走：`CommonGameXxx` 落 `common_game/com_game/` = ② 系列，`GameXxx` 落 `<game>_server/` = ③ 玩法，框架 `*Step` = ①；框架基类名只定基类，不把派生系列类抬成 ③。
   **硬卡**：§2 标题逐字抄符号列 StepKey，禁止用系列类名当 `###`。系列类只进清单「系列类」列。有调整 / 新增必须先有这一组；钩子写进该组编号步骤，禁止只用钩子名当 `###` 顶掉 StepKey。
3. **硬卡**：源码文件名不要写成 `*_step`。
   源码：系列 `common_game_com_<kind>.h`，玩法 `game_com_<kind>.h`，各配一对 `*.h/*.cpp`；同一个头里的派生类放一起。系列 common 的 Step 类一律不带 `Step`。玩法覆盖类与系列同一词干，同样不带 `Step`（`GameXxx : public CommonGameXxx`）。**源码文件名不要**写成 `*_step`，也禁止用 `CommonGame*` 当本文件名 / 展开键（展开键是 StepKey）。框架 Start / Zhuang / Chip / TakeFirst / Result 都在 `mah_frame/.../com_ju.h`，别改引擎。系列 ②/③ 的 Result 单独一对 `common_game_com_result`。
4. **硬卡**：明 / 暗 / 补三个类各建一次；本 type 只写本类。
   杠三型和摸牌三类按本系列源码组织；不要合成一个 `KongStep` / `TakeStep`。没改 `GetStateEnum` 的子类，创建的就是这只子类，用它换掉父类。同一阶段里的差别只留在这一只的 `Judge` / `MakePower`。禁止父类和子类各建一只，也禁止两只同一 state 的类各建一只。环上再多一只对象，就必须另有阶段、另有 `GetStateEnum`。同一 Step 类只在一个头文件声明一次，其他头按需 `#include`，禁止重复声明。
5. **硬卡**：收头路径只算一次。
   系列收头：`{code_root}/src/game_<series>/common_game/com_game/include_common_game_com.h`。玩法收头：`{code_root}/src/game_<series>/<game>_server/com_game/include_game_com.h`。说收全了就把本层头都写进去。写 Step 源码禁止改收头；全表收口等全部 Step 源文件落盘后再写齐。
6. **硬卡**：只 override 真有差别的。空 overlay（只调父类 / 只 `return true` / 只 LOG / 只复述父类注释 / 只调本类另一口）→ 删掉，含 `Init` / `Execute` / `End` / `DoActionEnd` / `HandleMessage` / `OnRelink` / `DealTimeOutAction` / `Judge` / `JudgeSelf` / `Check*` / 无差异 ctor/dtor `.cpp`。玩法 Step 没差异就别生成。逐步清单点名了父类已满足的虚函数，该函数仍不出现在系列源码（`RC-INHERIT-P123`）。
7. 需求已经写了的单动作限制 / 出牌限制 / 胡前置 / 胡后路由 / 某门不能碰或杠 = **有差异** = **必须**有系列派生。消息名仍是基线 `MsgPlay*` / `MsgPower` **不算**无差异。命中这些时**不能**标 ①；框架有同名 `*Step` 也不算无差异。应付金额：父类钩子没有写分、系列要当时入账才 override（落点 ②），含杠三型；禁止只改副露。有系列派生时，第 6 步那批空 overlay 口仍删、仍不写。禁止因为有系列派生就把第 6 步那批口全重写一遍。胡后路由 / 续打 / 接着打只 overlay `HuChooseStep::CheckIsEndGame`，禁止并进 Hu 标 ①，禁止 `Execute` / `DoActionEnd`。
   **硬卡**：胡后花括号出现 `next_take` 时 `HuChooseStep` 禁止 ①。
8. **硬卡**：首款共性落系列；已有系列缺对应类时按实际基线确定玩法父类。
   **③ 无对应 `*Step`**：必须 override `GetStateEnum` / `GetStateName` / ctor `SetName`。自建阶段必须使用对应的新状态宏，禁止复用父类或相邻 Step 的状态；`DragonMah::AddStep` 以状态为键，重复键会覆盖。 有进入差异才写 `Execute`，写了起手调 `Step::Execute`；只调父类再 return 的删掉。`GetStateName` 走名表 `[0]=""`，`return GetExtendedGameStateString(GetStateEnum())`，不要返回字面量。
   **硬卡**：ctor 只写 `SetName(GetStateName())`。禁止 `SetName("中文")` / 字面量（`RC-STEP-SETNAME`）。
   **② 覆盖已有阶段**：继承第 1 步表，系列类去 `Step` 后缀（无例外）；`GetStateEnum` / `GetStateName` 沿用父类。`Execute` / `OnRelink` / `Init` / `DoActionEnd` 不是必写：父类已交环、已走同一条 `SendSceneOnRelink*`、已收敛候选 → 不写。
   **硬卡**：投骰点数进 `RandomChip`，开牌索引进 `MixMah`。禁止 `RandomChip` 改墙索引或 `SendThrowChip`（`RC-CHIP-HOOK`）。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `*Step` / StepKey | 必须以 `Step` 结尾；展开键和 §2 标题是 StepKey，不是 `CommonGame*` |
| 已冻结阶段宏去 `kGameExState` | 自建词根 |
| `CKongStep` / `TKongStep` / `MKongStep` | 暗 / 补 / 明，禁止对调 |
| `HuChooseStep` | 胡后需要分支时使用；只有结束时按基线确定 |
| `include_common_game_com.h` / `include_game_com.h` | 本层收头；路径只算一次 |
| `common_game_com_<kind>` / `game_com_<kind>` | 系列 / 玩法源文件；禁止 `*_step` |
| `SetName(GetStateName())` | 自建阶段 ctor；禁止 `SetName` 字面量 |

## 4. 反例

1. 文件名写成 `*_step`；用 `CommonGame*` 当本文件名 / 展开键 / §2 标题。
2. 三型合成一个 `KongStep`；或同一 state 拆成两只 Step；摸牌三座合成一个 `TakeStep`；把系列 Result 塞进框架 `com_ju`。
3. `GetStateName` / `SetName` 写死字面量。
4. 有系列派生却在玩法再占一套空 Step；或系列空 overlay 仍写 `Init` / `DoActionEnd` / 空 ctor。
5. 收头的 include 说收全了却漏了；或并行写 Step 时整文件互相覆盖。
6. 需求已写差异，对应 Step 仍标 ①。
7. 非 `*Step` 名当 StepKey；把补杠写成 `CKongStep`、暗杠写成 `TKongStep`。
8. 框架没有对应 Step，就 `GameXxx : public Step` 跳过 common。

## 5. RC-*

一类：`RC-STEP-IDENTITY`。一类：`RC-STEP-SETNAME`。一类：`RC-STEP-WAIT-PICK`。
