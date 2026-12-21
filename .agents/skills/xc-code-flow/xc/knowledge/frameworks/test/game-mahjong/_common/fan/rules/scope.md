# 番型范围与需求覆盖

> 本文件是 fan 需求纳入、数量口径与挂阶的唯一事实源。
> 下游经 `1-sources/feature-rules/fan.yaml#docs.scope` / `cli.py features --doc fan` 读取；跨类型总表与 3-req 抽取/分类见 [`../../ladder/req-coverage.md`](../../ladder/req-coverage.md) §5～§7。

## 1. 纳入范围

只纳入与下列直接相关的需求：

- `hld_fan` / `arch.fans` 冻结枚举中的每一番（组成限制、财神档、过程限制）；
- 胡法（自摸 / 点炮 / 抢杠）在本游能力内的验收；
- 番型结算倍数 / 绑定对照（期望结算侧）；
- 测番时全局门槛的测试立场（关门槛验认番 vs 测门槛本身，见 `fan-stages.md` §0.1.1）。

## 2. 排除范围

- 吃碰杠权限窗口与操作资格（属 operation）；
- 纯配置 / 创房 / 上庄展示；
- 本游能力明确不做的胡法段（按能力 `hu.*` 裁切，不进对应段）。

## 3. 数量与集合（设计为准）

| 规则 | 口径 |
| --- | --- |
| 数量 | 以 `1-sources/arch.yaml` `fans` / `hld_fan` **设计枚举项数与集合**为准，不是 ladder 启用阶个数 |
| 铺表 | 每个应对测枚举至少一行 `in` 需求，落到可挂启用阶（一对一或经 `fan-match` 归并） |
| 阶梯复用 | 模板阶只提供逻辑与依赖；**能挂上且依赖闭包可用 → 直接复用该阶** |
| 模板多余阶 | 对本游设计枚举无落点的启用阶 → `waived`（写 `no_fan_in_stage` 等依据） |
| 禁止 | 用一条键形 `REQ-*-KBCARD` 点名全集代替按枚举挂阶；禁止用 ladder 阶数冒充设计数量 |

## 4. 覆盖与选卡（KB 优先）

| 库里情况 | 覆盖 | 组合匹配 | 4-case |
| --- | --- | --- | --- |
| 同名同功能卡（本游/`fan-match` 同家族，含未挂 `data/`） | 基座 / 复用 | `exact` | `base-cases.md` |
| 功能不同或无卡（含同名不同功能、异名近邻） | **派生** | `new` | `derived-cases.md`；可 `based_on` 种子；Agent 按阶「必须看见 / 改什么」设计场景 |

- **无 ladder 基准例 ≠ 无卡**：仍须扫 `data/`；有同名同功能卡则 `exact`，禁止因此强制 `new`。
- **只认 `exact`|`new`**（`-M01`/adapt 硬红，须迁）。真源：[`../../ladder/new-game-onboarding.md`](../../ladder/new-game-onboarding.md)。
- 无可用卡 **不得** `waived`（本游声明要测该枚举时）；细则见 [`../../ladder/req-coverage.md`](../../ladder/req-coverage.md) §1/§3。
- 分类准入、套归属、财神档、waived 细节见 `../../ladder/fan-stages.md`；阶段清单见 `../../ladder/ladder-list.md`。
- **写卡业务规则**（牌张/垫牌/开关/结算）：见 [`case-authoring.md`](case-authoring.md)。
- **清理后重生流程**：验证面 `fan-regen-skill`（入口 stub：[`regen-playbook.md`](regen-playbook.md)）。

## 5. 匹配（类似判据）

候选 = 满足需求家族判别的 KB 番型（`fan-match`）；同名同功能 → `exact`；`src` 冲突 / 组合有差 / 异名近邻 / 无同家族 → `new`（只认 `exact`|`new`）。
家族机制见 `families.md` / `composition-vocab.md`。
