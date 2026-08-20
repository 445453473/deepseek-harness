<!--
@xc.asset id: fw-mah-algorithm-short
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: algorithm short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

<!-- weak-model card；细则见 algorithm-full.md（默认不挂） -->

# Algorithm（弱模型短卡 · 只改 may_edit）

写 `*_algorithm.*` 时强制。本卡**不管** `IsFanType*` 正文（见 fantype 卡）。

## 必须（7）

1. `class CommonGameAlgorithm : public Algorithm`；玩法层默认 `class GameAlgorithm : public CommonGameAlgorithm {};`
2. 系列 `XxxFanFuncParams : public TFanFuncParams` + `NewFanFuncParams()`
3. `MakeFanFuncParams` override：**先** `Algorithm::MakeFanFuncParams(...)`，再补系列字段
4. **扩展 Params 必须进 Hu/TestFan 路径**：判番入参用 `NewFanFuncParams()` 产物（或框架已走工厂）；**禁止**栈上 `TFanFuncParams` + `dynamic_cast` 失败就 `return true`（扩展字段永不填）。有 `TestFan`/`CalcFanPoint` override 时：**发权**须 ② override **`TestHu`**（`Judge*` 继续调父类 `TestHu`；工厂进 `TestHu`）；**落地**才是 `CheckHu`（Execute：记胡座 / `MsgHuEx`；override 只为工厂/组包，**禁止**把缺门/已胡/起胡等发权资质塞进 `CheckHu` 再让 `Judge*` 改调它）。**禁止** Hu 卡写「`TestHu` ①」交差；**禁止**只 ② `CheckHu`、`TestHu` 保持①。**禁止** `CountFan` 后再 `CountFanPoint` 盖掉点数；`MakeFanFuncParams` **禁止**把 `ten_wind_*`/`gang_piao_order` 硬置 0 并写「后续卡」

5. `SetBasicFanIds` / `SetAddonFanIds` / `SortFansByMult`（或 Init 明确调用且本类提供）
   **调用边**：`IGameInterface::GetAlgorithm()` 返回 `Algorithm*`。系列方法（本条 + `NewFanFuncParams` / `CalcFanPoint` / `Recommend*`）必须先 `dynamic_cast<CommonGameAlgorithm*>`（或走 Step `DEFINE_*_ACCESSORS`）。**禁止** `game_interface->GetAlgorithm()->SetBasicFanIds`（编不过；闸门 `G8_IFACE_ALGO_SERIES_CALL`）
6. 需互斥/叠加 → `TestFan` override；拆牌/听胡**委托基类**（禁自写第二套引擎）
7. **路径 B**：Init 已 `AddFan`/登记组合档（`Get*FanId`/`register_combo`）→ `TestFan` **必须**调 `XxxFanType::Get*FanId` 合成；**禁止**「跳过合成 / 尚未含组合番」注释交差
8. **`TestFan` 四段对齐框架语义（强制 · `fw-mah-fan` §2.1）**：
   - Phase1 扫 `sorted_basic_` **全选**（禁「基础高倍命中即停」）
   - Phase2 组合合成（路径 B 时）
   - Phase3 扫 `sorted_addon_`；`SetAddonFanIds` 非空则**禁止**空循环交差；叠加改走结算叠乘（非 AddFan）须 Init **显式** `SetAddonFanIds({})` 并注释
   - Phase4 互斥：`InitFanType` 只 `AddFanFanRep` **声明冲突组**；override `TestFan` **必须** `CanCon`/`CanFanFanCon` 消费该表（**表与 TestFan 同轨**）。**禁止**只 `push_back` 全中、既不 `CanCon` 也不取高。降档/减根等表表达不了的，才允许 `CanCon` 之后后处理

## 禁止（勿抄反例骨架）

- 仅 `IsHu`/`GetTingMahs` 薄包装交差
- server 再抄一套 `TestFan`/`MakeFanFuncParams`（双实装）
- `MakeFanFuncParams` 里 `if (!hp) return true` 当「兼容」却从不走工厂
- Init 注册了组合番，TestFan Phase2 空跳过
- override `TestFan` 只扫 basic、既无互斥也无 addon 段
- 通读千行他系列 `.cpp`；只看 ctx / `.bp.md` 摘录
- 抄脚手架 `game_simple`「基础段两两 `AddFanFanRep`」全家桶；他系列 `InitFanType` 不是互斥表蓝本
- 表填全家桶 + TestFan 另写相反 if 链（双轨；表变死表）
- 把 `CalcFanPoint`/`TestFan` 当总分封顶；分项 `AddWinLost` 顶破 cap（**RC-SETTLE-ASSEMBLE** / `fw-mah-settle` §4）

闸门：**G6** `G6_FAN_PARAMS_CAST_BAIL` / `G6_HU_NEW_FAN_PARAMS` / `G6_HU_POWER_IN_CHECKHU` / `G6_COUNTFANPOINT_OVERWRITE` / `G6_MAKEFAN_HARDZERO` / `G6_DUO_XIANG_MISSING` / `G6_COMBO_SYNTHESIS_SKIPPED` / `G6_ORPHAN_COMBO_MAPPER` / `G6_FAN_BASE_MUTEX_BUCKET` / `G6_FAN_MUTEX_TABLE_DEAD`；**G8** `G8_IFACE_ALGO_SERIES_CALL`。

细则：`algorithm-full.md`（主 Agent 勿默认塞进 prompt）。
