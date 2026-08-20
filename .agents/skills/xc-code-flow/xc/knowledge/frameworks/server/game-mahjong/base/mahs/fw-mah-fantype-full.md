<!--
@xc.asset id: fw-mah-fantype-full
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: fantype full
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

<!-- full detail；默认不挂 domain_cards。弱模型热路径用 fw-mah-fantype-short.md -->

# 番型（完整细则 · 非默认挂载）

标准：本卡 + `fw-mah-fantype-short`；Init `AddFanType`→`AddFan`。
**Algorithm 扩展面**（`MakeFanFuncParams` / `TestFan` / `SetBasicFanIds`）见 **`algorithm-full.md`**，本卡只约束判定函数。

## 1. `CommonGameFanType` 职责（只做这个）

1. **纯静态判定工具类**：可 `= delete` 构造/析构；**禁止**实例成员业务状态。
2. 核心是一组
   `static bool IsFanTypeXxx(const TFanFuncParams* p);`
3. **无副作用**：不读写 ServerData、不发包、不维护全局 `std::map` 注册表。
4. 需要扩展字段：定义 `XxxFanFuncParams : public TFanFuncParams`，判定内 `dynamic_cast`；参数工厂在 **Algorithm**（见 algorithm-short）。
5. 取高 / 互斥 / 排序：**交给 Algorithm `TestFan`** + Init `SetBasicFanIds`/`SetAddonFanIds`/`SortFansByMult`；**禁止**在 fan_type 自建 `ResolveHighestFans` / `CalcFanMultiplier`。

## 2. 注册到框架（Init，不是 fan_type 静态表）

1. 在 `CommonGameInit::AddFanType`（或玩法 `AddExtraFanTypes`）里注册。
2. 标准路径：
   `GetSvrCfg()->GetFanMult(fan_id)` → `>0` 才
   `GetAlgorithm()->AddFan(fan_id, name, mult, IsFanTypeXxx)`。
3. 可用 **Init 内局部** `FanEntry{id,name,func,is_basic}` 列表驱动循环；该列表是 **Init 的编译期常量表**，不是 `CommonGameFanType` 的 `static std::map` + mutex。
4. Logic **禁止**自造 `RegisterAllFans` 代替 `InitAlgorithm`。标准入口：
   `GetGameInit().InitAlgorithm(this)` → 内部 `Algorithm::Init`（+ SeedRng）→ `AddFanType`（+ InitFanType/分类缓存）。
   `RegisterAllFans` 若历史存在，只允许是 `InitAlgorithm` 内对 `AddFanType` 的薄封装，**不得**从 Logic 直接调用。

## 3. ID / 枚举

1. 番型 ID 用系列绝对段（见 `tpl-ci-id-segments.md` / registry）；**禁止** `0..N-1` 当「表行号枚举」当框架 fan_id。
2. Excel `fanId` 若业务从 0 起：在 Config/`GetFanMult` 映射到框架段，**不要**把 `kPingHu=0` 直接 `AddFan`。
3. 禁止 `game_id×1000` 乱编段。

## 4. 分层（首款强制 · 调用方共置）

| 层 | 标准内容 |
| --- | --- |
| `common_game_fan_type` | **首款：全部/绝大部分** `IsFanType*`；路径 B `Get*FanId` 若 `CommonGameAlgorithm::TestFan` 合成 → **同落 common** |
| `<game>_server/game_fan_type` | **默认 stub 空派生**；仅本玩法 `GameAlgorithm::TestFan` override 才合成时，才放组合番映射 |
| `common_game_init` / `game_init` | `AddFanType` 接线；倍数来自 Config；由 `InitAlgorithm` 调用 |

## 4.1 判定质量底线

见 `fw-mah-fantype-short` §9：档位精确 `==`；杠开须杠后摸证据；扩展字段只读 `MakeFanFuncParams` 已填输入。

## 5. 禁止（新系列常见错）

- ❌ `CommonGameFanType` 内 `static std::map` + `InitDefaultRegistry` / `LoadFanList` / `mutex` 当「番型模块本体」
- ❌ 在 fan_type 实现完整「取高引擎」替代 `TestFan`
- ❌ 完成标准写「落地 54 条 FanEntry 注册表」却无 `AddFan(IsFanType*)`
- ❌ common 只留 PingHu/QiDui，其余 `IsFanType*` 全堆在 `<game>_server/game_fan_type.cpp`
- ❌ 把 Excel 行结构直接当成框架 `AddFan` 的 API

## 6. 验收口令

- [ ] 每个对外番型有 `IsFanTypeXxx`（或明确共享入口 + 档位 lambda）
- [ ] Init/`AddFanType` 对每个开启番调用了 `Algorithm::AddFan`
- [ ] 倍数来自 `GetFanMult` / Config，不是 fan_type 全局 map
- [ ] 无 fan_type 内自建 Resolve/Calc 总倍数流水线（除非卡片明确授权）
- [ ] ID 落在系列段，非 `0..53` 表行直挂
