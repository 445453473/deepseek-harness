# 验证面规则（本 skill 包自含；不读外部方案/契约文档）

Agent 只读本文件与各步 `SKILL.md`；机械校验以 `cli.py` 为准。交付运行时不依赖外挂 skill。

## 双模式入口（L0）

两套验证入口共用同一调度与 fixcode 外环；产物必须隔离（独立 run 轮次或先归档，禁止混跑）。

| 模式 | 入口 | 设计面 |
| --- | --- | --- |
| **1 — KB 完整** | 42355（或目标游）番卡齐全 | 全量 `blueprint` + `replay-table` |
| **2 — 删卡重验** | 在完整库上定点删 2–3 张本游 `fan/data`（及 settlement/index/composition/families 同步） | **不得**沿用模式1 的 blueprint/replay-table 脏树；自 `sources` 起整链重建 |

**删卡后设计清单（机械）**

1. `kb --check` 无悬挂引用 / 非白名单文件。
2. `sources` → `fan-match --apply` → `req_ready`（覆盖随 exact|new 改写；只认 exact|new）。
3. `cases scaffold` → `case_ready`（有卡不得残留强制 new；无卡才 derived+new）。
4. plan/stage → 验证面；**A** 进 KB 批，**B** 进 lanes。
5. 记录本轮：删除卡 ID、匹配差分表、census。

**删卡选样**：优先删「仅本游有、父库仍有同名功能」→ 仍落 A（改挂父库）；另可加 1 张链上无替代卡 → 逼出 B。避免只删卡不更新 composition。

**双模式验收**：A 类 `not_run=0`；A 内无父→子 run 门闩；部分 A failed 不冻其余 A；B 出现时走 lanes/requires；`kb --check` 绿；两模式 state/fixtures 不串味。

## 集合划分与 A⊥B

| 集合 | 条件 | 调度 |
| --- | --- | --- |
| **A** | `source∈{base,reuse}` + `kb_match=exact`（仅 exact 有 `kb_ref` 进 A） | 入 `KB-*`；用例间无先后；`KB-OP`∥`KB-FAN` |
| **B** | `derived` 或 `new`（无卡 / 功能不同） | **仅** `lanes` + 硬 `requires`（只链 B 内阶） |

**硬约束（A⊥B）**：A 批 failed/handoff/部分 not_run **不得**让 B 线头从 `wave_pool` 消失；B 的 requires 未过/failed **不得**推迟或取消 `KB-*`。`KB-*` 的 `requires` 恒为 `[]`。based_on **不设 draft/run 锁**（只读引用即可；靠 harness 跑出问题再修）。`max_pool` 截断时 A/B **分席**，两侧各至少可进池。一侧 handoff **不**停整模块。`confirm_block` / order 位次 **仅**约束 promote 写回，不是 run 门闩。禁止用额外门禁把自跑卡死。

## 调度（主 Agent 只调度 · 子 Agent 执行 · 线头波次）

### 自循环主轴（整轮唯一目标）

**目标**：反复「跑验证 → 确认问题 → 修复 → 再跑」，直到全绿（或显式不可修残留收口且禁止 promote）。中途「已分类 / 已移交 / 内环已停」都不算完成。

1. **有问题必修。** 分类只分流，不豁免。`case_defect` / `inherit_conflict` / `implementation_defect` / `server_defect` 都必须修进下一轮验证；禁止因程序类名停修或假收工。
2. **内环分类优先序（硬）**：日志 + replay → 先判是否 scenario/回放本身问题 → `case_defect`/`inherit_conflict` 自修再 `--rerun`；非本身问题且证据指向实现 → `implementation_defect`/`server_defect` → 写 `program-defects` + `handed_off`（**本环不改 SO**）→ **同轮进外环必修**。
3. **座位**：场景/回放 → 内环改 scenario；程序/服务 → 外环 `fixcode` → `env` → `so-prep --rebuild` → **复用 fixtures** `run --rerun` → 再 `6-fixed`。禁止默认重造 fixtures；禁止默认 so-prep 只拷旧 SO。
4. **不停条件**：`program-defects*` 非空或未复验 `handed_off` 失败 → 继续环，不等用户再说「继续」。**内环停 ≠ 整轮收工**；`handed_off` 只表示内环不再改 scenario。外环后：仍程序红 → 外环再一轮；变 case 红 → 回内环 repair；全绿 → promote。

整轮完成判据（同时满足才可 promote / 宣称完成）：census 目标案全绿（或显式 blocked+残留清单）；`program-defects.json` items 空；无「仅 handed_off 仍 failed」残留。

**一波**：`check` → 读 `schedule.wave_pool`。**A** 整批并行（用例级：failed 仍有 `not_run` 时继续派 execute）。**B** 每条并行线取线头；硬 `requires` 两阶段：上游未终态硬挡；上游已终态（passed / exhausted / handed_off / 卡死）门控放开。线头拆 kind：

| kind | 条件 | 动作 |
| --- | --- | --- |
| **repair** | 线头 `exec=failed`，未卡死 | 分类 → 自修/移交 → `run --rerun`。**禁止**当新开工重造整阶 |
| **execute** | 线头 `exec=not_run`；或 KB 批 failed 仍有 case `not_run` | 按闸：`data` / `fixtures` / `run` |

repair 与 execute **跨线（及 A∥B）可同一波并行**。写回 `state` 后再 `check`。

**B 线头卡死 → 放行后续**：卡死 = `failed_exhausted`/`pending_human`（达 `FIX_LIMIT`）/ 程序 `handed_off` / 同一失败集连续 ≥3 波无推进。卡死阶不再独占线头；同线下一未终态阶若 requires 仅依赖已终态上游 → 派 execute（失败摘要注明「上游已卡死」）。未卡死的 failed 仍只走 repair。

**停（内环）**：全案有明确结局（pass/fail/blocked+原因 / 程序类已 `handed_off`），无「因卡死/分段导致的 not_run」；或 `wave_pool` 空且无尚可修 **case**。禁止因一侧 handoff / 一线头卡死冻整线尾部 `not_run`。
**硬卡**：内环停 ≠ 整轮收工。`program-defects.json` 非空或存在未复验 `defect_id` 时，主 Agent **必须立刻进入外环**，禁止停在「已移交」汇报。

**外环多轮 fixcode（L2 · 自循环硬接）**：

```text
内环写出 program-defects / handed_off（或内环已停且报告非空）
  → 主 Agent 同轮派 fixcode（改 Logic；本内环节点仍不改 SO）
  → env → so-prep --rebuild（覆盖 2-so/，禁止默认只拷旧 SO）
  → 复用 fixtures：按缺陷相关 case run --rerun（或整阶）
  → 6-fixed 再分析：仍程序红 → 外环再一轮；变 case 红 → 回内环 repair
  → 全绿 → 一次 promote；或残留不可修清单收口（禁止 promote）
```

外环触发清单（命中即派，不等新指令）：`runtime/harness/program-defects.json` items>0；`program-defects-report.md` 有未勾复验号；阶 `handed_off=true` 且对应 case 仍 `exec=failed`。
**结算 skip（C7，本阶段）**：仅当引擎已有胡/已出 settlement，且差异只在 `fan_ids`/`fan_points`/`point`/`score` 表字段对拍 → skip。`no settlement` / 流程未完成 / 断言窗错误 → **不** skip。

开轮前：`1-env` `replay_ready` 失败 → 读 `replay-defects.json`（L0–L9 硬缺项）→ **`fixcode`**（carve-out）→ `env` → `so-prep`。`soft` 项不挡 `replay_ready=pass`。细则见 `1-test-env-skill`。

**分流**：

| 失败类 | 本循环 | 之后 |
| --- | --- | --- |
| `case_defect` / `inherit_conflict` | **repair 自修**后 `--rerun` | — |
| `implementation_defect` / `server_defect` | **本循环不改源**（≠不修）；记缺陷；旁路线可继续 execute | **同轮外环必修**：报告 → **`fixcode`** → **`env`** → **`so-prep --rebuild`** → 复用 fixtures 复验 |
| `unsupported` | blocked / 队列 | 设计裁切另议 |

入口：`test-rule-skill`，由当前会话按波次派叶子。禁止启动 `run_test_rule.py`。主 Agent 只按 `wave_pool` 派工。`fixtures` 遇 stale `data_ready` 就地 `refresh_stage`。方法序：`experience-playbook.md`。

| 策略 | 行为 |
| --- | --- |
| 驱动方 | 主 Agent 只调度。子 Agent 执行/分析/修复。1–2（env→so）各一次；3–6 按波次 `wave_pool`；7 全过后一次 |
| 用例自修上限 | `FIX_LIMIT=10` → `failed_exhausted` / `case_fix_cap`，**不挡**其它线；卡死后放行同线后续 |
| 程序移交 | `program-defects.json` + **`program-defects-report.md`** → **同轮强制 `fixcode` 外环**；`handed_off` 只放行内环旁路；完成后 `env` → `so-prep --rebuild` → 复验回分析 |
| promote | **仅全绿**后定种一次，`kind_by=agent`；≤ `PROMOTE_CAP`；`confirm_block` 只约束写回 |
| 停循环 | **整轮**：全绿或显式残留收口。内环可先停，但报告非空时不得整轮停。失败集连续 3 波不变且外环也无推进 → 停并列残留。禁止因一线/一侧耗尽停整轮 |
| 设计面阻断 | 要修 3-req/4-case/plan 或迁验证面 → 直接停 |
| 后置（L3） | contract/编译指纹可后置；C7 结算表对拍本阶段跳过不挡闭环 |
| 经验 | `harness/experience.md`；方法序 `experience-playbook.md` |

## Agent 速查

| 题 | 答 |
| --- | --- |
| 跟哪条编排？ | 跟 `check`→`schedule.wave_pool`（`[repair]`/`[execute]`） |
| draft / fixtures 要 env 吗？ | **不要**；**run** 才要 env+so-prep |
| 有 kb_ref 还等 based_on run？ | **不等**；立即 draft |
| new？ | 无卡 → run 自写 → **全绿后** promote add；禁止指定前先落未验证卡（`new_requires_kb` 默认 false） |
| promote `index_row`？ | 仅 6 登记列；验什么/限制在 **data Index段** |
| 三套 ID？ | 阶 `FAN-suite-common-DADUI` ≠ 卡 `suite-common-FAN-DUIDUI` ≠ 键 `duidui` → `ladder/README.md` |
| waived vs blocked？ | waived=设计裁切；blocked=验证 exec |

## 编排

入口是 `cli.py check` → `schedule.wave_pool` / 带 `[repair]`·`[execute]` 的 `next_steps`。

| 字段 | 用途 |
| --- | --- |
| `wave_pool` | 本波并行派发：`{stage_id, kind, action, lane_id}` |
| `ready_repair` / `ready_execute` | 两类线头列表 |
| `failed_exhausted` | 自修耗尽、本波不派 |
| `blocked` | requires 未满足（说明用，不挡旁路线） |

- `data --draft` / `fixtures`：**不**要求 env/SO 已过。
- `run` / repair 复跑：**必须** env + so-prep 已过。
- 别名：设计表「知识库引用」= 机读 `kb_ref`。

## 造数序（硬）

1. **KB-\*** 与主链 **exact（有 kb_ref；）**：先按名和功能项选卡（本游戏库已有 `原名：功能项` 就引用那张），再立即 `data --draft`（从 KB；**不锁** based_on run passed）。
2. limits（FAN 验什么/限制可读 KB data **Index段**，不要求用例 index 再写一遍）。
3. `fixtures`（可无 SO）。
4. env / so-prep → run。
5. **仅**无 kb_ref 的 `new`/跨阶链：草稿可只读引用任意上游；**based_on 不设锁**，由 harness 出稿→跑→发现差分再修。
6. **判定**：不区分正负向、不另开 NEG。正常流程跑完后，以 `settlement.json` 的 `traceRounds` 为准，每步状态与期望一致即通过。特殊操作未出现就是该步的正确状态：写真实权限与空候选后退出（`no_window`）。不写 `result=fail`，不另造失败场景。声明次数上限：造到上限后的那一次再退出；正确操作是该步没有声明。`traceRounds` 该次也没有声明即通过。
7. **FAN 结算**：有胡即过；`fan_ids`/`point`/`score` 表字段对拍本阶段 skip（无 settlement / 流程未完成不 skip）。
8. **promote 写回**：`confirm_block` 仅在全绿 promote 时约束前序确认；**不是** run 分段门闩。禁止本游 `add` 与基座同名同功能镜像卡。

禁止用「先 exact 冒烟再另开差分卡」挡有 kb_ref 的 A 批；禁止父库→本游挡 A 的 run；禁止 A 内一案 failed 冻同批其余 `not_run`；只认 exact|new。

## 目录

```text
replay-table/
  PLAN.md  progress  bind  generation  regression
  1-env/  2-so/<lib…-debug-Logic…>.so
  3-data/{stage}/{case}/scenario.md  [settlement.md]
  4-fixtures/  5-run/  6-fixed/  7-kb-evolve/
replay-table/runtime/
  state  1-env/  3-data/…  4-fixtures/  5-run/  6-fixed/  7-kb-evolve/  stages/
```

## 场景 / 结算

| 文件 | 内容 | promote |
| --- | --- | --- |
| `scenario.md` | 语义键、**验什么/限制**（Index段，可缺存量）、牌面、步骤、断言档；可选 `改什么（相对基于阶）`；**禁止**机读类型插件ID、`期望结算` | 可回写 KB `*/data`；`fix`/`add` 从 **scenario/KB data Index段** 合并验什么/限制（**不是** FAN 用例 index 六列表） |
| `settlement.md` | 本游类型插件ID + 期望结算表 | **禁止**回写 KB |

### 出稿分流

**匹配分流真源（设计面）**：`blueprint/test/test-design-skill/references/rules.md`「匹配分流」。
**本面执行序**：上文「造数序」（有 kb_ref → 立即 draft；无 kb_ref 遗留链才锁 based_on run）。
编码：`merge` 后 codec。FAN 清库 → `fan-regen-skill`；写卡 → `_common/fan/rules/case-authoring.md`。

### waived vs blocked

| 词 | 层 | 含义 |
| --- | --- | --- |
| **waived** | 设计 | 需求/阶裁切（如 `no_fan_in_stage`）；**不**造数、不进 derived |
| **blocked** | 验证执行 | 用例 exec 结局（含 `unsupported`→blocked）；带 reason；**不是**设计 waived |

## 脚本边界（Agent 推进，脚本不代决）

- **exact 复制是脚本职责**；不得改要求 Agent 重写 exact 场景。
- `check` 的 `next`：命令一行，说明一行。说明行不要含 `--stage`。`--stage` 后面只跟阶段 id。
- draft 只 tip，不改正文；编码默认不自动补轮（`auto_pad=False`）。
- promote 无 `--kind` → 直接退出，不写计划。先逐条定种，再 `--kind CASE=confirm|fix|add`。`--apply` 只处理已定种且 `kind_by=agent` 的条目；`pending` 不进本次回写，也不算失败。
- `runnable` 只读提示；开跑认 Agent 指定阶/用例 + `fixture_ready`。
- 失败分类须有 `diagnosis.json`。不从 log 自动定类。
- SO 只认 `2-so/` 下 debug Logic `.so`（或 `--so` 文件；缺省时也可认 `1-so/`）。

## 验证闸

| 闸 | 条件 | 失败则禁止 |
| --- | --- | --- |
| `data_ready` | scenario 结构过 +（启用结算时）settlement 绑定与期望表非空 + limits | fixtures |
| `fixture_ready` | 用例×人数 fixture + 质量过 | run |

## 执行态与 fix_attempt

- `passed` = 正式 SO（debug 计 formal）+ `live_run=true` + 本阶 ready 用例全过；temp / `live_run=false` 不计。
- 计 `fix_attempt`（用例自修）：仅 `case_defect`。首次失败记 0；复跑仍失败且含计次分类则 +1；同阶仍 failed 且 ≥`FIX_LIMIT`（**10**）→ `case_fix_cap` 入报告队列（**不挡**下游）。
- 不计次：`implementation_defect` / `inherit_conflict` / `server_defect` / `unsupported`（程序类移交，不烧用例上限）。
- 用例类按 playbook 自修；程序类写入 `program-defects.json` 后继续跑完。

## 失败分类（五选一）

**真源**：`../../6-test-fixed-skill/references/policies/failure-classification.md`。
摘要：用例类自修（`case_defect` 计次）；程序类 **本环不改 SO** → `program-defects` 移交外环 `fixcode`（**必修至复验绿**）；`unsupported` → blocked。

## promote

**回写标准真源**：`../../7-test-kb-evolve-skill/references/policies/promote-writeback.md`（一事一地、防写乱/写错/写冗、apply 前后清单）。

| 种类 | 条件 | 动作 |
| --- | --- | --- |
| `confirm` | 同名同功能，正文与卡一致 | **不改卡** |
| `fix` | 本模块基座卡应统一口径（少用） | 备份后覆盖 `*/data`；Index段从 scenario 合并 |
| `add` | 同名、功能项不同，本游戏库还没有这句；**禁止**基础番同名同功能镜像 | 新 data + index **仅 6 列登记行**；用例维度 `原名：功能项` |
| `pending` | 同名同功能已在库但正文对不上，或说不清功能项 | **不写盘** |

共同前置：`passed` + 实跑全 pass + 正式 SO + `live_run` + scenario 未变。
**默认不写**：settlement、knowledge、composition、CONSUME、families、实跑证据、管线备注。
`index_row` = 登记 6 列（`_common/fan/rules/schema.md`）；验什么/限制只在 **data Index段**。

`--apply` 后：重锁 `1-sources` + `kb --check`；清单见 promote-writeback「Agent 回写清单」。有 `coverage_tips` 则改 3-req 覆盖并迁 base-cases。`kb_id` / Index段须合 data-schema（见 promote-writeback「卡格式标准」）。
