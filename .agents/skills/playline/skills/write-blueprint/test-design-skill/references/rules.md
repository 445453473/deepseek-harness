# 设计面规则（本 skill 包自含；不读外部方案/契约文档）

Agent 只读本文件与各步 `SKILL.md`；执行以 `cli.py check` / 机读闸为准。交付运行时不依赖外挂 skill。
**类型业务口径（FAN/OP 数量、无可用卡、waived、一次导出字段、抽取单填法、分类挂阶、KB 优先覆盖）不在本文件**，只经 `cli.py features --doc <type>` 与 KB `_common/ladder/req-coverage.md` / `new-game-onboarding.md` 读取。Skill 只定步序。

## 调度（主 Agent 只调度 · 叶子有角色卡）

**runner 真源**：编排卡 `test-design-skill/SKILL.md` 步骤表。

| 步 | runner | 谁跑 | 角色卡 |
| --- | --- | --- | --- |
| 编排 | main | 主 Agent | — |
| 1-source | agent | 子 Agent | `1-test-source-skill/agents/source-locker.md` |
| 2-common | agent | 子 Agent | `2-test-common-skill/agents/common-builder.md` |
| 3-base | agent | 子 Agent | `3-test-base-skill/agents/req-classifier.md` |
| 4-case | agent | 子 Agent | `4-test-case-skill/agents/case-matcher.md` |
| 5-plan | main | 主 Agent 直接跑 CLI | — |
| 6-stage | agent | 子 Agent | `6-test-stage-skill/agents/stage-specifier.md` |
| 7-check | main | 主 Agent 直接跑 CLI（读 `next`/`schedule`） | — |

一轮只推进一步。派发：主填角色卡路径占位 → Task；失败同角色重派 1 次；仍不齐则停；未失败禁止主 Agent 代写。禁止写死运行时 `subagent_type`。

验证面调度见 `replay-table/gamelogic/test-gamelogic-rule-skill/references/rules.md`「调度」；设计面 `specified` 后由验证面主 Agent 按 `check` 的 `next` 派验证叶子。

## Agent ↔ 脚本分工（硬）

总原则：**脚本只做可从 sources / 阶梯 / KB / assets 机械推出的东西；Agent 只做要判断语义、本游差分、造数意图的东西。** 脚本不得用套话假装 Agent 已做完。

**所有权（硬）**：**业务知识在 KB**（`fan/data` 的 **Index段**：语义定义 / 验什么 / 限制 / 改什么相对基于阶）；**管线只管流程**（匹配分流、阶推进、相对 kb_ref/based_on 的差分、limits）。Index段字段真源：`_common/fan/rules/data-schema.md`。禁止在用例 index 再抄一套牌面/组成/必须禁止全文。

| 角色 | 负责 |
| --- | --- |
| **脚本 / 规范** | 导出、表结构、ID/覆盖闸、脚手架行、抄阶梯/assets、**exact 复制 KB**、比对、渲染、编码 |
| **Agent** | 业务归类、excluded/冲突、**new 自写规格**（可 based_on）、limits 核对、settlement 本游绑定 |

### 匹配分流（硬·exact vs new）

真源：KB `ladder/new-game-onboarding.md`（身份=`名：功能项`；**功能不同=不一样**）。
按「知识库匹配」走样例牌路径；**全类型 KB 优先**；exact 免定义、程序复制；有 `kb_ref` 且 `inherits_kb_index` 时业务正文以 KB Index段为准。

| 匹配 | 定义/规格 | 出稿 | 谁主导 |
| --- | --- | --- | --- |
| **exact** | **同名同功能**；免定义；「改什么」=`—` | `data --draft` **程序复制** KB `*/data` → scenario | **脚本**；Agent 入表裁定 + limits |
| **new** | **无同名同功能**（含同名不同功能、异名近邻）；可 `based_on` 种子 | run 自写 → 验证 → promote `add` | Agent；禁止未绿先落 KB；禁止派生表挂 exact |

只认上表两值。表上若写 `adapt` / `-Mnn` / `按本游戏改写` → 闸门硬红，迁 exact 或 new。

分类硬边界：

先认名和功能项，再定匹配。名 = 维度冒号前（无则番名/动作），功能项 = 冒号后。细则：`promote-writeback.md`「名和功能」。

- 名和功能项都相同 → `exact`，`kb_ref` 指该卡（本游有则指本游）。
- 功能项不同（即便同名）→ `new`，覆盖=派生；可 `based_on` 同名旧卡或近邻。
- 异名近邻 / 同家族组合近 → `new`，不是改写邻卡。
- 来源措辞、手牌张序、验什么没变的牌面重排、`2-common` 测试取值 alone → 仍 `exact`。
- `assets` 迫使功能项变化 → 本游这句按 `new`（有同名同功能本游卡则 exact 那张）。
- 他游 settlement 默认不盲 copy；exact 只保证 scenario 程序复制。
- 遗留 `new_requires_kb=true` 类型标 `new` 却无 `kb_ref` → `spec_ready` 红。

### 按阶段

| 阶段 | 脚本（`cli.py` / 闸） | Agent |
| --- | --- | --- |
| 1-sources / `2-common` | `sources` 锁 ladder/catalog/assets；从表头与 arch 抽配置行 | `test-config` 模式收窄须人确认说明；测试取值是否对本游有意义 |
| 3-req | 一次导出字段（KB §5）；`fan-match` / `--apply` 写「组合匹配」；`check`/`--apply` 规范化人读中文+`# 需求（N）`；`req_ready` 机械闸 | 抽取单与纳入/不做/待挂阶 **判定+依据**；表用人读中文；不采纳 fan-match 时在「来源」写理由 |
| 4-case | `cases scaffold`：基座全覆盖、派生维表；exact 进 base、new 进 derived；`case_ready` | `excluded`/冲突；裁定 exact\|new；只认 exact|new |
| 5-plan | `order.md`（可执行阶+计数，只读）/`order.yaml`（全量机读） | 不改顺序；要改只改需求/用例/阶梯；调度不认 order 序号 |
| 6-stages | `draft`：阶目录；exact 不写用例业务节；new 自写规格；`spec_ready` | new 写必须看见/改什么；exact **禁止**手写规格凑绿 |
| 验证面 | **exact：程序复制 KB**；**new：自写**后 fixtures/run | exact：limits；new：对照规格；settlement 本游绑定 |

### 硬边界

| 脚本禁止 | Agent 禁止 |
| --- | --- |
| 发明维度套话当「必须」 | 手抄「组合匹配」代替 `fan-match --apply` |
| 把派生 `new` 填成假完工 | 无依据 `excluded` |
| 手改 `order.md` | 「改什么」空壳/套话过闸 |
| 在设计面写 scenario / fixture | 跳过 `spec_ready` 直接造数 |
| 对 exact 要求 Agent 重写规格 | 对 exact 手写「改什么」或阻止程序 copy |
| 功能项不同仍 exact 盲 copy | 同名不同功能或异名近邻仍写 exact |

### 推荐指挥链

```text
sources →（Agent 填 3-req）→ fan-match --apply → check
       → cases scaffold →（Agent 裁定 excluded / exact|new）→ check
       → exact：跳过用例规格 → 验证面程序 copy + limits
       → new：draft →（Agent 写规格；可 based_on；主链优先）→ check
       →（验证面）主链按匹配分流造数 → 再扩支链
```

## 质量推进方法（硬·防造数变差）

闸绿 ≠ 可造数。**只约束 `new`；`exact` 走程序复制快路径。**
`new` 语义质量不够时禁止对其 `data --draft` 充量。只认 `exact`|`new`。

### 1. 每 Skill 一步一审

| 步 | 做完即审 | 过关标准（除机读闸外） |
| --- | --- | --- |
| 3-base | `req_ready` | 枚举/能力有依据；组合匹配经 `--apply`；同名同功能才 exact |
| 4-case | `case_ready` | 基座全覆盖；exact\|new 正确；只认 exact|new；`new` 依据可「待 Agent」 |
| 5-plan | `plan_ready` | 只读序；不手改 |
| 6-stage | **仅 new** 要规格合格；exact 无用例 index | 主链 new 先深挖；模板「改什么」→ `changes_quality` 红 |
| 7-check | 设计终态 | 主链：exact 可 copy；new 已 specified |
| 验证 data | 按匹配分流 | exact=copy+limits；new=自写对得上规格 |

### 2. 主链深挖（仅 new）

- **exact**：不写用例业务规格；验证面程序复制 KB 后 limits。
- **new**：run 自写规格/scenario；可 `based_on` 近邻；全绿后 promote add。

```text
OP-suite-common-DRAW → CHI → PENG → WINDOW → 明kong/补kong/暗kong → 连kong → 余牌/HOLD/过win
→ FAN-suite-common-PINGHU（或本游等价样例类型名入口）
```

new 的「改什么」须可观察（可相对 based_on 种子）：

| 合格 | 不合格（闸应红） |
| --- | --- |
| 座位/按钮/补牌方向/本游结算绑定/组合键 | 模板套话；场景体泄漏 `take=`/`play=` |
| 相对 based_on 的短说明 | 未绿先落 KB 充 exact |

脚本：exact 不经过用例规格步。支链等主链 limits 稳定后再补。

### 3. 规格 → 造数衔接

| 允许 | 禁止 |
| --- | --- |
| exact：入表后直接 `data` 复制 + limits | 要求 exact 先写用例规格 |
| 主链 `new` specified 后 draft | new 仍是模板改什么就造数 |
| 一案一 limits | 跳过 new 的 `spec_ready` |
| 主链跑通再扩支链 | 有差却 exact 盲 copy |

### 4. 与机读闸对齐

- `limits_quality` / `changes_quality` / `quality_change` / `placeholder` → **fail**（挡 `new` 的 `specified`）。
- `quality_exact_conflict`（assets 迫使功能变但仍 exact）→ **fail**（须改 new）。
- 进入验证门闩 = 主链 exact 已登记 + 主链 `new` 各阶 `design=specified`。

## 功能变更检查单（exact→new）

1. 功能项已变 → `kb_match=new`，覆盖=派生，进 `derived-cases`；可 `based_on` 旧卡
2. 只认 exact|new；禁止 `adapt` / `{kb}-M01`
3. 删除误用的 exact 出稿目录（禁止挪目录改标题）
4. `data --draft` 自写 → `--render`
5. `check`：无 `data_schema` 红再写 limits

## 验证衔接（指针）

造数/出稿执行序由后续验证阶段自持，设计面不读取下游 skill。
匹配类型裁定仍以本文「匹配分流」为真源。设计面不重复维护第二套造数指挥链。

## 分层

| 锁什么 | 谁写 | 含义 |
| --- | --- | --- |
| `1-sources/ladder.yaml` | 1-source | 公共脚手架冻结；不是本游裁剪结果 |
| `3-req/*` | 3-base | 本游对启用阶的去向 |
| `4-case/*` | 4-case | 用例落地 |

必读：`cli.py features --doc operation|fan`；KB `_common/ladder/req-coverage.md`。

## 目录边界

| 面 | 路径 | 放什么 |
| --- | --- | --- |
| 人读规格 | `blueprint/test/` | `test-config.yaml`、`2-common`、`3-req`、`4-case/`、`5-plan`、`6-stages/**/index.md`、`7-check/PLAN.md` |
| 机读 | `blueprint/runtime/test/` | `1-sources`、各层镜像、`7-check/status.json`、`7-check/coverage.json` |
| 禁止 | 设计人读面 | `data.md`、任何 fixtures 树、出稿、执行结果 |

`4-case/` 人读表（禁止再写单文件 `cases.md`）：

| 文件 | 来源列 | 说明 |
| --- | --- | --- |
| `base-cases.md` | `基座` / `复用` | 进 `KB-*` 批；含 `excluded`；仅 exact（只认 exact|new） |
| `derived-cases.md` | `派生` | 挂 ladder 阶、锚点、`基于用例` |

机读 `runtime/test/4-case/{index.yaml,relations.yaml,check.json}` 为两表**合并视图**；闸门与下游只认合并结果。新旧布局不得并存。

出稿在验证面 `replay-table/3-data/.../scenario.md`[+`settlement.md`]；fixtures 在 `replay-table/4-fixtures`。

## 枚举

| 字段 | 取值 |
| --- | --- |
| 维度 | 机读 `POS` `BND` `MULTI` `WIN` `FLOW`；KB/挂阶表中文 `正向`/`边界`/`多候选`（或 `多个`）↔ 同上（`NEG` 只解析存量 CASE_ID；新阶/新用例禁用；无窗用 `POS`/`BND` + `no_window`；人读「负向」读回 `POS`） |
| 用例来源 | `基座` / `复用` / `派生`（机读 `base` / `reuse` / `derived`） |
| 用例状态 | `in`、`excluded`（仅基座卡，须依据） |
| 需求覆盖 | `基座` / `复用` / `派生`；`waived` 写 `—` |
| 需求状态 | `in`、`waived`、`unstaged`（待挂阶，不进 4-case） |
| 知识库/组合匹配 | `exact` / `new`（只认 exact|new） |
| 断言档 | `window` `no_window` `reject` `settlement_full` `settlement_reach` |
| 模式轴 | `none` `fixed` `flip` |

## `test-config` wildcard神模式轴

路径：`blueprint/test/test-config.yaml`。字段名取共用插件 `mode_axis`（现行 `cai_shen_modes`）。

| 规则 | 要求 |
| --- | --- |
| 默认全集 | `game_def.capabilities.能力 wildcard 配置能力.modes` 推出的列表（与 `sources --init` / `_game_def_modes` 一致）；`能力 wildcard 类型能力=none` 才默认只有 `none` |
| 对照 | 声明集合不可超出 game_def 建议（多报如擅自加 `flip` → 红） |
| 收窄 | 声明 ⊂ 建议时必须非空 `cai_shen_modes_note`（人确认理由）；禁止静默只留 `none` |
| 时机 | 改 config 后先 `sources` 过校验，再写 `2-common` / `3-req` / `4-case` |

## ID

| 对象 | 格式 |
| --- | --- |
| 公共项 | `CFG-*` / `SET-*` / `HUP-*` |
| 游戏级差异 | `BD-{nn}` |
| 阶段 | `{类型}-{套}-{功能}`（例 `FAN-suite-common-PINGHU`）；**≠** KB case_id |
| 批次 | `KB-OP` / `KB-FAN` |
| 需求阶形 | `REQ-{主阶段ID}-{nn}` |
| 需求键形 | `REQ-{类型}-{键}-{nn}`（键首段 ≥3 字符） |
| **FAN 知识库卡** | `{MODE}-FAN-{语义键大写}`（例 `suite-common-FAN-PINGHU`）；可选 `-SELF\|DISCARD\|ROB` / `-nn`；真源 `_common/fan/rules/config.yaml` + `schema.md` |
| **OP 知识库卡** | `{MODE}-{OP}-{nnn}`（例 `样例卡号`）；真源 `_common/operation/rules/config.yaml` |
| 派生用例 | `{阶段ID}-{维度}-{nn}` |
| 语义键 | 小写（`duidui`、`xinglan5`）；匹配/composition 真源；**≠** 阶 slug（`DADUI`/`MIANZI`） |

别名：表列「知识库引用」= 机读 `kb_ref`。
三套身份：`阶ID`（挂阶）↔ `语义键`（认类型/匹配）↔ `KB case_id`（卡文件）；对照见 `_common/ladder/` 身份表。

禁止：数字叶阶段、中文 ID、目录名≠ID、人数进 ID。OP 序号只追加不复用；FAN 不以三位序号作主键。

### waived vs blocked

| 词 | 层 | 含义 |
| --- | --- | --- |
| **waived** | 设计 | 需求/阶裁切；不进 derived、不造数 |
| **blocked** | 验证 | 用例 exec 结局（含 unsupported）；带 reason |

## `2-common` 列

| 文件 | 列 |
| --- | --- |
| `config.md` | ID、key、含义、取值、默认、测试取值、影响类型、来源 |
| `settlement.md` | ID、公式、变量、加倍项、适用类型、来源、状态 |
| `hu-prereq.md` | ID、门槛、说明、适用范围、来源、状态 |

- 全局门槛只写 `hu-prereq.md`；需求引用 `HUP-*`。
- `测试取值`：`—` = 默认；键须在模块规则内；不构成卡数据差异。
- `scenario.rule` 叠加：模块规则 ← 测试取值 ← `case_config` ← 卡「配置变更」。
- 行状态 `in` / `waived`；查不到 → `waived` + 来源写缺口。

## `1-sources` 主要文件

`inputs.lock.json`、`module.yaml`、`spec.yaml`、`arch.yaml`、`kb.yaml`、`assets.yaml`、`format*`、`kb-catalog.json`、`ladder.yaml`、`taxonomy.yaml`、`feature-rules/<type>`。

`ladder.yaml`：阶 ID、类型、大类/小类、依赖、维度、必须看见、不要夹带、改什么、套属性等（以 CLI 写出为准）。

## `## 元信息` 键（多余键 → `spec_ready` 红）

| 文件 | 键 |
| --- | --- |
| 派生阶 `index.md` | 阶段ID、类型、大类、用例、锚点用例 |
| 派生用例 `index.md` | 用例ID、需求ID、阶段ID、锚点、维度、基于用例、知识库引用、断言档位、配置引用 |
| 派生用例 `index.md` | 用例ID、来源、知识库引用、配置引用 |

## 设计闸（终态 specified）

| 闸 | 失败则禁止 |
| --- | --- |
| `req_ready` | 4-case |
| `case_ready` | 本批次/阶及下游 |
| `plan_ready` | 6-stages 规格定稿 |
| `spec_ready` | 验证出稿 |

同次 `check` 另写验证闸 `data_ready` / `fixture_ready`（`verify_gates`），**不计入**设计终态。设计面 `data.md` 或 fixtures 树 → layout → `spec_ready` 红。
