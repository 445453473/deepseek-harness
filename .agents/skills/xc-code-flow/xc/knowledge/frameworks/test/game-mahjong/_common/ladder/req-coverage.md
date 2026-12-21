# 需求覆盖口径（按类型）

> 本文件是 `3-req` / `4-case` **按类型怎么定范围、挂阶、派生**的唯一事实源。
> Skill / 管线只读本口径（经 `1-sources` 指纹与 `features --doc`），**不内嵌**类型业务规则。
> 阶段清单仍只在 [`ladder-list.md`](./ladder-list.md)；分类方法见 `fan-stages.md` / `operation-stages.md`。
> **KB 优先分流（与本文一致）**：[`new-game-onboarding.md`](./new-game-onboarding.md)。

## 0. 与 sources / 3-req / Skill 的分工

| 产物 | 含义 |
| --- | --- |
| `1-sources/ladder.yaml` | 公共脚手架冻结（来自 `ladder-list.md`）；**不是**本游裁剪结果 |
| `3-req/requirements.md` | 本游对启用阶的去向（`in` / `waived` / `unstaged`） |
| 改 `ladder-list.md` | 仅当出现合法 `unstaged` 且确认扩公共模板 |
| Skill `3-test-base-skill` | **只**定 A→E 步序与产物表头；业务填法看本文件 §5～§7 |

本文件约束「怎么定去向」与 3-req 业务抽取/分类；有哪些阶、依赖与必须看见仍只在 `ladder-list.md`。

## 1. 设计主轴

| 原则 | 口径 |
| --- | --- |
| 单位 | **ladder 启用阶**（或挂得上的阶） |
| KB 优先（**全类型**） | 身份=`名：功能项`。**同名同功能** → 覆盖 **复用/基座**，匹配 `exact`；**功能不同或无卡**（含同名不同功能、异名近邻）→ 覆盖 **派生**，匹配 `new`（可 `based_on` 近邻/同名旧卡）。**只认 `exact`|`new`**。详见 [`new-game-onboarding.md`](./new-game-onboarding.md) |
| 无 ladder 基准例 ≠ 无卡 | `ladder-map` 未挂基准例时，仍须扫本游/基座 `data/`；有**同名同功能**卡则 `exact`，禁止无卡却因缺基准例强制跳过 |
| 无同名同功能才派生 | 覆盖 **派生**、状态 **`in`**；`4-case` 派生行 `知识库匹配=new` |
| waived | **仅**本游能力明确不做，或类型口径允许的模板多余阶；须写依据 |
| 禁止 | 用「无基准例；先补基座」或「库里暂时没有」把应对测项标成 `waived` |
| 挂不上 | 清单无对应阶 → `unstaged` + 挂阶建议；不是 `waived` |

## 2. 类型口径（不一样）

| 类型 | 数量 / 范围以谁为准 | 基座阶梯怎么用 |
| --- | --- | --- |
| **FAN 番型** | **设计数量为准**（`arch.fans` / `hld_fan` 冻结枚举项数与集合） | 模板阶只提供阶梯逻辑与依赖；**能挂上、依赖闭包当前可用的阶直接复用**；对不上设计枚举的多余启用阶可 `waived`（本游不测该模板阶） |

FAN 挂阶前工作序（硬）：一次导出（§5）→ 事实单补组合/关系（§6.2）→ 规范化 / 家族 / 挂启用阶（§7）→ 必要时才读 [`fan-stages.md`](./fan-stages.md) 主维。组合键/关系/门清二定义/单差分：**只读** [`../fan/composition-vocab.md`](../fan/composition-vocab.md) 与 `fan-stages`，本文件 §7 不复述键域。
| **OP 操作** | **无单独设计清单时，以基座启用阶为全量**，再按本游能力增减 | 先按基座 enabled OP 铺齐（§6.1 能力单）；本游无的能力再 `waived` 并写依据；缺能力反向要测则 `unstaged` 或新增 |

硬禁：

- **FAN**：禁止用「ladder 上有多少 FAN 启用阶」代替设计枚举数量；禁止只写一条键形 `KBCARD` 点名全集却不按枚举挂阶。
- **OP**：增减依据写在需求「依据 / 说明」；增减后仍须满足阶梯完整性（启用且要测的阶有去向）。
- 两端：禁止因「基座无卡 / ladder-map 无基准例 / 先补基座」将应对测项标 `waived`。

细节分型见：

- FAN：[`../fan/rules/scope.md`](../fan/rules/scope.md)
- OP：[`../operation/rules/scope.md`](../operation/rules/scope.md) §6

## 3. 起点阶 / 选卡怎么写用例

| 情况 | 做法 |
| --- | --- |
| 本游或基座已有**同名同功能**卡（含未挂但用途对上的 `data/`） | 锚点 `exact`，`kb_ref` 指该卡；`基于用例` 空；覆盖 **复用** 或 **基座** |
| 同名但功能不同；或仅异名近邻；或各库无同名同功能 | 锚点 `new`，`kb_ref` 可 `—`；`基于用例`/`based_on` 可指同名旧卡或近邻作种子；依据写清；覆盖 **派生** |
| ladder 有基准例且与功能一致 | 可 `exact` 该基准例 |
| 有「基于阶」且该阶本游要测 | 锚点 `基于用例` 取基于阶用例（或 KB 来源）；无同名同功能时同上一行 `new` |
| 有「基于阶」但该阶本游 `waived` | 超基座起点：有同名同功能则 exact；否则 `new` + 依据 |

**禁止**因缺 ladder 基准例而跳过该阶、或有同名同功能卡仍强制 `new`。
**只认** `exact`|`new`（同名不同功能 ≠ 继续旧句，见 `new-game-onboarding`）。
`case_ready`：派生行 `kb_match=new` 但能命中**同名同功能**可用卡 → **硬红**（须改 exact）。
`case_ready`：派生表挂 `exact` → **硬红**（exact 迁 `base-cases`；adapt 须迁 exact 或 new）。
出稿：`exact` 由 CLI 从 KB 复制；`new` 自写。
`new` 路径由类型 `feature.yaml` 声明（**选卡仍全类型 KB 优先**）：

| `new_requires_kb` | new 怎么走 | 例 |
| --- | --- | --- |
| `false`（**默认**；FAN/OP 现行） | 无同名同功能 → 派生自写 `scenario`（xtemp）→ **全绿后** promote `add`；禁止指定前落未验证卡 | FAN、OP |
| `true`（遗留/特殊语义库存） | 须先补本游戏库 KB 卡再挂 exact；无 kb_ref → `spec_ready` 硬红 | 仅显式声明的类型 |

派生单差分 / 门清 / `mode-mark`：只读 [`fan-stages.md`](./fan-stages.md)，不在本文件展开。

## 4. 与 waived / sync-waive 的边界

| 合法 waived | 非法 waived |
| --- | --- |
| `waive_when` 命中（无报听 / 无飘 / 无财神…） | 「ladder-map 无基准例」 |
| FAN 模板启用阶对本游设计枚举无落点（`no_fan_in_stage` 等，见 `fan-stages.md`） | 「先补基座再测」 |
| OP 本游规格明确无该能力 | 仅因 KB 卡缺失 |

跨类型 sync-waive 仍按 `fan-stages.md` §2 / `operation-stages.md` §5，不在本文件重复展开。

## 5. 一次导出（写 3-req 前）

Skill 只规定「导出一次后关闭 sources」。**导出哪些字段**以本表为准；禁止拆成多次去翻 `spec` 验收 / `ladder` / `assets`。

| 块 | 字段 |
| --- | --- |
| 启用阶 | 阶ID、大类、小类、组合签名、维度、`waive_when`、必须看见（一行） |
| 禁用套 | 阶ID + 组合签名（只用来删多写的键，**不入** `requirements.md`） |
| `arch.fans` | 番ID、名称、倍数、`source_cards`、这些卡在 `spec.yaml` 的验收原文 |
| `config_keys` | key、默认、note |
| `assets` capabilities | 动作开关、财神模式、胡法、杠后补牌、自回合过 |

`fan-stages` / `operation-stages` **整篇不预读**；仅当某番对不上任何启用阶签名时，打开该番对应小节。组合键 / 家族 / 关系形只读 [`../fan/composition-vocab.md`](../fan/composition-vocab.md)。

## 6. 抽取单（业务填法）

三张单填完再分类。Skill 只定列名与「写表前只做一次」；**每格填什么**以本表为准。

### 6.1 能力单（OP）

每个启用 OP 阶一行。材料：插件声明必扫的 `spec` 条目、`config_keys`、`assets` capabilities。

| 阶ID | 有/无 | 证明条目 | 配置键 | 依据一句 |
| --- | --- | --- | --- | --- |

| 规则 | 口径 |
| --- | --- |
| 有 | 规格明确该能力存在，或配置键可开（如 `chi_pai`）；**不要**因默认 `false` 写成无 |
| 无 | 规格明确无该能力，或 `waive_when` 命中（无报听 / 无飘 / 无财神…）；依据引条目或 `waive_when` 词 |
| 飘相关 | 本游无 `flip` 时：有固定财神仍可因 **无飘** waived；依据写 `no_piao`，**禁止**写成「无 flip」或「无财」 |
| 漏碰 / 吃禁手 | 须规格有漏碰或吃满次禁张；吃成功后不能立即杠 ≠ 吃禁手（归 CHI 说明） |

### 6.2 番型事实单（FAN）

每个 `arch.fans` 一行。此步**不**判家族、**不**挂阶、**不**跑 `fan-match`。

| 番ID | 名称 | 来源卡 | 组合草稿 | 关系草稿 | 配置门槛 |
| --- | --- | --- | --- | --- | --- |

| 规则 | 口径 |
| --- | --- |
| 读哪些验收 | 只读该番 `source_cards`（及卡内显式引用的同主题卡）；禁止扫全库再回头抽 |
| 组合草稿 | 按词表**键序**只写验收里决定的键；没写到的键留空；不写全域值与被蕴含值 |
| 关系草稿 | 只记卡上的替代 / 叠加 / 减番；没有就空；靶用语义键或登记靶（见词表） |
| 配置门槛 | 创房键分档、开关；全局门槛写 `HUP-*` 引用，不塞进组合 |
| 财神档 | 按 `fan-stages` §0.3 落入 forbid / optional / require；本步可在草稿注 `cai=`，不因此跳过枚举 |

### 6.3 阶单

启用阶：阶ID、大类、小类、组合签名、维度、`waive_when`。禁用套签名单独列，不抄进需求表。

## 7. 分类与挂阶（业务）

只读事实单 + 词表 + 阶单。Skill 步 B 调用本表；禁止回头读验收。

| 步 | 口径 |
| --- | --- |
| 1 规范化 | 组合草稿 → 词表规范串；不合法只改草稿 |
| 2 家族 | 取判别的**最高优先**家族（词表「家族」表） |
| 3 挂阶 | 取「需求组合蕴含其签名」的**启用**阶里最具体的一个 |
| 4 禁用套更具体 | 若更具体的是 `deferred` 阶：删掉多写的那个键后再挂启用阶；**禁止**把禁用套写入阶段ID |
| 5 空阶 | 无番落入的启用阶 → `waived`（`no_fan_in_stage` 等），依据用能力单 / 事实单已有句 |
| 6 配置分档 | 同一枚举因配置分档才拆第二行；分档写在「条件」，不新造阶 |
| 7 覆盖 vs 匹配（全类型） | 挂阶后按名功能扫库（FAN 另跑 `fan-match`）：**suggestion=`exact`**（同名同功能）→ 覆盖 **复用/基座**；**suggestion=`new`**（功能不同或无卡）→ 覆盖 **派生**。只认 exact|new。基座/复用行阶段ID 可空（进 KB 批次）；派生行挂启用阶 |

挂不上启用阶 → `unstaged` + 挂阶建议（见 §1）；不是 `waived`。扩 `ladder-list` 须人确认，Agent 不得擅自加阶。

### 7.1 「组合匹配」怎么定（硬）

| 规则 | 口径 |
| --- | --- |
| 谁说了算 | `cli.py fan-match --apply` 写回建议；**业务真源是同名同功能**（见 onboarding）。禁止先猜再手抄 |
| 时机 | 组合列与挂阶已定并写入 `requirements.md` 之后、`check` 之前 |
| 只改一列 | `--apply` 只改「组合匹配」；禁止为此改组合 / 阶段ID |
| 覆盖跟随匹配 | exact → 复用或基座；new → 派生 |
| 不采纳 | 机械建议与「同名同功能」冲突（异名近邻、同名不同功能却非 new）→ 手改 `new`/`exact`，来源写理由 |

常见易错（业务）：

| 错 | 对 |
| --- | --- |
| 全求人写 `src=discard` 去「更贴」点炮 | DP 为 `deferred`；不写该键，接炮限制写需求说明 |
| 门清允许暗杠却挂 `FAN-NJ-MENQING` | 挂 `FAN-NJ-MENQING-AN`；另一阶 `no_fan_in_stage` |
| 抢杠加番关系写 `叠加:qianggang` | 用 `叠加:主型`；禁止胡法键（见 `fan-stages`） |
| 无飘写成「无 flip / 无财」 | 写 `no_piao`；有 `fixed` 财神时仍可测非飘阶 |
| 因默认关吃牌 waived CHI | 有 `chi_pai` 键 → 条件写 `chi_pai=true`，状态 `in` |
| 组合匹配先写 `new` 再手改 12 行 | `fan-match --apply` 一次回写 |
