<!--
@xc.asset id: fw-mah-common-mistakes-full
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: full detail; default not in domain_cards. common mistakes short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 易错点（详版）

> **详版**（不进 domain_cards）。弱模型热路径用 fw-mah-common-mistakes-short.md。

按当前任务只看相关节。

## [全局]

| 错 | 对 |
| --- | --- |
| 改 `mah_frame/**` | 继承重写 virtual |
| 玩法直接 `public BaseXxx` | `public CommonGameXxx` |
| stub 只有 `#include` | 必须有空类 `class GameXxx : public Common… {}` |
| 裸 `int`/`char`/`short` 成员与业务参 | `int32_t`/`int8_t`/…（`for` 计数器可用 `int`） |
| `std::make_unique` | C++11：`unique_ptr<T>(new T(...))` |
| 系列/玩法混套架构 | 只改本系列路径；禁跨系列抄规则 |
| 源文件注释写成 `// ????` / 连续 `???`（编码损坏） | **UTF-8** 中文或英文注释；禁从 `game_simple` 拷坏注释骨架（**G8** `G8_CORRUPT_COMMENT`） |
| 座位语境裸 `-1`（`piao_seat_=-1` / `GetPiaoSeat()!=-1`） | `INVALID_SEAT`（`fw-mah-symbol-index-short` / **G8**） |
| 把无牌映射成 `GetJokerMah()→-1` | 用 `GetOpen`/`MV_NONE`（`fw-mah-api-signatures-short` §6） |

## [Logic / 入口]

| 错 | 对 |
| --- | --- |
| `DYNAMICCREATE` 在 common_logic | 只在玩法 `game_logic.cpp` |
| logic.h 内嵌 CmdId 全家桶 | XYID 只在 `.proto` |
| Logic 验收含 Enter/Ready | 从 `OnGameStart` 起 |
| 整段从 `game_simple` 拷 `common_game_logic` 连同 `????` 注释 | 按本系列重写注释（UTF-8）；逻辑可参照骨架但注释必须可读 |

## [Step]

| 错 | 对 |
| --- | --- |
| ③新建阶段只写业务、不写 `GetStateEnum`（默认 `kGameStateNone`） | `GameStateEx` 唯一值 + `GetStateEnum`/`GetStateName`（§1.3 / **G8** `G8_NEW_STEP_NO_STATE`） |
| `GetStateName` 写死 `return "Foo"` / 名表缺 Init 空档 | `GetExtendedGameStateString(GetStateEnum())`；`kStepExNameStrings[0]=""`（**G8** `G8_NEW_STEP_HARDCODE_NAME` / `G8_STEP_EX_NAME_NO_SENTINEL`） |
| 首阶段写成 `= kGameExStateInit` / 把 Init 当业务 state | Init 是哨兵；首阶段 **`Init + 1`**，名表 `[0]=""`（§1.3.1） |
| 两③ Step 共用同一 state / 不扩 `GameStateEx` | `*_define.h` 追加枚举；每 Step 一值（`AddStep` map key） |
| 玩法独有阶段改 common 已发布值 / 与 common 撞 key | 玩法从 `kGameExStateCount` 起另开接续枚举（同样 Init+1） |
| ③新建无 `OnRelink` / 无 Context Relink 出口 | override `OnRelink` → `SendSceneOnRelink*`（**G8** `G8_NEW_STEP_NO_RELINK`） |
| ③ Relink 委托 TakeFirst/Action 再拆包发 Recommend/Power | 独立 `MsgRelinkOn*` 嵌套阶段袋 + 一次 `SendScene`（**G8** `G8_RELINK_DELEGATE_OTHER` / `G8_RELINK_UNPACK_THEN_SCENE`） |
| 把换张/定缺等固定阶段进度塞进 D 类中态 / TakeFirst Relink | 固定交互阶段自有 Relink 场景包；D 类只承载无法固定到当前阶段的残留规则态（mid-state-short） |
| ③新建误继承 `HuStep`/`PlayStep`「图有父类」 | 框架无对应阶段 → `public Step`（对齐 Joker）；有框架阶段才继承 §1 表 |
| `Execute` 不调 `Step::Execute()` | 起手 `Step::Execute()` 以 `SetGameState` |
| `void OnRelink(int)` | `bool OnRelink(int16_t)` |
| `OnActionEnd` / 带参 | `DoActionEnd()` 无参 |
| `OnStart`/`OnEnd` | `Execute`/`End` |
| Step 内 `new Msg`+发送 | `GetContext()->SendXxx` |
| override 仅父类转发 | **删掉**该 override |
| override 仅父类转发 + `LOGD`/`LOGI`（如 Action `Init`） | **删掉**（日志≠差异；**G8** `G8_LOG_ONLY_FORWARD_OVERRIDE`） |
| Action `GetPowerAndCombs` 只校验 just_play / 排除出牌座再调父类 | **删掉**；单座限制在各 `Judge`（§3.1 / **G10**） |
| design 为无差异的 `GetPowerAndCombs`/`GetConActionWeight`/`GetSeatWeight` 开「①复用验证点」FN | **删 FN**；Step 表写 `①无override` + `①父类覆盖：SPEC`（通则 §15b）；有跨动作差异才 ②开 FN |
| `OnRelink` 只 `return GetContext()->SendSceneOnRelink*(seat)` | **删掉**；用框架父类 `OnRelink`（§3 / **G8**） |
| 无玩法差异仍建 `com_hu_choose` 等空壳 Step 文件 | design/task 标 `①无override`，焊装挂父类 |
| 一炮单响写「无独立 HuChoose 环 / 不 CreateStep」或开选取 FN | **必须** `CreateStep<HuChooseStep>`（胡后路由）；单家靠 Action 权重+Hu Judge；禁逃逸口（通则 §13） |
| HuChoose 当「一炮多响选人」而漏焊环 | HuChoose=胡后路由；选人在 Action/`CheckHu`；环仍要焊 |
| 同框架头多派生类拆成多对文件 | 按大类合一对文件（`fw-mah-step-types-short` §1.1） |
| `com_game` 文件名带 `_step` | 用 `common_game_com_<kind>` / `game_com_<kind>`（§1.2 / **G8**） |
| G1–G8 过了就标 `phase=implemented` | 全量收尾须跑 **G9** `gate-g9-final-feature-coverage.py --strict` |
| 单动作/胡权限制全写在 Action 裁 power | 单动作→各 `Judge`；胡权发权→`TestHu`；落地→`CheckHu`；Action 只留跨动作过滤（§3.1 / **G10**） |
| 把缺门/已胡/起胡等发权资质写进 `CheckHu`，`Judge*` 改调它 | 发权进 `TestHu`（`Judge*` 委托父类 `TestHu`）；`CheckHu` 只做 Execute 落地（**G6** `G6_HU_POWER_IN_CHECKHU` / `G6_HU_NEW_FAN_PARAMS`） |
| 自造 `FilterCombos`/`CollectActions`/`BuildPower`/`DispatchActions`/`OnNoResponse` 且无父类虚函数挂钩 | 挂框架真钩子；**无跨动作差异则①不 override、不开 custom API**；有差异才 override `GetPowerAndCombs`/`DealTimeOutAction`/`DoActionEnd`（§3.1） |
| 只碰不吃/字牌不可吃写进 Action 过滤 | `ChowStep::Judge` |
| SPEC 已声明单动作限制（定缺/飘停/守庄等），详设却①全复用碰杠、或只写在 Play/Hu | 对应 `*Step::Judge` 落地（§3.1 SPEC→Judge）；无 SPEC 则勿脑补 |
| 用「必须打缺门/缺门才能胡」替代「定缺能否碰杠」操作权 | 出牌→Play；胡→Hu；碰杠吃→各 Judge；三层正交（有 SPEC 才做） |
| Action 里 `GetSuitCount`/`IsWan`「缺一色去万」 | 缺一色只在 `InitSuits` 去墙；墙无该花则组合不会出现，Action 再滤无效 |
| 多 Step 重复抄座位/态算术 | Data 派生查询，Judge 调用（`fw-mah-data-config-short` §2.2） |
| 财飘限权写进 Action 裁 power | 进飘→`PlayStep` 钩子写 `piao_seat/level`；停吃/碰/明杠→各 `Judge` 调 `IsPiaoBlockOther`；胡权默认不拦（见需求 OP）；番型读 `piao_level` |
| 为权限在 Data 再存 `can_*` 结果缓存 | 读事实字段做查询，不存权限结果 |
| common Step 用错 accessors 宏 | common→`DEFINE_COMMON_GAME_ACCESSORS`；玩法→`DEFINE_GAME_ACCESSORS` |
| accessor 宏搞 const/非 const **双份** | **只留非 const**（对齐 api-signatures-short；**G7** `G7_ACCESSOR_HAS_CONST`） |
| Step helper 标 `const` 再调 `GetSvrData`/`GetSvrCfg` | **去掉 helper 的 `const`**（`fw-mah-api-signatures-short` §1.1） |
| `Start` 内 `SelectFirstZhuang`/`SetChips`/`SendTakeFirst`/`SendJoker`/`GoPlay` | 拆到 Zhuang/Chip/TakeFirst/Joker；出口只用 `ChangeNextStep(..., GetNextStep())`（**G8** `G8_START_MEGA_STEP`） |
| `Result*::Enter()` | 改 `OnResult` / Execute 内私有编排（**G8** `G8_RESULT_ENTER_AMBIGUOUS`） |
| 抢杠 `kMahStateTKong` 父类 Judge 后直接 `return true` | 父类已写 `HuPowerSeats`；仍须跑有财必拷响过滤，仅跳过放铳过滤（**G8** `G8_HU_TKONG_EARLY_PASS`） |
| InitStep `Start→Play` 无 Zhuang/Chip | 焊 `Start→Zhuang→Chip→Joker?→TakeFirst`（**G8** `G8_INITSTEP_NO_OPENING_CHAIN`） |
| `com_base.h` 缺 Data/Config/Context/Algorithm include → `does not name a type` / 回退 `BaseData*` | 宏前按 api-signatures-short 补齐四类头（G7 亦检） |
| 定财神不写 BaseData `SetOpen`/`SetJokers` 就 `SendJoker` | 先写父类财神源再 `SendJoker`（`fw-mah-context-short` §7） |
| 在 Start 里发财神包 | 翻财神 `JokerStep` 写 Open/Jokers 后 `SendJoker` |
| Data 平行 `joker_mah`/hold 计数替代 Jokers/Open | `fw-mah-data-config-short` §2.0；派生用查询 |
| `const` 派生查询里 `const_cast` 调 `GetOpen`/`GetJokers`/`CountWalls` | helper **不标 const**；或直接非 const 路径读父类（`fw-mah-api-signatures-short` §6） |
| 平行「剩余可摸数」+ Take 里 `--` 当流局 | `TakeStep::IsDrawn()` / `CountWalls`+`DrawnCnt`（§3.3） |
| 操作 Step 内 `JumpToStep(GameState::…)` 重建环 | `ChangeNextStep`/`OnEndResult`；拓扑在 InitStep（§3.2） |
| Relink 有财神却不嵌 `MsgJoker` | Relink 嵌完整 MsgJoker（`fw-mah-mid-state-short` §3） |
| `Calc*`/`SendSettleEx` 等业务/出口方法体只有注释 / 仅 LOGD | 系列袋须在 `CommonGameContext` 默认 Fill+Send（`virtual`）；禁 LOG 虚桥；玩法可 override 差异（**G8**/**G3**） |
| Relink 有财神却只靠 `joker_mah` / 孤立 `SendSceneOnRelinkJoker` | Action/SubHu/PlayEnd 须嵌 `MsgJoker`（**G8** / proto 闸门） |
| Relink 从 `FIRST+1` 堆段首，或 Config/Settle 与 Relink 混号 | 普通 `FIRST+1↑`；重连 `floor((LAST-50)/10)*10↑`；两块分开（proto-short / `RELINK_XYID_BAND`） |

## [InitStep]

| 错 | 对 |
| --- | --- |
| `InitSuits` 只抄川麻万条筒，系列 BASE 有风/箭/花却未入墙 | 按 **本系列牌张构成**（数牌±缺门 + 固定字牌等）组墙；`WallAll` 应对齐总张数（如 136） |
| `for (feng,jian) { AddWallAll(DEF_FENG+DEF_JIAN); … }` 字牌墙数翻倍 | 每花色各 `AddWallAll(本花色 COUNT)` 一次；见 `fw-mah-logic-short` §3.9 / `fw-mah-api-signatures-short` §2 |
| 无 `DelAllStep` | 首行必调 |
| 无 `SetFirstStep` | 创建后必调 |
| `new`+`AddStep` | `CreateStep<T>(gi)` |
| 环只挂到 TakeFirst | 完整行牌环到 Result |
| `CreateStep` 后只 `(void)step` / 注释「连边（脚手架已有，不重连）」 | 必须 `AddNext`/`AddNexts` 按焊装图连边（`fw-mah-logic-short` §3.6b / **G8** `G8_INITSTEP_NO_ADDNEXT`） |
| `joker->AddNext(action)` / 裸 `*->AddNext(action)` 进 Action hub | 须 `AddNexts(action, {…})`（非空候选，**不必含 Play**，集合跟焊装图）；否则 `DoActionEnd` 空转（§3.6d / **G8** `G8_INITSTEP_BARE_ADDNEXT_ACTION`） |
| `AddWallAll(DEF_FENG+DEF_JIAN)` 在风箭循环内 | 每花色各一次本色 COUNT（**G8** `G8_ADDWALL_DOUBLE_COUNT`） |
| `bool can_hu = true` 占位自摸判胡 | 委托 `TestHu` / 框架判胡（**G8** `G8_CAN_HU_ALWAYS_TRUE`） |
| Init 登记组合番但 TestFan「跳过合成」 | Phase2 调 `Get*FanId`（**G6** `G6_COMBO_SYNTHESIS_SKIPPED`） |
| 抄 simple 基础段两两 `AddFanFanRep` / 表填了但 TestFan 不 `CanCon` | 只登记声明冲突组；override 须 `CanCon`（**G6** `G6_FAN_BASE_MUTEX_BUCKET` / `G6_FAN_MUTEX_TABLE_DEAD`） |
| `MakeFanFuncParams` cast 失败 `return true`（却声明了 `NewFanFuncParams`） | Hu 路径用工厂对象（**G6** `G6_FAN_PARAMS_CAST_BAIL`） |

## [Data / Config]

| 错 | 对 |
| --- | --- |
| `(mah/MAH_DIVIDED)+1 == 存储suit` / 注释「0 基花色对齐 1 基协议」 | `GetSuit(mah)==suit` 或 `mah/MAH_DIVIDED==suit`（框架花色已是 1 起；`RC-TILE-SUIT` / **G8** `G8_SUIT_OFF_BY_ONE`） |
| 多处旁路各抄一套花色 `+1` | 复用 Data 花色派生查询（或同一公式，禁二次换算） |
| 裸字段 + 手写 Get/Set 袋 | `AutoProperty` / `AutoPropertyBySeat` |
| `AutoPropertyBySeat` 写 `field_.clear(seat)` | 无此 API；重连勿删键；要复位用 `SetName(seat, Type())`（**G8** `G8_MAP_CLEAR_SEAT` / **RC-DATA-RESET-OFFLINE**） |
| `ResetOffline` 清局内规则态/中态/结算中间量 | 只转 `BaseData::ResetOffline`；规则态进 `ResetRound`（data-config §2.0b） |
| Config 再声明 `player_count`/`base_score`/`max_mult`… | 人数→`BaseData`；底分等→`BaseConfig` Set/Get（见 `fw-mah-data-config-short` §3） |
| hld/proto **无** `max_mult` 仍写得分 clamp / `SetMaxMult` 主路径 | 冻结表无 key → 不封顶；父类字段①未启用即可（通则 §15） |
| Step 全表把 `FillMsgSettleEx` 挂 `*ResultStep` | Fill/Send 跟 proto 层（系列→`CommonGameContext`）；Result 只 `CalcWinLost`+`SendSettleEx` |
| 「不允许多次胡/胡后即结算」⇒ 不焊 HuChoose；或把一炮多响当成 HuChoose 职责 | HuChoose=胡后 Result\|Take 路由（轴 B）；一响/多响在 Action/Hu（轴 A）；胡后即终局仍须①焊 `HuChooseStep` |
| `M-*.md` 无人读头 / §0 塞满 FN 步骤 / 另写第二份人读详设 | 单真源人机分层：`## 0. 人读摘要`≤15 行 → `## 1. 清单` → `## 2. 函数蓝图`（通则 §15b） |
| `InitConfigByBox(..., json)` / Config 内 `contains` 读创房 | Config 只默认；Logic `LoadBoxJsonConfig`（`fw-mah-logic-short` §1） |
| `config["k"].get<int>()`（Logic 解析时） | `contains` + `SafeGetJsonInt64` |
| `InitConfigByGold` 不调 Box | 先 `InitConfigByBox` 再覆盖（闸门 **G8**） |
| `AutoProperty(int,` / `BySeat(int,` | `int32_t`/`int16_t`（**G8**） |
| include guard 残留他系列前缀（路径 `game_A` 却是 `B_*`） | 改为本系列/本游戏 guard（**G8**） |
| override 体内只有 `Parent::Foo(...)` | **删除**该 override（**G8**） |
| 座位字段/比较写裸 `-1` | `INVALID_SEAT`（**G8** `G8_SEAT_MAGIC_NEG1`） |
| 臆造框架宏/API 元数（无参 Get 加实参；`LOGE` 写成单参等） | 先核签名短卡 / `Log.h`：`LOGE(msg, errcode)`；无参保持无参；相对座只用已声明 API（**G8** `G8_FRAME_API_BAD_ARITY`） |
| 空 stub `.h`=`{};` 但 `.cpp` 定义未声明 ctor/`Reset`；或对 `=delete`/非虚父析构写 `override` | 头源同声明；无差异空派生；`override` 仅对父虚（**G8** `G8_HDR_CPP_DECL_MISMATCH`） |
| 头文件 `using namespace std;` | 删掉，写 `std::`（**G8**） |
| 有 `version/<id>.cpp` 但未进 `tool/active_games.json` | 登记 game_id（**G8** / 新系列退出标准） |
| 脚手架拷来的 `version/10000.cpp` 在真实 game_id 落地后仍留着 | 删除占位 `10000.cpp`（`simple_server` 的 10000 是正式 id，保留；**G8** `G8_PLACEHOLDER_VERSION_10000`） |

## [结算]

| 错 | 对 |
| --- | --- |
| 分项 `Calc*` 内 `AddWinLost`/`SetWinLost` | 分项只写 Data 明细；入账只在汇总（**G8** `G8_SETTLE_ITEM_ADDS_WINLOST` / **RC-SETTLE-ASSEMBLE**） |
| 先 `SetWinLost`（总分已封顶）再分项 `AddWinLost` | 全部加总后再一次封顶、一次 `SetWinLost`（**G8** `G8_SETTLE_CAP_THEN_ADD`） |
| 各分项各自 `min(分项, 底分×max_mult)` | 封顶只作用在加总后的总分 |
| 把 `CalcFanPoint(..., max_mult)` 当总分 cap | `CalcFanPoint`/`TestFan` 只钳制番倍（`fw-mah-settle` §4） |
| 冻结轴下仍无条件执行「该轴不成立」的分项 | 对该轴显式分支（**G6** `G6_SETTLE_AXIS_NO_BRANCH` / **RC-SETTLE-AXIS** / `fw-mah-settle` §5） |

## [番型 / 算法]

| 错 | 对 |
| --- | --- |
| `IsFanType` 非 `TFanFuncParams*` | `static bool IsFanTypeXxx(const TFanFuncParams*)` |
| fan_type 内 static map 引擎 | Init `AddFanType`→`AddFan`；取高走 `TestFan` |
| 番 ID 用表行号 / 错段 | 本系列 `id_registry` 段；类型 `int32_t` |
| `*FanTypeId` 整表写进 `common_game_define.h` | 写进 `common_game_fan_type.h`（类前 enum；`fw-mah-fantype-short`） |
| `kGftid*`（1000）与 `kFT*`（登记段）并行；Init/Config 用旧段、TestFan 用新段 | **只留登记段一套**；InitDefaultFanMult/AddFanType/HasFan 同键 |
| 写了几十个 `IsFanType*` 却只 `AddFan` 6 个基础番 | 原子番全注册；组合番路径二选一（见 `fw-mah-fantype-short`） |
| Logic 调 `RegisterAllFans` 代替 `InitAlgorithm` | `GetGameInit().InitAlgorithm(this)`（`fw-mah-logic-short` §1 / **G6**） |
| server `Get*FanId` 声明了但 common `TestFan` 从不调用（孤儿映射） | 与 TestFan **同层**；首款/系列共享落 common（`fw-mah-fantype-short` §6 / **G6**） |
| 杠开判定只写 `gang_level==1` | 要有杠后摸证据（状态链/`gang_bu`；fantype-short §9 / **G6**） |
| `HuTypeEx`/`kHtExBaoTou`… 与 fan 同名 | `hu_type`=框架 HuType；番语义只走 `kFT*` |
| 组合番既有 `IsFanTypeGangBao*` 又在 TestFan `AppendFanCnt` | 二选一，禁止双路径 |
| 路径 B：`FanType::Get*FanId` 与 `Algorithm::*FanId` 各写一份 | 映射只留 fan_type；TestFan 只调 Get* |
| 组合番合成了 ID 却未登记倍数 → `GetFanPoint==0` | `AddFan(..., 恒 false, mult)` 或等价写入 `ft_defs_` |
| 档位 `IsFanType*` 用 `>=` 导致同组多档同时命中 | 精确 `==` 档；互斥取高靠精确判定 |
| `IsFanType*`（尤平胡）内扫定缺/缺门/已胡等资格 | 资格进 `TestHu`/`Judge`（**不是** `CheckHu`）；番型只判结构（fantype-short §9 / **G6** `G6_FAN_ELIGIBILITY_IN_ISFAN`） |
| 展示向叠乘：结算旁路乘、`fan_ids` 空 / 进附加袋、多档合并且枚举 `—` | 各档 `kFT`+`AddFan`，进 `TestFan`/`fan_ids`（fantype-short §9 / **G6** `G6_FAN_DISPLAY_BYPASS` / hld **DA_FAN_DISPLAY_BYPASS**） |
| FanType 里打日志/改 Data | 无副作用纯判定 |
| `.h` 写 `Ctor()/~T() = default` 又在 `.cpp` 写空体 | **二选一**：要么只留 `= default`，要么只在 cpp 定义（禁重复） |
| Data 字段乱序堆一坨 | 按功能模块分块声明（`fw-mah-data-config-short` §2.1） |

## [CMake / 工程]

| 错 | 对 |
| --- | --- |
| 只脚手架 `game_<series>`，不改 `CMakeLists.txt` | 按 `fw-mah-cmake-short`：扫描目录 + common 源收集 + `add_game_targets` |
| CMake 仍只列 `game_simple/scmj/gzmj` | 加入 `game_<series>`；同步后否则 `REGISTERED_GAMES` 空 |
| 假定 build-game 会自动注册目标 | build-game 常清其它系列；CMake 必须认识本系列 |
| 业务卡 may_edit 不含 `CMakeLists.txt` 却验收能编 | 单独 CMake 接入卡；path=`CMakeLists.txt` |

## [协议 / 牌值]

| 错 | 对 |
| --- | --- |
| 平行 Enter/Op/Hu 全家桶 | 复用 `lml_protocol`；只加增量 |
| 自建财神揭晓包 / `ScoreItem` / 用 `FanItem` 替代 HuEx | 按 `fw-mah-proto-short` §0.1：财神→`MsgJoker`，得失分→`WinLost`，胡番→`MsgHuItem` |
| XYID 抄进 `.h` | 只在 `.proto` |
| 牌值魔数 `==33` | `MV_*` + `GetSuit`/`GetNum`（见 `fw-mah-tile-encode-short`） |
