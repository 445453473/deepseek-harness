<!--
@xc.asset id: fw-mah-algorithm-full
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: algorithm full
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

<!-- full detail；默认不挂 domain_cards。弱模型热路径用 fw-mah-algorithm-short.md -->

# Algorithm（完整细则 · 非默认挂载）

写/改 `common_game_algorithm.*` / 玩法 `game_algorithm.*` 时参考。

## 1. 职责分层

| 层 | 标准内容 |
| --- | --- |
| 框架 `Algorithm` | 拆牌/听胡/财神/`AddFan`/`TestHu*`/`TestWait*`（**禁改框架**） |
| 系列 `common_game_algorithm` | **扩展面**：覆写虚方法 + 系列 `XxxFanFuncParams` + 基础/叠加番缓存 |
| 玩法 `game_algorithm` | 默认 **空 stub**；仅 design 标明玩法独有差异才覆写 |

**禁止**：只写 `IsHu`/`IsQiDui`/`GetTingMahs` 薄包装交差，却无 `MakeFanFuncParams`/`TestFan`/`SetBasicFanIds` 面。

## 2. 必须落地的扩展面

首款 common 算法卡验收须覆盖（可分卡：契约 `.h` → 实现 `.cpp`）：

1. **继承** `class CommonGameAlgorithm : public Algorithm`
2. **系列参数类型**：`XxxFanFuncParams : public TFanFuncParams`
3. **`NewFanFuncParams()`**：工厂返回系列参数
4. **`MakeFanFuncParams(...)` override**：先调 `Algorithm::MakeFanFuncParams(...)`，再补系列扩展字段（从 ServerData/Config）
5. **番型分类缓存**：`SetBasicFanIds` / `SetAddonFanIds` / `SortFansByMult()`（从基类 `ft_defs_` 取倍数）
6. **`TestFan` override**（系列若需互斥/叠加）：Phase1 全选基础 → Phase2 路径 B 合成 → Phase3 全选叠加 → Phase4 仅对 `InitFanType` 声明冲突组 `CanCon` 裁剪（`fw-mah-fan` §2.1）；**禁止**「基础高倍命中即停」与脚手架基础段两两 `AddFanFanRep`；点数走 `CalcFanPoint` 或基类
7. **Step 调用链**：`MakeFanFuncParams` → `TestHu`/`CountFan` → `TestFan`/`CalcFanPoint`
8. 拆牌/听胡：**直接用基类** `TestHuEx` / `SepHuStands` / `TestWaitEx` / `Joker*`；允许薄封装，**不能替代**上列扩展面

玩法独有能力（定缺、鸡豆、自定义拆分校验等）仅在 design 要求时添加；无则不要抄无关玩法整袋。

## 3. 与 FanType / Init 的边界

| 模块 | 做什么 | 不做什么 |
| --- | --- | --- |
| `*_fan_type` | 纯静态 `IsFanTypeXxx(const TFanFuncParams*)` | 不建取高引擎、不持状态 |
| `*_algorithm` | 参数工厂、`TestFan` 取高/互斥、可选 `CalcFanPoint` | 不写具体番判定正文 |
| `Init::AddFanType` | `GetAlgorithm()->AddFan(...)` + `SetBasic/Addon` + `SortFansByMult` | 不在 fan_type 静态 map 注册 |

判定函数细则见 `fantype-full.md` / `fw-mah-fantype-short.md`。

## 4. server stub

```cpp
class GameAlgorithm : public CommonGameAlgorithm {};
```

禁止在 server 再抄一套 `TestFan`/`MakeFanFuncParams`（双实装）。

## 5. 禁止

- ❌ 不继承 `Algorithm`，自写拆牌/听牌引擎
- ❌ 仅 `IsHu`/`GetTingMahs` 包装，无参数工厂与 `TestFan` 面
- ❌ 在 Algorithm 内维护 FanEntry `static map` / `InitDefaultRegistry`
- ❌ Step 里手算番倍绕过 `GetAlgorithm()->TestFan`
- ❌ 手改框架基类「补能力」
- ❌ 短卡/验收写具体系列仓库路径当蓝本（用本卡 API 清单即可）

## 6. 验收口令

- [ ] `: public Algorithm`；server 默认 stub
- [ ] 有系列 `XxxFanFuncParams` + `NewFanFuncParams` + `MakeFanFuncParams`（先调基类）
- [ ] 有 `SetBasicFanIds`/`SetAddonFanIds`/`SortFansByMult`（或 Init 明确调用且 Algorithm 提供）
- [ ] 需互斥/叠加：有 `TestFan` override；否则书面说明复用基类默认并仍走 `AddFan`
- [ ] 拆牌/听胡委托基类 API；无第二套引擎
