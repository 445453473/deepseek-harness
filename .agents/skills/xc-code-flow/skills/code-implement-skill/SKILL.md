---
name: code-implement
description: >
  Generate and validate lane-scoped code from task_<lane>.md into that lane's
  code_root. Gates, weak-model rewrite via domain_cards. Orchestration
  (Steps/tools) accepts --lane server|client|both like skills/task-skill/SKILL.md; today only
  server lane has real content (gates/domain_pack/implementer) — client lane
  blocks at Step 2/3 because bundle.client.yaml + agents/client/ are still
  placeholders. Use for 6-code-implement, 逻辑写码, 重生成, rewrite, or Task Card.
---

> DSH：本文件是编排正文，不是独立 skill。禁止再 `skill` 加载 OpenCode 旧名。由对应 `commands/*.md` 确认参数后 `read` 本文件。脚本 cwd = 本技能 `resourceBase.path`。派发用 DSH `subagent` / `subagent_fork`。

# Code Implement Skill

## Overview

按 **lane 任务清单**（`task_<lane>.md`，或兼容旧单体 `task.md`）在 bundle
`lanes.<lane>.code_root` 落地或重写，并跑校验门禁。

编排壳（Steps + 调用的 tools：export / prepare_regen / plan_parallel_waves /
check_gates / mark_phase）本身对 lane 通用，均已支持 `--lane server|client|both`
（同 `skills/task-skill/SKILL.md`）。**但目前只有 server lane 落了真内容**：
`bundle.server.yaml`（domain_pack / gates_entry / checkers_dir）+
`agents/server/implementer-server.md`（写码子 Agent 唯一正文）+
`scripts/server/`。`--lane client` 会在 Step 2/3 前因缺 `bundle.client.yaml`
声明 / 缺 `agents/client/` 内容而阻断（Step 2b / 3b 本身对无 `lane_hooks` 声明的 lane 只是
静默跳过，不是阻断点）——**这是内容缺口，不是本 SKILL 编排层面写死
不支持**；`agents/client/`、`bundle.client.yaml` 补上后 `--lane client` 自动可跑，
无需再改本文件。`both` 时 client 半侧按同一逻辑阻断，仅执行 server。
脚本与玩法闸门不在本目录——见 `xc/tools/` 与 `template/<profile>/code-implement/`。
弱模型预算单一事实源：`meta/fw-meta-global-hard-constraints.md`（`HC-I*`，双端共用）。

过程物：`runtime/tasks/<lane>/`、`runtime/gates/<lane>/`。
该 lane 全量完成且非部分 `--range` 时写 `phase=implemented`。

### 准确度分层

| 层 | 谁负责 | 内容 |
|----|--------|------|
| A. 编排壳 | 本文 + `agents/*` | phase / 派 implementer / 调 tools |
| B. 短卡契约 | bundle / 卡片声明的 frameworks 短卡 | 写码细则真相源 |
| C. 系列 / 闸门 | `template/<profile>/code-implement/` | map、id_registry、批次、`scripts/server/tpl-ci-script-run-gates.py`（逻辑侧；lane 子目录见 `scripts/README.md`）。知识/闸门配置按 lane 拆 `bundle.server.yaml`/`bundle.client.yaml`；归属总规则见 `rules/tpl-ci-rule-00-file-ownership.md` |
| 引擎 | `xc/tools/code-implement/` | export / check_gates 调度 / prepare_regen |

profile 规则**不写进**本 SKILL 正文。`agents/` 内**只服务一端**的文件
按 lane 拆分时应放对应 `<lane>/` 子目录并带 `-<lane>` 后缀（如 `agents/server/implementer-server.md`）；
当前仅落地 server lane，用扁平 `agents/xc_implementer.md`——与
`template/<profile>/code-implement/rules/tpl-ci-rule-00-file-ownership.md`
同一套约定；本 SKILL 目录规模小，不再另立一份 rule-00。

## 核心闭环

```text
1) xc/tools/task/tool-tk-check-task-md.py --lane <lane>
2) tools/code-implement/export|prepare_regen → runtime/tasks/<lane>/
2b) 可选 lane 前置 hook（若该 lane bundle 声明 lane_hooks.pre_tools，见下）
2c) plan_parallel_waves.py → runtime/tasks/<lane>/parallel_waves.yaml（默认 max=8）
3) 按波次派 implementer：同波 N 卡须同一条消息并发派齐；波间串行
4) 波返回后并行 check_gates；I* / integration（该 lane）串行
4b) 可选 lane 后置 hook（lane_hooks.post_tools；如 gen_proto.bat 编 pb）
5) 全量 G9 + gen_proto + 收尾编译 → mark_phase；报告 ## <lane>
```

弱模型批次序：`template/<profile>/code-implement/pack/server/tpl-ci-weak-model-batches.md`。

```bash
# 重生前备份当前系列源码（禁止手改产物交差）
py -3 xc/tools/code-implement/tool-ci-backup-codegen-artifacts.py \
  --module-dir xc/xtemp/<module> \
  --series-dir <code_root>/<series-dir> \
  --tag <roundN> --append-errors <本轮错误md>
# <series-dir> 由该 profile 定义（如 game-mahjong 的 src/game_<series>），本 SKILL 不写死
# → runtime/backup/code-*
# → 错误录：xtemp/<module>/_meta/codegen_error_log.md（按模块；不进 git；不在 runtime/）
# → 默认只追加；清空须 --reset-log；写码 Agent 不读

py -3 xc/tools/code-implement/tool-ci-prepare-regen.py --module-dir … --lane <lane> --range T001-T020
# 6-code-implement --module <m> --lane <lane> --range T001-T020 --rewrite
```

**禁止**一次 `--all` 丢给弱模型。
**禁止**为「修生成错」直接手改 `xtemp` / 系列源码目录交差——先备份 + 把结论蒸馏进短卡/rules/闸门，再重生对比。
**禁止**把 `_meta/codegen_error_log.md` 当 implementer must_read（只作人工优化 skill 素材）。

## When to Use

- `/6-code-implement --lane server`（默认；`client` 见上方"内容缺口"说明，落地前会阻断）
- `phase == tasked` 且存在该 lane 的任务文件（`task_<lane>.md` 或旧 `task.md`）

## Input / Output

| 输入 | 路径 |
|------|------|
| 任务 | `task_<lane>.md`（兼容 `task.md`）；联调 `integration.md` |
| code_root | `bundle.lanes.<lane>.code_root` |
| Bundle | `…/template/<profile>/code-implement/bundle.yaml`（路由）+ `bundle.<lane>.yaml`（该 lane 知识/闸门；`client` 当前占位） |
| 短卡 / 映射 / 闸门 | frameworks cards + `template/<profile>/code-implement/` |

| 输出 | 路径 |
|------|------|
| 代码 | 该 lane `code_root` |
| 卡片/gates | `runtime/tasks/<lane>/`、`runtime/gates/<lane>/` |
| 报告 | `runtime/implement_report.md` |

## Workflow

```text
skills/code-implement-skill/SKILL.md --module <m> --lane <server|client|both> [--range] [--rewrite]
```

### Step 1 — Context

确认 module、profile、lane、`code_root`，以及该 lane 的任务文件——命名不写死在本 SKILL：
`tool-common-lane-lib.py`（跨 profile 共用）按 `task_<lane>.md` 解析，找不到则对 `server`
退回未拆 lane 的旧单体 `task.md`（如 `activity-go` 这类不拆 lane 的 profile 就一直用
`task.md`；`game-mahjong` 拆了 lane 则用 `task_server.md`/`task_client.md`）。
写码热路径 **禁止**整本 hld/design/task/glg。

### Step 2 — Cards

```bash
py -3 xc/tools/code-implement/tool-ci-export-task-cards.py --module-dir … --lane <lane> --require-dispatch-ready
# rewrite:
py -3 xc/tools/code-implement/tool-ci-prepare-regen.py --module-dir … --lane <lane> --range T001-T020
```

`dispatch_ready=false` **禁止派发**。本步是通用调度机制（把 task.md 拆成可并行派发的 T-卡片），
Card 里装什么（`domain_cards`、`forbidden`、`may_edit` 等 schema）完全由该 profile 的
`code-implement/templates/<lane>/task_card.yaml` + `scripts/tpl-ci-script-export-task-cards.py`
决定；两者都是通用 launcher，会转发到 profile 目录下的同名脚本/模板（见文件头
`profile_scripts_dir()`）。尚未落地这两个文件的 profile（如 `activity-go`）暂不能跑本步，
按单文件 `task.md` 顺序实现即可，不算偏离本 SKILL。

### Step 2b — 可选 lane 前置 hook（通用，同 design-detail/skills/task-skill/SKILL.md 约定）

若该 lane 的 `bundle.<lane>.yaml` 声明了 `lane_hooks.pre_tools`，按声明顺序串行执行，失败即停；未声明则跳过本步。**具体校验什么、调什么 tools 一律由 profile bundle 决定，本 SKILL 不写死**。

`game-mahjong` 当前仅 `bundle.server.yaml` 声明了本 hook（协议 / ID 登记预检——脚手架与协议作者态已在 **`3-design-arch` Phase B** 完成，这里只校验已同步，缺则**退回概要设计**，勿在 implement 新开脚手架步骤）；`client` lane 暂无等效预检（`bundle.client.yaml` 落地时若声明同类 hook 再补）。

### Step 2c — 并行波次（多 Agent）

```bash
py -3 xc/tools/code-implement/tool-ci-plan-parallel-waves.py \
  --module-dir … --lane <lane> [--range T001-T020] [--max-parallel 8]
# 强制旧串行：--serial ；旧「严格阶段墙」：--strict-layers
```

产出：`runtime/tasks/<lane>/parallel_waves.yaml` + `.md`。

**并行规则（硬 · 有优先级）**：

1. **阶段层（默认软）**：`depends` 未满足不得进波；默认允许 **相邻阶段**同波打包；隔层仍等（`--strict-layers` 恢复旧墙）
2. **调用 `depends`**：依赖仍在待做集 → 不得进波
3. **路径互斥**：`may_edit` 相交 **或** 同目录同 stem 的「双胞胎」文件（不同扩展名但同源，如 C++ 的 `.h/.cpp`；工具按 stem 通用比对，不限定语言/扩展名）→ 拆波；单侧空 path 不再拖死整波

| 可同波并行 | 必须串行 / 拆波 |
| --- | --- |
| depends 已满足且 path/双胞胎不冲突 | depends 未满足 / 同文件链 / 双胞胎 |
| 相邻阶段（默认） | 隔层未完成（或 `--strict-layers`） |
| 各卡独立 `implementer` | `rewrite` 抢同一 path |

默认 `--max-parallel 8`。**禁止**无视 `parallel_waves` 对全清单同时开写。

### Step 3 — Implement / Rewrite（按波）

对 `parallel_waves.yaml` 每一波 **依次**：

1. **同波并行（硬）**：为本波 **每一个** `task_id` 各派 1 个 `implementer`（该 lane 对应的 prompt，见 §A）；必须在**同一条编排消息里并发发出全部**（N 个 Task/Agent 工具调用），**禁止**同波内「写完一张再派下一张」
   - 窄读：本卡 + must_read（≤4）+ **domain_cards≤2（*-short）**
   - 仅当本卡策略为 ②：必须写 override；① 卡保持空 stub
   - 子 Agent **互不共享**写入；只改本卡 `may_edit`
2. **波内全部返回后**：对本波各卡 **并行**跑 `check_gates.py`（可同轮多命令；仍须全部完成再开下一波）
3. PASS 勾选；FAIL ≤3：split / 补短 ctx，禁止加读全手册；失败卡可本波重派，**不要**提前开下一波
4. 本波全 PASS（或明确 deferred）→ 下一波

无 `parallel_waves.yaml` 时先跑 Step 2c；若脚本失败 → 回退 `--serial`（每波 1 卡）。

### Step 3b — 可选 lane 后置 hook（逻辑生成完成后）

若该 lane 的 `bundle.<lane>.yaml` 声明了 `lane_hooks.post_tools`，在**全部写码波次结束**后按声明顺序串行执行，失败即停；未声明则跳过。与 Step 2b 相同：具体跑什么由 profile 决定。

`game-mahjong` server 在此动态调用 `{code_root}/tool/gen_proto.bat` 生成 `*.pb.h` / `*.pb.cc`：脚本路径随该 lane `code_root` 解析，**禁止写死 mahjong_server 路径**；找不到脚本或非 0 退出必须把工具的 ⛔ 报错原文贴出并阻断，禁止静默跳过。

```bash
# 路径随 code_root 动态解析，勿写死
py -3 xc/tools/code-implement/tool-ci-gen-proto.py --code-root <code_root>
```

### Step 4 — Report / 终检

写 `implement_report.md`；更新 `lane_status.<lane>`。

**全量**（非部分 `--range`）写 `phase=implemented` 前必须过 **G9 最终功能点覆盖**、**gen_proto（若 bundle 声明）** 与 **收尾编译**
（均非每卡 G1–G8/G10；G1–G10 是当前 server lane 在 `bundle.server.yaml` 声明的闸门集合，`client` lane 落地后闸门编号不必相同，以其 `bundle.client.yaml` 为准）。
`tool-ci-mark-phase.py` 已经自动接入这些项（经 `code-implement/bundle.yaml.validation.tools`
`when: before_mark_implemented` → `tools/common/tool-common-bundle-gate-runner.py`），**不需要手动先跑
一遍再调 mark_phase**——直接：

```bash
py -3 xc/tools/code-implement/tool-ci-mark-phase.py \
  --path xc/xtemp/change.yaml --module <module> [--lane <lane>] \
  [--code-root <该 lane 的系列目录，见 bundle.lanes.<lane>.code_root + profile 系列目录约定>]
```

`--code-root` 省略时取 `bundle.yaml.lanes.<lane>.code_root`。G9 内部（server lane）：

- 对照 `spec_index.md` 编号 vs 代码字面锚点 + 可选 `feature_coverage_map.yaml` 符号证据
- map 模板：`template/<profile>/code-implement/pack/server/feature_coverage_map.example.yaml` → 复制为 `xtemp/<module>/feature_coverage_map.yaml`
- hard 前缀（profile `gate-g9-final-feature-coverage.py --hard-prefixes` 配置，默认值见脚本，本 SKILL 不复述）有缺口 → **拒绝** `mark_phase`（退出非 0，不写 phase）
- 缺口：补代码锚点/map，或 `deferred` 说明后重跑；勿假完成
- 分批中间态（部分 `--range`）不应调 mark_phase；若确需跳过用 `--skip-final-coverage`（全量收尾前必须补跑一次不带此参数的调用）

`game-mahjong` 在 G9 之后、收尾编译之前会再跑一遍 `tool-ci-gen-proto.py --code-root <code-root>`
（与 Step 3b 同一工具；全量收尾兜底）。脚本不存在或执行失败 → **拒绝** `mark_phase`。

收尾编译（lane 级一次，**不是**每卡 G3S）：命令写在该 lane 的 `bundle.<lane>.yaml compile_cmd`
（禁止写进 `tools/`）。有命令且失败 → **拒绝** `mark_phase`；空/未配 → 降级 WARN，不挡写 phase。

## Notes

1. phase≠`tasked` / 无该 lane 任务文件 → 阻断。
2. 空 acceptance / may_edit → 不派发、不勾选。
3. 编排壳与短卡冲突 → **短卡优先**。
4. 同文件多卡：export 仅第一张允许 `rewrite`；`plan_parallel_waves` 不会把它们放进同一波。
4b. 多 Agent 只按 `parallel_waves` 同波并行；波间仍串行（尊重 `depends`）。同波必须**一条消息并发派齐** N 个 implementer，否则等同串行。
5. 不回写 `spec_*` / `hld`。
6. 每卡验收仍是 acceptance + 该 lane 声明的闸门（server 当前 G1–G8/**G10**）；**全量功能点**只靠 G9 终检，禁止用「单卡闸门过了」代替。收尾编译是 lane 级一次，命令在 `bundle.<lane>.yaml compile_cmd`。protobuf 生成走 `{code_root}/tool/gen_proto.bat`（`tool-ci-gen-proto.py`），找不到/失败硬拦。
7. **规则分层（HC-G5）**：一类规则在短卡 / `meta/fw-meta-rule-layering.md`（`RC-*`）；闸口只挂探针；本 SKILL **不**堆符号级禁令名单。
   **HC-G6**：一类/探针/热路径禁绑玩法实例（写可迁移模式；见 rule-layering §2.1）。
8. 领域红线以卡上 `domain_cards`（≤2 张 `*-short`）为准；一类规则完整索引见 `meta/fw-meta-rule-layering.md` §3（`RC-*`）；本 SKILL 不复述清单，避免与短卡产生双真源。
9. profile 专属命名 / 连边 / 装配（如麻将的「焊装」）等约定一律跟短卡（该 profile 的短卡目录，如 `game-mahjong` 的 `frameworks/server/game-mahjong/base/mahs/*-short.md`）与 `template/<profile>/code-implement/`，**不在本 SKILL 正文列举**；业务数值只在 xtemp/spec。
10. 源文件 **UTF-8**；禁止注释 `???` 占位（探针见 G8）。

## §A. implementer

`DSH `subagent``；按 `--lane` 注入 `agents/xc_implementer.md`，替换
`{task_card_path}` / `{repo_root}` / `{domain_cards_dir}`。
标准 Prompt 填完后，把「收尾硬卡」原文贴在 prompt **最后**。
若 bundle 声明 `closing_card`：再把该 `*-short` **原文**紧贴其后（**唯一**允许全文贴的短卡；profile 关键点）。
**禁止**把 `*-full` / 整本 hld/design/task 贴进 prompt。

## 资源

| 路径 | 用途 |
| --- | --- |
| `xc/tools/code-implement/` | export / prepare_regen / **plan_parallel_waves** / check_gates / **gen_proto** / mark_phase（均已 `--lane` 参数化；gen_proto 按 code_root 动态解析） |
| `template/<profile>/code-implement/` | map、id_registry、weak-model-batches、`scripts/server/tpl-ci-script-run-gates`（逻辑侧；lane 子目录见 `scripts/README.md`）；`bundle.server.yaml`/`bundle.client.yaml`（按 lane 拆分知识配置）+ `rules/tpl-ci-rule-00-file-ownership.md`（归属总规则） |
| 该 profile 的短卡目录（如 `game-mahjong` 的 `frameworks/server/game-mahjong/base/mahs/`） | 短卡真相源 |
| `frameworks/.../meta/fw-meta-rule-layering.md` | 一类规则 vs 探针（HC-G5 / `RC-*`） |
| `agents/xc_implementer.md` | 写码子 Agent 标准 Prompt（server lane） |
| `xc/knowledge/frameworks/server/game-mahjong/meta/fw-meta-global-hard-constraints.md`（`HC-I1`～`HC-I4`） | 双端共用：弱模型上下文预算 |

本 skill **无** `scripts/` / `domains/` / `templates/`：编排壳 only。
