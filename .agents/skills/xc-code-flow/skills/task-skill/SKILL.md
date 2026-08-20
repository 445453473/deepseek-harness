---
name: task
description: >
  Split designs into lane-scoped task lists (task_server.md / task_client.md)
  plus integration.md for 6-code-implement. Supports --lane server|client|both
  with parallel agents on both. Use for 5-task, 任务拆解, or Coverage Task.
---

> DSH：本文件是编排正文，不是独立 skill。禁止再 `skill` 加载 OpenCode 旧名。由对应 `commands/*.md` 确认参数后 `read` 本文件。脚本 cwd = 本技能 `resourceBase.path`。派发用 DSH `subagent` / `subagent_fork`。

# 任务拆解（skills/task-skill/SKILL.md）

## Overview

把详细设计拆成 **按端独立、可并行写码** 的任务清单；其中 server 清单供逻辑写码 skill 消费（client 写码 skill 未落地）。
默认 **`--lane both`**：并行生成 `task_server.md` + `task_client.md`，再串行写 `integration.md`。

> **写码/交付排期的唯一权威在本节点产物**（`task_server.md` / `task_client.md`）：
> 阶段序（`P0-*`，具体阶段表见该 lane 的 profile rules §0.1，如 `game-mahjong` 的
> `task/rules/server/tpl-tk-rule-01-server-hard-constraints.md`）+ 卡级 `P0`/`P1` + `depends` 链。
> design 的「阅读顺序」≠ 排期；禁止在 design 再抄一套 Txxx 批次。
> 上游 design/hld **可不回写**；非标表述纠偏进验收。
> **可重生成**：合规靠重跑本节点 + tools 闸门，禁止手改清单补洞。
> 闸门入口：`xc/tools/task/tool-tk-check-task-md.py`；**规则实现**在 `template/<profile>/task/scripts/` + `task/rules/`。
> 协议作者态在 `3-design-arch`；**profile / 框架细则勿写进本 SKILL 正文**。
> 交付：tools `mark_lane_status` → `check_task_md --require-delivery` → `mark_phase`。
> profile 硬约束：`meta/fw-meta-global-hard-constraints.md`（`HC-T*`）；一类规则索引：`meta/fw-meta-rule-layering.md` §3（`RC-*`，本 SKILL 不复述清单）；短卡 id 一律 `*-short`。
> FN 锚点 / 派生字段查询 / 装配类名（如麻将的「焊装」）等落卡细则：见该 lane 的 profile rules §0.1b（同上）。

本 skill **只编排**：读 bundle → 派 Agent → 调 tools → 失败则停。
清单**零件/Step 正文由子 Agent 按 publish/rules 填满**；tools 可先生成**阶段骨架**（固定 P0-a…卡 + 默认 depends），再由 Agent 填 AGENT 区块；闸门 / 清产物 / export / mark 仍走 tools。

委托：`skills/bundle-orchestrator-skill/SKILL.md`（解析 bundle、选 doc、补依赖、算 phase；含 `bundle_file` 拆分——顶层 `bundle.yaml` 只留 `lanes`/`validation`，docs 在 `bundle.server.yaml`/`bundle.client.yaml`/`bundle.both.yaml`）。

## 核心闭环

```text
5-task --lane server|client|both
  → task_server.md / task_client.md（+ integration.md）
  → xc/tools/task/tool-tk-check-task-md.py --lane …
  → mark_lane_status + task.md 索引壳
  → 6-code-implement --lane …
```

## When to Use

- `/5-task --module <module> [--lane server|client|both]`
- 为 rewrite 重生成准备分端验收

## Input / Output

| 输入 | 路径 |
| --- | --- |
| design / hld / spec | `xc/xtemp/<module>/` |
| Bundle | `…/template/<profile>/task/bundle.yaml` |

| 输出 | 条件 |
| --- | --- |
| 各 lane 主产物（`docs[].output`；文件名不写死本 SKILL，由 profile bundle 决定，如 `game-mahjong` 拆 lane 用 `task_server.md`/`task_client.md`，`activity-go` 不拆 lane 统一 `task.md`） | 对应 lane 被选中 |
| `integration.md` | lane=both（单端可写「联调延后」短文件；仅拆 lane 的 profile 需要） |
| `task.md` | 拆 lane 时的兼容索引壳；未拆 lane 时即主产物本身 |
| `runtime/lane_status.yaml` | 各 lane 状态 |

**不写** phase（命令调 tools `mark_phase.py`）。

## Workflow

```text
skills/task-skill/SKILL.md --profile <p> --module <m> --lane <server|client|both> [--docs …]
```

| Step | 动作 |
| --- | --- |
| 1 | 确认 module / profile / **lane**（默认 `both`） |
| 2 | 校验本 lane 所需 design |
| 3 | 加载 bundle（若 `lanes.<lane>` 声明 `bundle_file` 则先打开对应端子文件取 `docs`/`execution_plan`/可选 `lane_hooks`；`both` 按声明顺序合并）；按 `lanes.<lane>.docs` 选 doc |
| 4 | **可选 lane 前置 hook**（见 §4.1）；未声明则跳过 |
| 5 | 按 plan 派子 Agent：有 `lane_hooks.wave_plan` → 按波派发；否则按 `execution_plan` |
| 6 | both：主 Agent 写 `integration.md`（由 bundle `depends_on` 触发；仅 `I*` + `Tnnn@server/@client`） |
| 7 | `check_task_md.py --lane …`；非 0 **不得手改交差**（含 FN 覆盖 / P1 下限，闸门细则见 profile rules） |
| 8 | `mark_lane_status.py --status tasked --write-index` |
| 8b | `check_task_md.py --require-delivery` |
| 8c | `mark_phase.py` |

### 4.1 可选 lane 前置 hook（通用，同 skills/design-detail-skill/SKILL.md 约定）

若**当前选中的端侧 bundle**（或顶层 bundle 的 `lanes.<lane>`）声明了 `lane_hooks`，则在派发文档前依次执行：

| 字段 | 含义 |
| --- | --- |
| `lane_hooks.pre_tools[]` | 与 `validation.tools` 同形：`entry` + `args`（支持 `<module>` 占位）；按声明顺序串行执行，失败即停 |
| `lane_hooks.wave_plan` | 相对 `module_dir` 的波次计划路径（如 `runtime/tasks/server/parallel_waves.yaml`）；存在则 Step 5 按波派发 |

- 有 `wave_plan`：同波各 shard/unit 各派 1 个子 Agent，**互不改对方 outputs**；波间串行；plan 失败且用户未要求 `--serial` 时，可按该 profile rules 退化串行并声明原因。
- 无 `lane_hooks`：只走 `execution_plan`（如 `activity-go` 等无并行拆卡需求的 profile）。

**波次内容、固定骨架卡号（如 `T000–T020`）、shard 合并、FN 覆盖闸门等一律只在 profile rules 维护，本 SKILL 不枚举**（`game-mahjong` 服务端见 `task/rules/server/tpl-tk-rule-01b-server-parallel-waves.md`）。

### 5.2 子 Agent prompt（只含编排项）

对每个 shard/unit 派 1 个 `xc_tasker`（DSH `subagent` / `subagent_fork`）。prompt **必须**注入 [`agents/xc_tasker.md`](../agents/xc_tasker.md) 标准模板，并填路径占位符。

**【禁止全文粘贴】**

- **禁止**把 `rules[]` / 短卡 / `hld.md` / 整本 `design_server.md` **全文**贴进 prompt
- 只注入：**路径列表** + 本 shard 的 `focus` + `domain_cards`（≤2）
- `must_read` 只给路径（骨架 `task_server.md` + 本 M-*.md）；子 Agent **必须 Read** 这些路径（可按 FN 切片），禁止等争议才读
- 标准 Prompt 填完后，把 `tasker.md`「收尾硬卡」原文贴在 prompt **最后**
- 若 `wave_plan` / bundle 声明 `closing_card`：再把该 `*-short` **原文**紧贴其后（**唯一**允许全文贴的短卡；profile 关键点）

**禁止**把 `agents/xc_architect.md` 当本阶段 Prompt。

### 并行拆任务（lane=both）

- 各 lane 按自己声明的 `lane_hooks`（有则按波，无则按 `execution_plan`）独立生成，互不阻塞
- 跨端整合固定由主 Agent 收尾 `integration.md`（bundle 的 `depends_on` 触发；见 §Input/Output）
- **禁止**单端清单 `depends` 带另一端 `@tag`

### 生成期降 Token（通用）

优先用 `spec_index` + design 章节锚点分片读取，禁止整本对端 design / 全手册反复进上下文；具体分片粒度、固定骨架卡号等由 profile `lane_hooks` + rules 决定，本 SKILL 不复述。

## 任务卡格式与排期

主行：`- [ ] T001 P0 …`；细拆 `Tnnna`。跨端引用 **仅**出现在 `integration.md`。

**各 lane 阶段序**（依赖方向不可反；编号可跳）由该 lane 的 profile rules §0.1 定义（同上）；本 SKILL 不复述具体阶段名。
同文件多卡通用切法：`契约(P0) → 主路径(P0) → 分支(P1) → 收尾/集成`（收尾形态如麻将的「组包/焊装」，具体由 profile 定义），用 `depends` 串联。
细则见该 lane 的 profile rules §0.1c + 双端共用的 `task/rules/tpl-tk-rule-02-weak-model-split.md`。

### 弱模型细拆硬约束

完整硬上限（P0/P1 比例、FN 覆盖、Step 契约 depends、同 path 增量卡数、验收预算等）见双端共用的
`task/rules/tpl-tk-rule-02-weak-model-split.md`（弱模型细拆）+ 该 lane 的 profile rules（FN 锚点/脚手架路径映射，
如 `game-mahjong` 的 `task/rules/server/tpl-tk-rule-01-server-hard-constraints.md`）；本 SKILL 不复述具体数值/路径，
避免与 profile 规则产生双真源。

## 重生成清理

```bash
py -3 xc/tools/task/tool-tk-clean-task-artifacts.py \
  --module-dir xc/xtemp/<module> --lane <lane> --reset-phase detailed
# 连同清掉 6-code-implement 导出卡：
#   … --purge-export
```

默认会清：`task_*.md` / `task.md` / `lane_status` / `shards/` / `parallel_waves.*` / skeleton。
`--purge-export` 另清 `runtime/tasks/<lane>/T*.yaml|.ctx.md|.touched.txt`。

## Profile 规则

`knowledge/template/<profile>/task/`（`rules/` · `publish/` · `scripts/`）
脚手架路径、Context 发包选型、SPEC 域等 **只在**上述 rules / 短卡。

## 阶段完成条件

- 所选 lane 清单可解析；`check_task_md --lane` 通过
- both：integration 已写；lane_status 两端 `tasked`

## 资源

| 路径 | 用途 |
| --- | --- |
| `xc/tools/task/` | scaffold / **plan_parallel_waves** / **merge_task_shards** / check / mark / clean |
| `xc/tools/common/` | task_id_lib / lane_lib |
| `template/<profile>/task/` | 硬约束与闸门实现（`rules/`·`extract-spec/`·`publish/`·`scripts/` 下按 lane 分 `server/`/`client/` 子目录，双端共用留根目录；见 `rules/tpl-tk-rule-00-file-ownership.md`） |
| 顶层 `bundle.yaml` | `lanes` / `validation` / `main_artifact` |
| `bundle.server.yaml` / `bundle.client.yaml` / `bundle.both.yaml`（若拆分） | 逻辑侧 / 客户端 / 跨端专属 docs |

本 skill **无** `scripts/`。
