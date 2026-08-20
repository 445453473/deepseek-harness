<!--
@xc.asset id: fw-mah-step-types-short
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: step types short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# Step 基类与最小重写（短卡片）

> 正例 / 长表见 `fw-mah-step-types-full.md`（不进 `domain_cards`）。§ 编号与详版一致。

## 1. 场景 → 基类

| 场景 | 基类 | 头文件 |
| --- | --- | --- |
| 开局入口 | `StartStep` | `com_start.h`（薄；禁吞并定庄/骰子/发牌/财神） |
| 定庄 / 投骰组墙 | `ZhuangStep` / `ChipStep` | `com_zhuang.h` / `com_chip.h` |
| 翻财神 | `JokerStep` | `com_joker.h`（**唯一** `SendJoker`） |
| 发首牌 / 摸牌 | `TakeFirstStep` / `NextTakeStep`/`SelfTakeStep` | `com_take.h` |
| 出牌 / 听 | `PlayStep` / `WaitStep` | `com_play.h` / `com_wait.h` |
| 多路动作 | `ActionStep` | `com_action.h`（只管分发） |
| 吃 / 碰 | `ChowStep` / `PungStep` | `com_chow.h` / `com_pung.h` |
| 明/暗/补杠 | `MKongStep` / `CKongStep` / `TKongStep` | `com_kong.h` |
| 胡 / 胡后路由 | `HuStep` / `HuChooseStep` | `com_hu.h` / `com_hu_choose.h`（路由枢纽） |
| 结算 | `ResultStep` | `com_result.h`（禁 `Enter()`；尾包 `MsgEndGame`；分项落明细→加总→一次总分封顶 / `RC-SETTLE-ASSEMBLE`） |

硬映射：Chi→**只能** `ChowStep`；HuChoose→**只能** `HuChooseStep`。源目录 `common_game/com_game/`（禁 `steps/`）。
胡后即终局 / 血战 / 血流：**必须**焊 `HuChooseStep`；禁并入 Hu/Action。选型表见 full §1。

## 1.3 ③新建阶段：继承 `Step` + 身份/重连（RC-STEP-IDENTITY）

框架无对应 `*Step` → `public Step`。覆盖已有阶段 → 继承 §1 表。闸门 G8。

### 1.3.1 `GameStateEx`（`*_define.h`）

Init 哨兵不挂 Step；首阶段 `= Init + 1`；只追加到 Count 前；名表 `[0]=""`。玩法独有从 `kGameExStateCount` 另开接续枚举。正例见 full。

### 1.3.2 子类必选 override

`GetStateEnum` / `GetStateName` / ctor `SetName` / `Execute` 起手 `Step::Execute` / `OnRelink` + Context Relink。业务 `HandleMessage` 不能替代。
`GetStateName` 对齐基类：`return GetExtendedGameStateString(GetStateEnum())`（框架态用 `GetGameStateString`）。**禁止** `return "Foo"` 字面量。名表 `[0]=""`。
**Relink 场景身份（强制）**：本阶段有独立 Recommend/Submit/Result（或等价固定交互）→ 必须有自己的 `MsgRelinkOn*` + `SendSceneOnRelink*`；`OnRelink` **一次** `SendScene`，阶段袋嵌在场景包里。**禁止**委托 `SendSceneOnRelinkTakeFirst`/`Action` 再拆包发 Recommend/Power。D 类中态只承载**无法固定到当前阶段**的残留规则态，不替代本阶段场景包（`fw-mah-mid-state-short`）。闸门 `G8_RELINK_DELEGATE_OTHER` / `G8_RELINK_UNPACK_THEN_SCENE`。

## 1.1 源文件按大类合并

`com_<kind>.h` → 一对 `*.h/*.cpp`；同头多派生类共文件。禁按派生类再拆。

## 1.2 文件名模式

系列 `common_game_com_<kind>`；玩法 `game_com_<kind>`。类名可带 `Step`，**文件名禁** `*_step`。G8。

## 2. 签名硬约束

`bool OnRelink(int16_t)`；`void DoActionEnd()`（无参）；进入/离开 `Execute()`/`End()`；发包走 `GetContext()->SendXxx()`。

## 3. 最小重写

只 override 真差异。空转发 / 仅 LOG / 薄 `OnRelink`（同父类 Relink 路径）→ **删**。整文件无差异 → 不建类，焊父类。G8。

## 3.1 权限分层

单动作限制 → 各 `*Step::Judge`；**胡权发权 → `TestHu`**（`Judge*` 调父类 `TestHu`）；**落地 → `CheckHu`**（Execute）。禁把缺门/发权塞进 `CheckHu`。Action 只跨动作真钩子。禁 `FilterCombos`/`CollectActions`/`BuildPower` 族。SPEC 有才落地 Judge，无则勿脑补。缺一色只在 `InitSuits`。G10 / G6 `G6_HU_POWER_IN_CHECKHU`。

## 3.2 环迁移归属

拓扑在 InitStep。操作 Step：`ChangeNextStep(..., GetNextStep())` / `OnEndResult()`。禁按 `GameState::k*` 手写 `JumpToStep`。自摸胡委托 `TestHu`。G8。

## 3.3 流局

复用 `TakeStep::IsDrawn()`（`CountWalls` + `GetDrawnCnt`）。禁平行「剩余可摸数」。G8。

## 4. Accessors 宏

common：`DEFINE_COMMON_GAME_ACCESSORS()`；玩法：`DEFINE_GAME_ACCESSORS()`。const/include 见 `fw-mah-api-signatures-short` §1.1。
