<!--
@xc.asset id: fw-mah-common-mistakes-short
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: common mistakes short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 易错点（短卡片 · 提交前扫一眼）

> 长对照表见 `fw-mah-common-mistakes-full.md`（不进 `domain_cards`）。本卡按域索引；细则打开对应短卡。

## [全局]

改 `mah_frame/**` → 继承 virtual。玩法 `public CommonGameXxx`。stub 须空类。业务整数用 `int32_t`。C++11 禁 `make_unique`。注释 UTF-8（禁 `????`）。座位 `INVALID_SEAT`。无牌 `MV_NONE`。

## [Logic / 入口]

`DYNAMICCREATE` 只在玩法 `game_logic.cpp`。XYID 只在 `.proto`。Logic 从 `OnGameStart` 起。→ `fw-mah-logic-short`

## [Step]

③身份 / Relink / 最小重写 / 权限分层 → `fw-mah-step-types-short` §1.3 / §3。
胡权发权 → `TestHu`；落地 → `CheckHu`。禁 `Judge*` 改调 `CheckHu` / 缺门塞进 `CheckHu`（**G6** `G6_HU_POWER_IN_CHECKHU`）。
`GetStateName` 走名表（禁写死 `"Foo"`；名表 `[0]=""`）。③ Relink 禁委托 TakeFirst/Action 再拆 Recommend（自有 `MsgRelinkOn*` + 一次 `SendScene`）。D 类中态不替代固定阶段场景。禁 mega Start、禁 `Result::Enter()`、禁空壳 HuChoose、禁 Action 裁单动作 power。文件按大类合并（§1.1/1.2）。

## [InitStep]

首行 `DelAllStep`；`CreateStep<T>`；`AddNext`/`AddNexts` 按焊装图（进 Action 须 `AddNexts`）；组墙每花色一次本色 COUNT。②有 Judge/Execute 差异须焊该类，禁框架父类（**G8** `G8_INITSTEP_ORPHAN_OVERRIDE`）。→ logic-short §3.6–3.9

## [Data / Config]

AutoProperty；`ResetOffline` 不洗局内态、禁 `clear(seat)`。JSON 在 Logic `LoadBox*`。花色 `GetSuit`/`mah/MAH_DIVIDED==suit`（禁 `+1`）。→ `fw-mah-data-config-short`

## [结算]

分项只落 Data 明细；加总后一次总分封顶再 `SetWinLost`。禁分项 `AddWinLost` / 先封顶再加项。`CalcFanPoint`=番倍钳制≠总分 cap。冻结轴下声明不成立的分项须显式分支（**RC-SETTLE-AXIS**）。→ `fw-mah-settle` §4–§5 · **RC-SETTLE-ASSEMBLE**

## [番型 / 算法]

`IsFanType*` + `AddFanType`；禁 FanEntry 静态表。组合番二选一。资格不进 `IsFanType*`。互斥走声明表+`CanCon`（禁脚手架基础两两全家桶 / 表与 if 双轨）。→ `fw-mah-fantype-short` / `fw-mah-algorithm-short`

## [CMake / 工程]

须改 `CMakeLists.txt` + `add_game_targets`。真实 game_id 落地后删 `version/10000.cpp`（simple 除外）。→ `fw-mah-cmake-short`

## [协议 / 牌值]

禁平行 Op/Notify/Enter。财神→`MsgJoker`；得失分→`WinLost`；胡番→`MsgHuItem`。牌值 `MV_*`。→ `fw-mah-proto-short` §0.1 / `fw-mah-tile-encode-short`
