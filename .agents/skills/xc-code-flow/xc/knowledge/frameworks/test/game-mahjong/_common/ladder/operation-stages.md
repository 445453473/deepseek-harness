# 操作阶梯分类方法

> 只写操作怎么分套 / 分类 / 识别 / waived；**阶段清单、依赖、每阶必须看见与不要夹带只在 [`ladder-list.md`](./ladder-list.md)**。大类登记见 `taxonomy.md` §operation；番型分类见 [`fan-stages.md`](./fan-stages.md)。
> 当前启用 OP-NJ、OP-GJ；OP-FJ 为 `deferred`，定义保留、不进执行序（套状态见 `ladder-list.md` §0）。

## 0. 范围与三套阶号

**胡（自摸/点炮/抢杠胡）→ 只在 `fan-stages.md` 验收；本文件不设胡阶。**
番型侧按**组成 + 财神等限制**识别命中番，不靠番型名指定（见 `fan-stages.md` §0.1）。

同窗若出现「胡」按钮：只许验证选吃/碰/杠/过；**禁止**点胡当操作通过条件。

### 0.0 分类准入（先于执行序）

操作能力也要先划进**套 → 大类**（必要时注明小类主题），再按 `ladder-list.md` 开阶。未登记类不得临时发明顶层大类。

| 步 | 做什么 | 通过 |
| --- | --- | --- |
| 1 | 本游操作能力清单闭合（1-spec + hld_flow/config） | 无遗漏 |
| 2 | 判套 → NJ / GJ / FJ（或 waived） | 每条能力有且仅有一套主归属 |
| 3 | 判大类 → taxonomy §operation 唯一 `class_id` | 与 taxonomy 一致 |
| 4 | `main-chain` 等有小类时判 `subclass_id` | 与 taxonomy 一致；无小类则 `—` |
| 5 | 写出 `operation-checklist` / `ladder-map` | 无「待定」 |

### 0.1 三套前缀

| 套 | 前缀 | 含义 | 本游怎么用 |
| --- | --- | --- | --- |
| **NJ** | **OP-NJ-*** | **通用**：吃碰杠过过程不依赖财神；剔财神后仍成立 | 无财神系统只跑 NJ；有财神先跑完 NJ 再开 GJ/FJ |
| **GJ** | **OP-GJ-*** | **固定财神**：飘等用到财神的操作能力 | 无财神/无飘 → 整套 **waived** |
| **FJ** | **OP-FJ-*** | **翻财神替换差**：只验替身带来的吃碰杠差 | **`deferred`**；定义保留，不进执行序 |

推进硬序（全量）：**NJ → GJ → FJ**。
**当前执行序**：**NJ → GJ** 即止；FJ 须书面开放后才可开。

### 0.2 标准分类步骤（类登记单源）

**先判套，再判大类；有小类则再判小类。** `class_id` / `subclass_id` **只取** [`taxonomy.md`](./taxonomy.md) §operation；阶段清单与阶 ID 只在 [`ladder-list.md`](./ladder-list.md)。
操作侧大类按「本阶/本支一次主要验哪一维」切；**漏碰禁手**与**余牌/抢杠/流局**是 NJ 下**并列边界支**，不是主链升档。
`main-chain` 内按小类（draw/chi/peng/window/gang/ting）并列；**硬 `requires` 才串行**，教学升档只写建议依赖。
**禁止**在本文件维护「对应阶」总表（与 list 逐阶重复）。

| 套 | 大类（中文） | `class_id` | 识别钩子（本类只动这维） | 升档/并列 |
| --- | --- | --- | --- | --- |
| NJ | 通用主链 | `main-chain` | 正向能力：摸打、吃、碰、同窗、杠族、报听 | 小类并列；硬 `requires` 串行（如多数入口 ← DRAW；WINDOW ← CHI+PENG；杠族内可串） |
| NJ | 漏碰与吃禁手 | `boundary-lou-jin` | 相对已会吃/碰，只加漏碰拦截、吃次禁张 | 与主链/余牌支**并列** |
| NJ | 余牌/抢杠关/流局 | `boundary-yupai` | 相对已会直杠/补杠，只加末局杠补与抢杠开关 | 与漏碰支**并列**；不验胡 |
| NJ | 过胡锁 | `boundary-guo-hu` | 相对已会碰（过）、补杠，只加放过胡后的同巡胡窗锁与解锁 | 与漏碰/余牌支**并列**；只验胡窗有无，不验胡结算 |
| GJ | 飘限制 | `cai-piao` | 打出财神后拦吃碰直杠；解除；受限下仍可补杠 | PIAO 先过；PIAO-OFF‖PIAO-BU-GANG |
| FJ | 翻替身核心 | `replace-core` | 只改替换维：替身吃 / 翻出不可碰 / 不可直杠 | 组内线性；必做 |
| FJ | 翻替身差别 | `replace-delta` | 相对已过 GJ / 漏碰支的飘差、禁张替身差 | 有差别才开；无则 skip（须记录） |

**交点 / 禁抬级**

| 情况 | 正确归属 | 禁止 |
| --- | --- | --- |
| 单吃、单碰、直杠、报听… | `main-chain` | 把漏碰/流局塞进主链线性升档 |
| 漏碰 + 吃禁手 | `boundary-lou-jin` | 前置改成必须先过杠；测胡 |
| 余牌开杠 / 关抢杠 / 流局口径 | `boundary-yupai` | 验末张自摸/抢杠胡（胡在番型） |
| 过胡后同巡胡窗锁 / 解锁 | `boundary-guo-hu` | 验胡结算番值（番在番型）；把过胡塞进漏碰支 |
| 飘限制成立/解除/受限补杠 | `cai-piao` | 把财飘**番**倍数算进操作通过 |
| 替身吃 / 翻出不可碰杠 | `replace-core` | 重造整条 NJ 吃碰杠链当 FJ 通过 |
| FJ 下飘差、禁张差 | `replace-delta` | 未过 GJ / 漏碰支却开本支 |

#### 与人读主题的对应（方法）

人读树按动作主题展开；**阶梯大类/小类**按下表收敛（具体阶 ID → `ladder-list.md`；不另建顶层类）：

| 人读主题 | `class_id` / `subclass_id` |
| --- | --- |
| 基础回合·摸打过 | `main-chain` / `draw` |
| 吃 | `main-chain` / `chi` |
| 碰·单碰 | `main-chain` / `peng` |
| 多按钮窗口 | `main-chain` / `window` |
| 杠与补牌 | `main-chain` / `gang` |
| 报听 | `main-chain` / `ting` |
| 碰·漏碰限制；吃次数与禁手 | `boundary-lou-jin` |
| 余牌 / 抢杠开关 / 流局 | `boundary-yupai` |
| 过胡（放过胡后同巡不得同/低番再胡） | `boundary-guo-hu` |
| 飘财神 | `cai-piao` |
| 翻财神替换差 | `replace-core` / `replace-delta` |

### 0.3 套内分类细表

#### NJ · 通用

| 大类 | `class_id` | 类内有什么 | 归属要点 |
| --- | --- | --- | --- |
| A 通用主链 | `main-chain` | 小类 draw/chi/peng/window/gang/ting；阶见 ladder-list | 正向能力；小类可∥；硬 `requires` 串；不夹带禁手支/末局流局 |
| B 漏碰与吃禁手 | `boundary-lou-jin` | LOU-JIN | 须先会吃+碰；只动漏碰/吃次禁张 |
| C 余牌/抢杠关/流局 | `boundary-yupai` | YUPAI | 须先会直杠+补杠；不验末张胡 |
| D 过胡锁 | `boundary-guo-hu` | GUO-HU | 须先会碰+补杠（不依赖漏碰支）；只验胡窗锁/解锁；无过胡规则 → waived（no_guo_hu） |

**NJ 最小结案**：DRAW～YUPAI 本阶步骤全绿（无报听：TING waived 并改写下游依赖）。

#### GJ · 固定财神

| 大类 | `class_id` | 类内有什么 | 归属要点 |
| --- | --- | --- | --- |
| A 飘限制 | `cai-piao` | PIAO 限制成立 → PIAO-OFF 解除 ‖ PIAO-BU-GANG 受限仍可补杠 | 不测财飘番；PIAO-OFF 与 PIAO-BU-GANG 可并行 |

**GJ 最小结案**：有飘则 PIAO+PIAO-OFF+PIAO-BU-GANG；无财神/无飘整套 waived。

#### FJ · 翻财神 · deferred

> **`deferred`**：下表为日后开放用；**当前禁止**开阶/结案计入。

| 大类 | `class_id` | 类内有什么 | 归属要点 |
| --- | --- | --- | --- |
| A 翻替身核心 | `replace-core` | TISHEN-CHI → TISHEN-NO-PENG → TISHEN-NO-GANG | 只改替换维；对应 OP-NJ-CHI/PENG/MING-GANG 已过 |
| B 翻替身差别 | `replace-delta` | TISHEN-PIAO 飘差；TISHEN-JIN 禁张/替身差 | 无差别 → skip（记录）；有则依赖 GJ / OP-NJ-LOU-JIN |

**FJ 最小结案（开放后）**：有翻则 TISHEN-CHI～NO-GANG。**整套 `deferred`，不结案。**

---

## 3. 硬规则

1. **`ladder-list.md` 是唯一阶段清单**：实跑/看板/state 只认 `OP-NJ-*` / `OP-GJ-*` / `OP-FJ-*`。
2. **分类先于执行序**：每阶必须能映射到 taxonomy §operation 的 `class_id`（有小类则含 `subclass_id`）；禁止自造顶层大类/小类。
3. **硬 `requires` 未满足 → locked**；并列小类/边界支禁止用教学序互相当硬前置。
4. **同阶升档一次只改一列「只许改」。**
5. **操作不验胡**；胡在番型侧，且按组成+财神等限制识别。
6. 无财神 → 只跑 NJ；有飘 → 加 GJ；有翻 → 加 OP-FJ-TISHEN-CHI、OP-FJ-TISHEN-NO-PENG、OP-FJ-TISHEN-NO-GANG。
7. waived / skip 必须写明规格依据，禁止静默缺席。
8. 具体用例只查案例清单 / 映射表，不写回本文件。

## 4. 回归

- 进入新阶：从前置依赖已通过集合抽检。
- 抽哪几张：优先依赖闭包内基准例或同名同功能 `data/` 卡；无可用卡时按 [`req-coverage.md`](./req-coverage.md) 用已通过派生锚点，禁止因缺 ladder 基准例停阶。
- 前置回归失败 → 本阶停。


## 5. 本游无能力时

| 情况 | 规则 |
| --- | --- |
| 无报听 / 无杠 / 无飘等 | 对应 OP 阶 `waive_when` → `sync-waive`；计入操作 `closure_stages` 闭合 |
| 歧义 | Agent 按来源裁决并写依据；查不到 → `waived` 写缺口，禁止口头跳过 |
| 未登记 `class_id` | 禁止开阶；先扩 taxonomy |
