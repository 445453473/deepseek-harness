<!--
@xc.asset id: fw-mah-step-types-full
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: full detail; default not in domain_cards. step types short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# Step 基类与最小重写（详版）

> **详版**（不进 domain_cards）。弱模型热路径用 fw-mah-step-types-short.md。

## 1. 场景 → 基类

| 场景 | 基类 | 头文件（mah_frame/com_basic） |
| --- | --- | --- |
| 开局入口 | `StartStep` | `com_start.h`（**薄**；禁吞并定庄/骰子/发牌/财神） |
| 定庄 | `ZhuangStep` | `com_zhuang.h`（或系列命名） |
| 投骰 / 洗牌组墙 | `ChipStep` | `com_chip.h` |
| 翻财神 / 定癞子 | `JokerStep` | `com_joker.h`（**唯一** `SendJoker` 落点） |
| 发首牌 | `TakeFirstStep` | `com_take.h` |
| 出牌 | `PlayStep` | `com_play.h` |
| 多路动作 | `ActionStep` | `com_action.h` |
| 吃 | `ChowStep` | `com_chow.h` |
| 碰 | `PungStep` | `com_pung.h` |
| 明/暗/补杠 | `MKongStep` / `CKongStep` / `TKongStep` | `com_kong.h` |
| 摸牌 | `NextTakeStep` / `SelfTakeStep` | `com_take.h` |
| 听 | `WaitStep` | `com_wait.h` |
| 胡 | `HuStep` | `com_hu.h` |
| 胡后路由 | `HuChooseStep` | `com_hu_choose.h`（**路由枢纽**，不是「选人」本身） |
| 结算 | `ResultStep` | `com_result.h`（编排用 `OnResult`/`Execute`，**禁** `Enter()`；系列袋 → **`MsgEndGame` 尾包**） |

**硬映射（design §6「框架基类」列禁止乱填）**：

- Chi/Chow → **只能** `ChowStep`（禁填 `ActionStep`；Action 只管多路分发）
- HuChoose → **只能** `HuChooseStep`（禁填 `HuStep`；Hu 只管胡校验/广播）
- 玩法 Step 源文件目录：**`common_game/com_game/`**（或 `<game>_server/com_game/`），**禁止**自造 `common_game/steps/`

**HuChoose 选型（写死 · 详通则 §13）**：

| 形态（轴 B：胡后终局/续打） | 焊装 | 类/FN |
| --- | --- | --- |
| 胡后即终局（有人胡→当局结束；如杭麻） | **必须** `CreateStep<HuChooseStep>` | 类名=`HuChooseStep`；①无override；禁玩法空文件/禁 HuChoose FN；胡事件后即 `CheckIsEndGame`→`Result`（结算袋→`MsgEndGame`） |
| 胡后可续打·血战 | **必须**焊 HuChoose | 改 `CheckIsEndGame`/`GetTakeStep`：每人至多胡一次，已胡退出摸打；终局=未胡不足续打或牌墙尽；中途胡只 `MsgHuEx`，**禁**第一人胡就 EndGame |
| 胡后可续打·血流 | **必须**焊 HuChoose | 改 `CheckIsEndGame`/`GetTakeStep`：胡后可再胡（过手/封胡等另限）；终局通常牌墙尽；条件写进 hld |
| 「并入 Hu/Action、无独立环」逃逸 | **废止** | 轴 A 选人可写在 Action/Hu，但 **胡后路由环必须焊** |

> 术语：`MsgEndGame`=当局结束尾包（非整场；Result 内结算袋之后）；定庄=`ZhuangStep` 开局链（禁局末轮庄阶段）。见 `fw-mah-flow` §4 / **HC-A9**。

## 1.3 ③新建阶段：继承 `Step` + 身份/重连（强制 · RC-STEP-IDENTITY）

框架**没有**对应 `*Step` 的全新阶段（开局增量、手牌依赖阶段等）→ **`public Step`**（对齐 `JokerStep`/`ZhuangStep`），**不是**误继承 `HuStep`/`PlayStep`。
覆盖已有阶段 → 仍继承 §1 表中框架基类（状态/Relink 已在父类）。

### 1.3.1 `GameStateEx` 落点与命名（`*_define.h`）

| 规则 | 口径 |
| --- | --- |
| 落点 | 系列公共阶段 → `common_game/common_game_define.h`；**仅**某玩法独有 → `<game>_server/game_define.h` |
| 壳 | 保留 `kGameExStateInit` / `kGameExStateCount` / `kGameExStateMax`；`Init = GameState::kGameStateCount` |
| **Init 哨兵** | `kGameExStateInit` **不挂任何 Step**（占位起点，名表 `[0]=""`） |
| **首阶段** | **必须 `= static_cast<int16_t>(kGameExStateInit) + 1`**；其后只追加到 `Count` 前；禁 `= Init`、禁再空跳 |
| 追加纪律 | **只追加到末尾**；禁插入/重排已有值；`*Count` / `*Max` **不**对应任何 Step |
| 命名 | 系列/玩法前缀 + 阶段语义（如 `kScmjStateHuanZhang`）；禁复用 `kGameStateNone` / 框架 `GameState` |
| 字符串 | `kStepExNameStrings[state - Init]`：`[0]=""`，真实阶段从 `[1]` 起与枚举一一对应；`GetStateName()` → `GetExtendedGameStateString` |

**正例（系列 common）**：

```cpp
enum class GameStateEx : int16_t {
    kGameExStateInit = static_cast<int16_t>(GameState::kGameStateCount),  // 哨兵
    kXxxStateFoo = static_cast<int16_t>(kGameExStateInit) + 1,            // 首阶段
    kXxxStateBar,                                                        // 只追加
    kGameExStateCount,
    kGameExStateMax = 10000,
};
static const char* kStepExNameStrings[] = { "", "Foo", "Bar" };
```

**玩法子类怎么接（`<game>_server`）**：

| 场景 | 做法 |
| --- | --- |
| 用系列公共阶段（换张/定缺等） | Step 直接 `return GameStateEx::kScmjState…`；**不**在玩法侧再定义同名值 |
| 玩法独有③阶段 | 玩法 `game_define.h` 另开接续枚举：`PlayInit = GameStateEx::kGameExStateCount`（哨兵），首阶段 `= PlayInit + 1`，只追加；**禁止**改 common 已发布值/重排 |
| 名表 / Relink | 玩法侧扩名表查询（或扩展 `GetExtendedGameStateString` 分支）+ 自有 `SendSceneOnRelink*`；`GetStateEnum` 仍唯一 |
| 覆盖框架 `*Step` | **不**扩枚举，继承父类 `GetStateEnum` |

```cpp
// xzmj_server/game_define.h（示意）
enum class GameStateExPlay : int16_t {
    kPlayExStateInit = static_cast<int16_t>(GameStateEx::kGameExStateCount),  // 哨兵
    kXzmjStateFoo = static_cast<int16_t>(kPlayExStateInit) + 1,
    kPlayExStateCount,
};
```

**Step 子类绑定（每个③ Step 一对一）**：

```cpp
int16_t GetStateEnum() const override {
    return static_cast<int16_t>(GameStateEx::kXxxStateFoo);  // 或玩法 GameStateExPlay::…
}
```

`AddStep` / `GetNextStep` / `ChangeNextStep` **以 `GetStateEnum()` 为 map key**——两阶段同值会互相覆盖。

### 1.3.2 子类必选 override（每个③ Step）

| # | 必选 | 说明 |
| --- | --- | --- |
| 1 | `GetStateEnum() const` | `return static_cast<int16_t>(GameStateEx::kXxx…);` **唯一**对应一项 |
| 2 | `GetStateName()` | `return GetExtendedGameStateString(GetStateEnum());`（或等价） |
| 3 | ctor `SetName(GetStateName())` | 对齐框架 Step 习惯 |
| 4 | `Execute` 起手 `Step::Execute()` | 才会 `SetGameState(GetStateEnum())` |
| 5 | `OnRelink(int16_t)` | 基类默认 `false`；须 `GetContext()->SendSceneOnRelink*(seat)` |
| 6 | Context Relink 出口 | 系列独立 `MsgRelinkOn*` + `SendSceneOnRelink*`（骨架嵌套本阶段 Power/进度）；`OnRelink` **一次** `SendScene`。**禁**委托 `TakeFirst`/`Action` Relink 再拆包发 Recommend/Power。有独立 Recommend/Submit/Result 的③阶段必须自有 Relink 场景包，禁止把进行中进度塞进 D 类中态交差 |

业务 `HandleMessage` / `DealTimeOutAction` / `OnMsg*` **不能替代**上表。
一类：`RC-STEP-IDENTITY`（`fw-meta-rule-layering`）。闸门：`G8_NEW_STEP_NO_STATE` / `G8_NEW_STEP_NO_RELINK`。HC-G6：阶段名随 SPEC，规则主语是「③新建 + 唯一 state」。

## 1.1 源文件按大类合并（强制）

**按框架头文件大类落盘，不按「一个派生类一对文件」无限拆。**

规则：

1. `mah_frame/com_basic/com_<kind>.h` 对应系列侧 **一对** `*.h/*.cpp`（同头多个派生类写进同一对文件）。
2. `InitStep` 仍可对各类分别 `CreateStep`（合并文件 ≠ 合并类）。
3. 基类不同 → 文件也不同（勿把 Chow 与 Pung 硬并）。
4. 职责不同的兄弟 Step（如 Hu 与 HuChoose）可分文件，但各自仍遵循 §1.2 命名。
5. **禁止**按派生类再拆文件族（如明/暗/补杠拆成三对）。

## 1.2 文件名模式（强制 · 系列无关）

`com_game/` 下 Step 源文件命名：

| 层 | 模式 | 说明 |
| --- | --- | --- |
| 系列公共 | `common_game_com_<kind>.{h,cpp}` | `<kind>` = 框架头 stem（`com_kong`→`kong`，`com_take`→`take`…） |
| 玩法覆盖 | `game_com_<kind>.{h,cpp}` | 同上 |
| 汇总/基座 | `include_*_com.h` / `*_com_base.h` | 非 Step 实现，不受 `<kind>` 约束 |

补充：

- **类名**可带 `Step`；**文件名禁止** `*_step`。
- 同框架头下的多派生类 → 共用一个 `<kind>`（摸牌族共用 `take`，杠族共用 `kong`）。
- 闸门：**G8** 对 `com_game/*_step.{h,cpp}` 报 `G8_COM_GAME_STEP_FILENAME`（正例即上表模式）。

## 2. 签名硬约束

- `bool OnRelink(int16_t)`（返回 bool）
- `void DoActionEnd()`（无参；不是 OnActionEnd）
- 进入/离开：`Execute()` / `End()`（不是 OnStart/OnEnd）
- Step **禁止**直接对外发包 → `GetContext()->SendXxx()`（见 `fw-mah-step-no-send-short`）

## 3. 最小重写（强制）

继承后**只 override 确有差异**的方法。
方法体仅 `Parent::Method(...)` 转发 → **删除该 override**。
方法体仅 `Parent::Method` + `LOGD`/`LOGI`/…（或 `ret=Parent; LOG*; return ret`）→ **同样删除**（日志不算玩法差异）。
闸门：**G8** `G8_EMPTY_FORWARD_OVERRIDE` / `G8_LOG_ONLY_FORWARD_OVERRIDE`。

**`OnRelink` 特判**：框架各 `*Step::OnRelink` 已调对应 `GetContext()->SendSceneOnRelink*`（如 `ChowStep`→`SubChow`，`HuChooseStep`→`HuChoose`，`ActionStep`→`Action`）。
若派生类 `OnRelink` **仅** `return GetContext()->SendSceneOnRelink*(seat);`（与父类同路径或误换成别的 Relink）→ **删 override，用父类**。
闸门：**G8** `G8_THIN_ON_RELINK` / `G8_EMPTY_FORWARD_OVERRIDE`。

**`ActionStep::Init` / `GetPowerAndCombs` 特判**：

| 形态 | 处理 |
| --- | --- |
| `Init` 只调父类 + 打日志 | **删 override** |
| `GetPowerAndCombs` 只做 `just_play` 有效性 / 排除出牌座 + 调父类聚合 | **删 override**（打出者无响应权由各 `Judge`/`MakePower` 保证；非跨动作差异） |
| design 把无差异的 `GetPowerAndCombs` / `GetConActionWeight` / `GetSeatWeight` 写成「①复用验证点」FN | **删 FN 块**；清单标①；SPEC 用 `①父类覆盖`（通则 §15b） |
| 确有跨动作差异（如后四张必胡互斥、强制只留胡权） | 可保留 override，写清跨动作规则；design 策略改 **②** 再开 FN |

**整文件无差异**：若 common/`com_game` 某 Step 仅有 ctor/dtor + 空转发/`OnRelink` 薄包装 → **不应建该类文件**；design/task 标 `① CreateStep<父类>，①无override`，焊装直接挂框架/父类 Step。

有差异才保留，例如：读写 `GetSvrData`/`GetSvrCfg`、与父类不同的分支、私有辅助、确有玩法差异的 `Judge`/`Execute`。

## 3.2 环迁移归属（强制 · 系列无关）

**拓扑在 InitStep**：`CreateStep` + `AddNext`/`AddNexts`/`SetFirst`/`SetResult` 决定下一步是谁。
**操作 Step**（Take/Play/Chow/Pung/Kong/Action/Hu…）只做本步业务，离开本步时：

| 场景 | 正确 | 禁止 |
| --- | --- | --- |
| 正常进入焊装后继 | `ChangeNextStep(seat, GetNextStep())`（或父类已有等价出口；**拓扑只在 InitStep**） | 在操作 Step 内按 `GameState::k*` **手写** `JumpToStep` 当「状态机」；或自造 `GoPlay`/`GoHu` 暗示目标态（应只调 `GetNextStep()`，边由 Init 焊） |
| 流局/终局进 Result | 父类钩子（如 Take 的 `IsDrawn()` → `OnEndResult()`） | 自造剩余摸数计数 + `JumpToStep(Result)` |
| 自摸进胡 | 走焊装边 / 父类权限后继；差异只改 Judge/Check | 操作 Step 内 `JumpToStep(SubHu)` 绕开 InitStep 环 |
| 自摸能否胡 | 委托 `TestHu` / 框架判胡钩子 | `bool can_hu = true` 占位（**G8** `G8_CAN_HU_ALWAYS_TRUE`） |

说明：`JumpToStep` 是框架底层 API；**Result 入口优先 `OnEndResult()`**（内部再跳 Result）。操作 Step **不得**用枚举状态值重建环拓扑——环断了应修 InitStep，不是在 Take/Play 里硬跳。
闸门：**G8** `G8_OP_STEP_HARD_JUMP` / `G8_INITSTEP_NO_ADDNEXT` / `G8_CAN_HU_ALWAYS_TRUE`。

## 3.3 流局（强制 · 复用父类）

框架 `TakeStep::IsDrawn()`：`CountWalls() <= GetSvrCfg()->GetDrawnCnt()`（牌墙耗尽/触线）。
**禁止**再造平行「剩余可摸数」字段并在 Take 里 `--` 当流局条件。有差异只 override `IsDrawn`/`GetDrawnCnt` 语义，勿平行计数器。
闸门：**G8** `G8_PARALLEL_DRAWN_COUNTER`。

## 3.1 权限分层（强制 · 系列无关）

| 放哪 | 放什么 |
| --- | --- |
| 各动作 `Step::Judge` | **仅该动作**的开关 / 座位态 / 牌型限制（例：只碰不吃、字牌不可吃、飘停吃停碰、守庄） |
| `HuStep::Judge` / **`TestHu`** | **胡权发权**（能否胡：缺门/已胡/判番/起胡；自摸/点炮/抢杠窗口调 `TestHu`）；禁在 Action 裁 `kPowerIdHu`；**禁**把发权资质写进 `CheckHu` 再让 `Judge*` 改调它 |
| `HuStep::CheckHu` | **落地**（Execute：记胡座、发 `MsgHuEx`）；override 只为工厂/组包，不是发权统一判定 |
| `ActionStep` 真钩子 | 仅 override 框架已有虚函数（见下）；只做**跨动作**汇总/窗口，或无法挂到单 Step 的逻辑 |
| `ServerData` 派生查询 | 多 Step 共用的事实查询（Judge 内调用；不在 Data 缓存 `can_*` 权限结果） |
| `InitSuits` / 牌墙 | **缺一门/缺一色**：从墙去掉该花色；**禁止**再在 Action 里按 `suit_count`/`IsWan`「过滤万组合」当权限 |

**SPEC → Judge（收敛 · 不写死玩法）**：单动作「能不能碰/杠/吃」类限制**是否存在由 SPEC 决定**（定缺花色、飘停、守庄、报听等任一）。
- SPEC **有** → 对应 `Pung`/`*Kong`/`Chow` 的 **`Judge`（或 Data 查询 + Judge 调用）** 必须落地；**禁止**用出牌约束（`Play`/`must_que`）或胡前置（`TestHu`/缺门才能胡）替代操作权。
- SPEC **无** → 可①复用父类 Judge，**禁止**闸门/详设脑补玩法惯例。
一类：`RC-POWER-LAYER`（`fw-meta-rule-layering`）。

**Action 只许挂框架真钩子**（`mah_frame/.../com_action.h`）：
`GetPowerAndCombs` / `Execute` / `Init` / `DealTimeOutAction` / `DoActionEnd` / `HandleMessage` / `OnMsg*` / `DoAction*` 等。

**禁止自造孤儿 API**（design/task 曾诱发出、框架无、无人调用）：
`FilterCombos` / `CollectActions` / `BuildPower` / `DispatchActions` / `OnNoResponse` —— 不得声明空壳再实现；超时/无人响应走父类 `DealTimeOutAction`/`DoActionEnd` 等既有路径，或 **override 这些真虚函数** 再调 `ChangeNextStep`。

| 规则 | 落点 | 禁止落点 |
| --- | --- | --- |
| 只碰不吃 / 字牌不可吃 | `ChowStep::Judge` | Action「组合过滤」 |
| 飘停碰 / 守庄碰 | `PungStep::Judge` | Action |
| SPEC 声明的单动作限制（定缺/态/花色→碰杠吃等） | 对应动作 `*Step::Judge` | Action；仅 Play/Hu 间接约束 |
| 缺一色（墙无某花） | `InitSuits` 组墙 | Action 再剔万/条/筒组合（无效且误分层） |

禁止：把单动作/胡权限制堆进 Action 再 `power &= ~kPowerId*`（与 Judge 重复）。
禁止：无跨动作差异却重写 `GetPowerAndCombs` 只做窗口守卫（`just_play` / 排除出牌座）+ 父类聚合。
闸门：**G10**（Action 裁 power / Judge 钩子进 Action / 自造 FilterCombos 族 / Action 内缺一色剔花色 / **冗余窗口守卫 GetPowerAndCombs** → FAIL）。

## 4. Accessors 宏

| 层 | 宏 |
| --- | --- |
| `common_game/com_game/` | `DEFINE_COMMON_GAME_ACCESSORS()`（**const 重载** + com_base **须 include** Data/Config/Context/Algorithm，见 `fw-mah-api-signatures-short` §1.1 / G7） |
| `<game>_server/com_game/` | `DEFINE_GAME_ACCESSORS()`（须 include 玩法 `game_com_base.h`，且该头带齐返回类型 include） |

同目录头文件用**相对路径** `#include "game_com_base.h"`，勿写超长根相对路径。
