# Step 签名与 accessor

见对照。

## 1. 对照

- 对照：生命周期几个参数、宏给哪些 getter、宏定义头文件名与 `()`、四头是否定义该宏、展开宏的 `.h` 是否同时带定义头与四头、父类已有 `GetSvrData` 算不算本类已有宏、只调框架口或源码出现 `GetSvr*` 字样算不算缺宏、宏里 `GetSvrCfg` 与 `IGameInterface::GetSvrCfg` 类型差、可关阶段怎么跳、无缺口不写 `Init`、`Init` 只登记还是写开局业务、`HandleMessage` 只转发、超时先调父类、`DoActionEnd` 只在 `ActionStep`、`AddNext` / `AddNexts`、`GetStep` 只用于跳转还是调另一只业务口、`GetSureHuSeat` / `GetHuIdx`、`GetSeatWeight` 入参真实座还是相对座、`StartWait` 时限、`GetStateEnum` 写 `GameStateEx::`、ctor `SetName(GetStateName())`、`ChangeNextStep` 第一参合法座。
- 不对照：①②③ 落哪一层；环上焊哪几条边；阶段开关配在哪份 JSON；本步选座 / 裁权钩子正文；`OnMsg*` 字段抄哪只 proto。

## 2. 做法

### 生命周期

1. 进入是 `void Execute()`，没有参数。
2. 可关阶段一旦写了 `Init` 必须返回 true，`Execute` 起手 `ChangeNextStep` 再交环。能不能进是 `bool Init(std::vector<Step*>&)`。阶段开关仍读已冻结创房 JSON 点名的配置项，可关阶段仍占环上一位，禁止另焊边、禁止写进上游 `TakeFirst` / `Start` 选路。关掉时本步照进：`Init` 返回 true（或按父类），**`Execute` 起手**调 `ChangeNextStep(合法座, GetNextStep())` 再 return，把环交给下一格。Step 里只写 `ChangeNextStep`，不要写 `SetCurStep`。只发牌、没有其它发牌差异的 `TakeFirst` 保持 ①，不要为本段跳过派生。引擎为何仍会进到 `Execute`：对表 `{code_root}/src/mah_frame/dragon_mah.cpp` `SetCurStep`（不看 `Init` 返回值）。
   **硬卡**：禁止 `Init` 返回 false 当跳过。禁止 `Execute` 裸 return（没调父类、也没交环就 return）（`RC-STEP-SKIP`）。
3. 父类 `Init` 已满足（含默认 `return true`）→ 禁止 override `Init`。「可关阶段返回 true」只约束返回值，不构成必须 override。因缺口才 override `Init`（清袋 / 登记 / Action 分发）→ 先调直接父类同名函数，再写缺口。
   **硬卡**：禁止只 `return true`。父类 `=0` 且无默认体除外。禁止跟焊环 `InitStep` 那条混。本步开端是 `Execute`。`Init` 只做本步登记 / 清本步袋 / 返回 true。禁止在 `Init` 写入座、门风、码牌、定庄、掷骰（`RC-STEP-INIT`）。
### 消息超时

1. `ChangeNextStep` 第一参必须是合法座（庄家 / 当前操作座）。`GetDragonMah()->GetStep` / 按 `GameState::k*` 取另一只 Step，只许出现在交环 / 焊边。
   **硬卡**：禁止 `INVALID_SEAT`。禁止再调那只的业务口。要读的过程态进 Data，或本类 overlay 同名口（`RC-STEP-PEER`）。
2. 消息是 Step 口 `bool HandleMessage(const int16_t chair_id, const uint16_t msg_id, const std::string& message, int32_t ask_id)`。禁止前两参写成 `int32_t`。禁止拿 `ILogic` / GameLogic 那只套进来。系列派生每一只 Step（含 `Wait` / 自建阶段）头文件必须声明并实现 `Xxx(IGameInterface*)` 调父类。`CreateStep<T>(gi)` 要这只构造。框架父类没有 `IGameInterface*` 构造时本类仍必须补。禁止无参构造，禁止漏写导致 `CreateStep` 编不过。
   **硬卡**：系列协议头写 `#include "protocol/*_protocol.pb.h"`，禁止只写文件名。C++ 用系列消息必须写成 `package::MsgXxxC`（package = proto 文件 stem）。禁止裸 `MsgXxxC`。签名在 `HandleMessage`，解析 / 落袋 / 广播 / 交环不在这个函数。自建阶段函数体只允许 `msg_id == MsgXxxC::ID` 转发 `OnMsg*`，否则调父类（`RC-STEP-ONMSG`）。
3. 超时是 `bool DealTimeOutAction(int16_t seat)`，重连是 `bool OnRelink(int16_t seat)`。**必须**只处理入参那一个座，禁止扫全员。离开是 `void End()`，不是 `OnEnd`。Action 结束是 `void DoActionEnd()`，只在 `ActionStep`，不是 `OnActionEnd`，没有参数。
   **硬卡**：`DoActionEnd` 只在 `ActionStep`。禁止写在 `TKongStep` / `MKongStep` / `CKongStep`。禁止调 `Execute`，`Execute` 禁止调 `DoActionEnd`。胡后续选路不在这两口（`RC-INHERIT-P123`）。`StartWait` 只出现在本步自己等人的进入（自建阶段 `Execute` 开窗）。时限读 `GetSvrCfg()->GetStartWaitTime()`。禁止自造时限常量。父类 `Execute` 已是裁定后落账+交环 → 禁止再 `StartWait`，禁止为这条去写 `Execute`。
4. `DealTimeOutAction` 禁止只打 `GetJustTake()`。刚摸读 `GetDanFang(seat)`：返回 `TMahs`，先收袋，空袋当 `MV_NONE`，否则用首张；禁止 `TMah x = GetDanFang(seat)`。刚摸空 / `MV_NONE` 时从手牌合法集取一张。`PlayStep::TestAuto(int16_t seat, TMah& mah)` 同一口径。自建阶段超时必须写出从合法集取哪一个（哪门 / 哪几张），禁止只写落袋。超时裁定后必须走和正常同一条落账+交环，禁止只改手牌不交环。父类已处理该座 → 禁止 override `DealTimeOutAction`。因缺口才 override → 先 `if (Parent::DealTimeOutAction(seat)) return true;`，再写本步代选。
   **硬卡**：超时落账必须走和 `OnMsg*` 同一条收齐 / 交环（`RC-STEP-TIMEOUT`）。框架没有对应 `*Step` 的派生必须 override `GetStateEnum`，返回本阶段 `GameStateEx::kGameExState*`。禁止吃到默认 `kGameStateNone`。禁止裸 `kGameExState*`。覆盖已有 `*Step` 时 `GetStateEnum` / `GetStateName` 沿用父类。ctor 只写 `SetName(GetStateName())`，禁止字面量（`RC-STEP-SETNAME`）。`LOGI` / `LOGD` / `LOGW` 只收一个字符串。要拼值必须先收成一个 `string` 再交给宏。禁止 `LOGD(fmt, a, b, …)`。`LOGE(msg, errcode)` 仍是两参。
### Accessor宏

1. `DEFINE_COMMON_GAME_ACCESSORS` / `DEFINE_GAME_ACCESSORS` **只给非 const** 的 `GetSvrData` / `GetSvrCfg` / `GetContext` / `GetAlgorithm`。不要再写一份 const 重载。
   **硬卡**：展开宏的本步 `.h` 必须同时 `#include` 宏定义头 + 同层完整四头。四头不定义该宏；只带四头、只写宏调用、或只带宏头都不算已展开。禁止前向声明、禁止用 `include_*_com.h` 交差（`RC-API-INCLUDE`）。
2. 系列宏定义头是 `com_game/common_game_com_base.h`（`#define DEFINE_COMMON_GAME_ACCESSORS()`）。玩法 overlay 只在本玩法 `com_game/` 里已有、且定义 `DEFINE_GAME_ACCESSORS` 的那个 `.h`（常见名 `game_com_base.h`）；无玩法差异禁止造这个头、禁止展开玩法宏。禁止臆造仓库里没有的短名 `com_base.h`。系列必须 `#include` `common_game_com_base.h`，禁止因为禁短名就把系列定义头也删掉。宏必须写成 `DEFINE_COMMON_GAME_ACCESSORS()` / `DEFINE_GAME_ACCESSORS()`（带括号）。覆盖 `Step` 基口是协变，必须见到完整派生类型。
    **硬卡**：宏未 `#include` 定义头时，`DEFINE_*_ACCESSORS()` 当普通成员解析，协变 getter 不生成，`GetSvrData` / `GetContext` / `GetAlgorithm` 退回基类 `Base*`。本层独有口会报未声明，即使 Data / Context / Algorithm 头里已有。禁止用「接口已有」交差，禁止再造平行口。
3. 系列四头是 `common_game_server_data.h` / `common_game_server_config.h` / `common_game_context.h` / `common_game_algorithm.h`，宏用 `DEFINE_COMMON_GAME_ACCESSORS()`，返回 `CommonGame*`。玩法 overlay 四头是 `server_data.h` / `server_config.h` / `game_context.h` / `game_algorithm.h`，宏用 `DEFINE_GAME_ACCESSORS()`，返回 `ServerData*` / `ServerConfig*` / `GameContext*` / `GameAlgorithm*`。无玩法差异禁止造玩法 Step、禁止展开玩法宏。本类体内调了本层 Data / Config / Algorithm / Context **独有口**，必须本类展开对应层宏；父类 `GetSvrData()` 返回 `BaseData*` 不算本类已有宏。本层 `SendXxxRec` / `SendXxxS` / `SendSceneOnRelink`+本阶段词根 / `Recommend*` / `GetIs…AllSubmitted` / `Set/GetXxxRec` 都是独有口。框架已有的 `SendSceneOnRelinkAction` 不算本阶段独有口。只调框架 `BaseData` / `BaseConfig` / `BaseContext` 已有口、或源码仅出现 `GetSvr*` 字样 → 不强制本类宏。玩法 overlay 已展开 `DEFINE_GAME_ACCESSORS()` 不算缺系列宏。本类已展开宏且该成员体内调了 `GetSvr*`，禁止标 `const`，禁止为对齐父类签名而加 `const`；`const` 成员里禁止调 `GetSvrCfg` / `GetSvrData`。
   **硬卡**：宏里的 `GetSvrCfg()` 已是 `CommonGameServerConfig*`。`IGameInterface::GetSvrCfg()` 仍是 `BaseConfig*`，Init 禁止照抄 Step 直调系列口（`RC-CFG-CAST`）。
   系列头互相 `#include` 必须带 `game_<series>/common_game/` 前缀；禁止裸 `"common_game_server_data.h"` 这类短名，兄弟系列同名头会先命中并占住 include guard，本系列类随后未定义。
### 座位与边

1. 下一座从 `GetSvrData()->GetNextSeat(seat)` 调，不是 Step / Context 自己的方法，也不是自由函数。无效座用 `INVALID_SEAT`，别写裸 `-1`。
   **硬卡**：`GetSeatWeight` 入参是真实座位，禁止先算相对座再传入（`RC-ACTION-WEIGHT`）。
2. `GetSureHuSeat()` 必须无参；禁止 `GetSureHuSeat(seat)`；禁止把 `GetHuIdx` 当有符号。无参字段就写无参 `Get` + 第三参 `Name`，不要硬加座参。**必须** `GetSureHuSeat()` 无参，返回 `std::vector<int16_t>`；扫这份 vector 看座在不在。**禁止** `GetSureHuSeat(seat)` 当 bool。财神 / 流局查询 `GetOpen` / `GetJokers` / `CountWalls` 父类非 const，派生别标 const。
   **硬卡**：`GetHuIdx(seat)` 返回 `uint8_t`。基类未给该座写过胡序时内部是 `-1`，落到 `uint8_t` 是 `255`。未胡 = `0` 或 `255`；已胡 = `1..254` 的胡序。已胡写 `idx != 0 && idx != 255`。**禁止** `idx > 0`（`255` 会被当成已胡）。**禁止**只写 `idx != 0`（同样把 `255` 当已胡）。**禁止** `>= 0`（unsigned 恒真）。**禁止**当成有符号、用 `-1` 当未胡。流局 / 均摊筛未胡必须同一谓词。禁止把 `255` 当已胡去少摊或错退。
3. 普通下一跳 `from->AddNext(next)`：只记一条，再调一次会盖掉。**禁止发明 API**：调 `GetSvrData()` / `GetSvrCfg()` / `GetAlgorithm()` / `GetContext()` 只准用基类头已声明的方法；口不够先回 Data / Config / Algorithm 立项，禁止自造方法名或枚举名。阶段开不开读已冻结创房 JSON 那个配置项，不要为开/关再焊第二条或用 `AddNexts`。每个进环 Step 至少一条出边，只有 `result` 是显式终点；`wait` 与自建阶段漏出边 = 该步走完即断环，`GetNextStep()` 为空、`SetCurStep(nullptr)` 后停在原地（`RC-STEP-WELD-EDGE`）。
4. 互斥分发 `from->AddNexts(hub, {候选})`：第一参是分发点（Action / HuChoose），`from` 不能是 Action，也不能是 HuChoose。禁止 `action->AddNexts(...)`，禁止 `hu_choose->AddNexts(...)`。花括号是这一次能跳的下一步，有几条写几条；具体收敛到哪几个候选按场景判断，不在本文件展开。焊装写成 `from->`，不要 `AddNexts(类名, {类名})`。hub 自身填 `—`，它的出边由候选边承载。

### 超时 / 托管 / 自动摸打

- 时间配置按用途分四类，各自有秒级与毫秒级成对字段（`*Ms` 缺省 = 秒 × 1000）：
  - `StartWaitTime`：阶段开窗等待
  - `PowerTime`：权限 / 候选询问等待
  - `BotWaitTime`：托管或机器人代打节奏
  - `AutoPlayWaitTime`：自动摸打节奏
- 同一窗口只认一个时间口径，禁止秒与毫秒字段混用。
- 开窗 `StartWait(time)` 必须配对 `DealTimeOutAction(seat)` 收口（本类或父类）；超时落账走与 `OnMsg*` 同一条收口 / 交环，禁止另起捷径。
- 三态分清：托管 `GetTrust(seat)`、机器人 `IsBotAuto(seat)`、断线 `IsBrokenSeat(seat)`。托管不等于断线，机器人不属于玩家托管；付款范围、轮转、窗口跳过只认断线判定。
- 三个入口职责不同：`DealAutoAction` 是托管持续代打，`TestAuto` 是单次自动决策，`DealTimeOutAction` 是一次性超时收口；禁止互相替代。
- 禁止：超时 / 托管路径绕过正常校验（`Check` / `Judge`）；在 `TestAuto` 里直接改牌局真值；扫全员。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `void Execute()` | 进入；无参。可关阶段关掉才起手 `ChangeNextStep(合法座, GetNextStep())` |
| `bool Init(std::vector<Step*>&)` | 签名如此；**不是**跳过开关。只登记 / 清本步袋；禁止写入座 / 门风 / 码牌；父类已 `return true` 则不写 |
| `ChangeNextStep(uint8_t, Step*)` | 第一参必须合法座（庄家 / 当前操作座），禁止 `this`，禁止 `INVALID_SEAT`。交下一格用 `GetNextStep()` |
| `GetStep` | 只用于交环 / 焊边；禁止再调另一只业务口 |
| `OnEndResult()` | 当局结束进 Result；牌墙尽走这条。禁止用 `GetNextStep()` 当当局结束 |
| `bool HandleMessage(const int16_t, const uint16_t, const std::string&, int32_t)` | Step 口；自建阶段只对 `msg_id` 转发 `OnMsg*`，禁止在此解析；禁止两个 `int32_t`；禁止抄 `ILogic` 那只 |
| `StartWait` | 自建阶段 `Execute` 开窗才开；时限 `GetSvrCfg()->GetStartWaitTime()`；父类已交环禁止再开；开窗必须配 `DealTimeOutAction` 收口（本类或父类） |
| `GameStateEx::kGameExState*` | 无对应 `*Step` 的派生必须 override `GetStateEnum`；禁止默认 `kGameStateNone`；禁止裸宏名 |
| `Xxx(IGameInterface*)` | 系列派生 ctor；`CreateStep<T>(gi)` 要这只；框架父类没有仍须本类补；禁止无参 |
| `SetName(GetStateName())` | 自建阶段 ctor；禁止字面量 |
| `bool DealTimeOutAction(int16_t)` / `bool OnRelink(int16_t)` / `PlayStep::TestAuto(int16_t, TMah&)` | 超时 / 重连 / 托管代打；只处理入参座；有缺口才 override 超时且先调父类；禁止扫全员；`GetDanFang(seat)` 返回 `TMahs`，空袋 `MV_NONE`、否则首张，禁止赋给 `TMah`；超时禁止只打 `GetJustTake()` |
| `void End()` | 离开；不是 `OnEnd` |
| `void DoActionEnd()` | 只在 `ActionStep`；不是 `OnActionEnd`；禁止写在 `*KongStep`；禁止与 `Execute` 互调 |
| `DEFINE_COMMON_GAME_ACCESSORS()` / `DEFINE_GAME_ACCESSORS()` | 必须带 `()`；系列定义头 `common_game_com_base.h`；玩法头只抄本玩法已有、定义该宏的那个 `.h`，无差异禁止造；禁止臆造短名 `com_base.h`；系列必须带 `common_game_com_base.h`，禁止把系列定义头也删掉；展开宏的 `.h` 必须同时带定义头 + 同层四头；四头不定义该宏；未 include 定义头则宏当成员、getter 退回 `Base*`；只给非 const getter；系列四头 `common_game_server_data.h` / `common_game_server_config.h` / `common_game_context.h` / `common_game_algorithm.h`；玩法四头 `server_data.h` / `server_config.h` / `game_context.h` / `game_algorithm.h`；禁止前向声明；调了本层独有口才本类展开对应宏；框架 `SendSceneOnRelinkAction` 不算本阶段独有口；已展开且该成员调了 `GetSvr*` 禁止标 `const`；宏里 `GetSvrCfg()` 已是系列 Config，`IGameInterface::GetSvrCfg()` 仍是 `BaseConfig*` |
| `protocol/*_protocol.pb.h` | 系列协议头；禁止只写文件名 |
| `GetSvrData()->GetNextSeat(seat)` | 调用形；声明不在本卡；禁止写成 Step / Context 方法或自由函数 |
| `GetSeatWeight` | 入参真实座；禁止相对座 |
| `INVALID_SEAT` | 无效座；禁止裸 `-1`；禁止拿去交环 |
| `LOGE` / `LOGI` / `LOGD` / `LOGW` | `LOGE` 两参，其余一参 |
| `GetSureHuSeat()` | 无参；返 `vector<int16_t>`；禁止座参 bool 版 |
| `GetHuIdx(seat)` | `uint8_t`；未胡=`0`/`255`（基类未写过是 `-1`→`255`）；已胡=`idx != 0 && idx != 255`；禁止 `> 0` / 只写 `!= 0` / `>= 0` |
| `void AddNext(Step*)` / `void AddNexts(Step*, std::vector<Step*>)` | 一条边 vs 互斥分发；开/关不另焊；花括号是调用糖 |
| `TakeStep::Execute()` 的下发 | 父类只发 `SendTake`（牌张 + 座 + 方向）；`SendWallMah` 只在发牌后（`com_ju.cpp`）发一次；框架**没有** `SendPlayerMah` / `SendTurnData` 的摸牌后调用点。需求要「剩余张数 / 手牌增量 / 待出牌态 / 摸牌态重连」时，必须在子类摸牌后补发，禁止假设父类已发 |
| 自建 Step 立项 | 只允许 roster（`step_roster.md`）里已有的 StepKey 派类；父类已有同名 Step（如 `SelfTakeStep` / `ZhuangSelfTakeStep`）直接 ① 复用，禁止另造 `CommonGameSelfTake` 一类空派生；系列覆盖与自建的 Step 类都不带 `Step`；dd 点名了 roster 没有的类，按 dd 错处理，不在写码补 |

## 4. 反例

1. `Init` 返回 false 当关阶段；`Execute` 裸 return；Step 里写 `SetCurStep` / `JumpToStep`；为关阶段去改 `TakeFirst` / `Start` 选路，或另焊一条「关则绕过」的边。
2. `HandleMessage` 少参或把前两参写成 `int32_t`；离开写成 `OnEnd`；Action 结束写成 `OnActionEnd`；系列派生漏 `Xxx(IGameInterface*)`，或框架父类没有这只构造也不补。
3. 再写一份 `GetSvrData() const`；展开宏的 `.h` 只带四头不带宏定义头、只带宏头 / 只带 `include_*_com.h`；父类已有 `GetSvrData` 就不展开宏；独有口报未声明却另造口；源码出现 `GetSvrData` 字样就判缺宏；玩法 overlay 已有 `DEFINE_GAME_ACCESSORS()` 仍判缺系列宏。
4. `GetNextSeat` 写成 Step / Context 方法或自由函数；无效座写裸 `-1`；`ChangeNextStep(INVALID_SEAT, …)`。
5. 为阶段开/关再 `AddNext` 第二条，或误用 `AddNexts`；焊装写成 `AddNexts(类名, {类名})`；`action->AddNexts(play, {play})`；`hu_choose->AddNexts(hu_choose, {…})`。
6. `GetSureHuSeat(seat)` 当 bool。
7. `GetHuIdx(seat) >= 0` 当已胡。
8. `GetHuIdx(seat) > 0` 或只写 `!= 0` 当已胡（未触发的 `255` 会被当成已胡）；把返回值当有符号、用 `-1` 当未胡。
9. `DealTimeOutAction` / `OnRelink` 扫全员，不处理入参座；超时只打 `GetJustTake()`，空则 return false；或 `TestAuto` / 超时写 `TMah x = GetDanFang(seat)`。
10. 父类 `Init` 已 `return true` 仍 override 只 `return true`；或有缺口的 `Init` / `DealTimeOutAction` 不先调父类。
11. `HandleMessage` 里 `ParseFromString` / `Set*` / `Send*` / 交环。

## 5. RC-*

一类：`RC-API-ARITY`。一类：`RC-STEP-SKIP`。一类：`RC-API-HUIDX`。一类：`RC-STEP-TIMEOUT`。一类：`RC-STEP-PEER`。一类：`RC-STEP-INIT`。一类：`RC-API-INCLUDE`。
