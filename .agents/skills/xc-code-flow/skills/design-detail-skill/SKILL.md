---
name: design-detail
description: >
  Generate lane-scoped detailed design (design_server.md / design_client.md)
  from hld and specs. Supports --lane server|client|both like skills/task-skill/SKILL.md.
  Use for 4-design-detail, 详细设计, 逻辑详细设计, 客户端详细设计.
---

> DSH：本文件是编排正文，不是独立 skill。禁止再 `skill` 加载 OpenCode 旧名。由对应 `commands/*.md` 确认参数后 `read` 本文件。脚本 cwd = 本技能 `resourceBase.path`。派发用 DSH `subagent` / `subagent_fork`。

# design-detail

把已通过的 `hld.md` 按端深化为可实现详细设计。
章节结构、领域规则、并行波次、附加产物目录一律由
`xc/knowledge/template/<profile>/design-detail/` 的 bundle + rules 决定。
本 skill **只写通用编排**，不写任何 profile 业务口径（活动 / 游戏共用）。

委托：`skills/bundle-orchestrator-skill/SKILL.md`（解析 bundle、选 doc、补依赖、算 phase；含可选 `bundle_file`）。

文案约定：命令参数仍是 `--lane server|client|both`；正文称 **逻辑侧（server）** / **客户端（client）**。

## 1. 边界

**做**：确认参数与 lane；缺 `hld` 硬阻断；按 bundle 派子 Agent 产 `docs[].output`；若 lane 声明了前置 hook 则执行；跑 `validation.tools`；写 `report_artifact`；汇总 blocked。

**不做**：

- 硬编码某 profile 的章节 / 模块表 / 波次表 / 框架硬约束
- 改 `hld.md` / `spec_*.md` / proto
- 拆 task、写业务代码
- 手改历史 `xtemp` 产物（重跑本节点再生）

**原则**：上游 `3-design-arch` 只产双端公共契约；本节点按 lane 写单端实现方案。编排与 profile 冲突 → **profile rules 优先**。

## 2. 调用

```text
4-design-detail --module <module> [--lane server|client|both]
skills/design-detail-skill/SKILL.md --profile <profile> --module <module> --lane <server|client|both> [--docs …]
```

- `<module>` **运行期动态**（活动 key / 玩法模块名），工作目录固定为
  `xc/xtemp/<module>/`（下文记 `module_dir`）。bundle 里凡写
  `xc/xtemp/<module>/…` 的路径，执行时用实参 `--module` 替换占位符。
- `--lane` 未传：读顶层 `bundle.default_lane`；未声明则视为 `server`（逻辑侧）。
- 别名归一见 `lane_lib`（如 `逻辑` → `server`）。
- 某端读什么 / 产什么 **只由** 该 profile bundle 决定，本 SKILL 不写死文件名。

返回须含：`module_dir`、实际生成列表、依赖补齐列表、blocked 数量及原因、`report_artifact` 路径（若声明）、执行方式（波次并行 / phase 并行 / 串行退化）。

## 3. 输入 / 输出（解析规则通用）

| 步骤 | 规则 |
| --- | --- |
| ① 定位 | 若 `lanes.<lane>` 声明 `bundle_file`，加载该文件取 `docs`/`execution_plan`（`both` 按声明顺序合并）；未声明则 docs 在同一 `bundle.yaml` |
| ② 选 doc | 优先 `lanes.<lane>.docs`；否则按 `docs[].lane` / `selection_aliases`；两者都缺则本 profile 对 `--lane` 不做启用过滤 |
| ③ 输入 | 各 doc 的 `input_files`（路径中的 `<module>` 替换为实参）；`depends_on` 指向的其它 doc `output` 一并作为输入（可缺则按该 profile rules 降级注明） |
| ④ 主产物 | 各 doc 的 `output`，落在 `module_dir`（常见 `design_server.md` / `design_client.md`，以 bundle 为准） |
| ⑤ 附加产物 | 仅当该 lane 的 rules/bundle 声明时产出（目录结构不在本 SKILL 枚举）；只归属其所属 lane |
| ⑥ 报告 | 仅当顶层 `report_artifact` 声明时产出 |

跨端依赖：只执行 bundle 的 `depends_on`（例如 client 依赖逻辑侧 doc）；**禁止**在本 SKILL 写死「必须等某文件名」。

文件命名与"哪端能改哪个文件"的强制边界只在 profile rules 维护（若 profile 声明了该类规则，如 game-mahjong 的 `tpl-dd-rule-00-file-ownership.md`），本 SKILL 不复述、也不假设所有 profile 都必须提供。

## 4. 角色

| | 主 Agent | 子 Agent（`xc_designer`） |
| --- | --- | --- |
| 职责 | 参数、bundle、可选 hook、按 plan 派发、validation、报告 | 只处理分配到的 unit/doc：读 input/规则/模板 → 落盘声明的 outputs |
| 禁止 | 硬编码领域模板；静默忽略 blocked；把 `agents/xc_architect.md` 注入 4 的子任务 | 补发需求；改职责外文件（**含跨 lane 改动对端专属文件**，归属判定见 profile rules）；保留 `TBD`/`?`/`待确认`；用 HC-A1 当本阶段约束 |

默认派子 Agent（`agents/xc_designer.md`）；**禁止**派 `xc_architect` / 注入 `agents/xc_architect.md`。环境不支持时串行退化并**显式声明原因**。

## 5. 执行流程

不允许跳步。phase / parallel / depends_on / `bundle_file` 遵循 `skills/bundle-orchestrator-skill/SKILL.md`。

| Step | 动作 | 约束 |
| --- | --- | --- |
| 1 | 确认 `--module` / `--profile` / `--lane`；解析 `module_dir` | profile 须能解析到 design-detail bundle |
| 2 | 硬阻断：`module_dir/hld.md` 不存在 | — |
| 3 | 加载 bundle：定位文件、选 doc、补依赖、算 `execution_plan` | `--docs` 可求交/覆盖 |
| 4 | **可选 lane 前置 hook** | 见 §5.1；未声明则跳过 |
| 5 | 按 plan 派子 Agent | 有波次 plan → 按波；否则按 `execution_plan` phase |
| 6 | 跑顶层 `validation.tools`（args 中 `<module>` / `<lane>` 替换为实参） | 非 0 不得 `mark_phase` |
| 7 | 汇总：`report_artifact`（若有）+ blocked；收尾 mark_phase 由命令/tools 约定触发 | — |

### 5.1 可选 lane 前置 hook（通用）

若**当前选中的端侧 bundle**（或顶层 bundle 的 `lanes.<lane>`）声明了 `lane_hooks`，则在派发文档前执行：

| 字段 | 含义 |
| --- | --- |
| `lane_hooks.pre_tools[]` | 与 `validation.tools` 同形：`entry` + `args`（支持 `<module>` 占位） |
| `lane_hooks.wave_plan` | 相对 `module_dir` 的波次计划路径（如 `runtime/design/parallel_waves.yaml`）；存在则 Step 5 按波派发 |

- 有 `wave_plan`：同波各 unit 各派 1 个子 Agent，**互不改对方 outputs**；波间串行；plan 失败且用户未要求 `--serial` 时，可按该 profile rules 退化串行并声明原因。
- 无 `lane_hooks`：只走 `execution_plan`（如多数活动 profile）。

**波次内容、W0/W1、模块文件名、人机分层标题等一律只在 profile rules 维护，本 SKILL 不枚举。**

### 5.2 子 Agent prompt（只含编排项）

对每个 unit/doc 派 1 个 `xc_designer`（DSH `subagent` / `subagent_fork`）。prompt **必须**注入 [`agents/xc_designer.md`](../agents/xc_designer.md) 标准模板，并填路径占位符。

**【禁止全文粘贴】**

- **禁止**把 `rules[]` / `shared_rules[]` / 短卡 / `hld.md` **全文**贴进 prompt（弱模型 FIFO 会先丢掉写法约束）
- 只注入：**路径列表** + 本 unit 的 `focus` + `domain_cards`（≤2 张短卡路径）
- `must_read` / `rules` / `shared_rules` / `domain_cards` 均为路径；子 Agent **必须 Read** `must_read` 与本 unit `domain_cards`；rules 中 ①②③ / SPEC→Judge / 焊装锁硬条必须 Read（禁止等争议才读）
- `hld` 必须 Read focus 点名的章节（Read offset/limit）；focus 没点冻结表时读 §3.1/§4.1/§5；禁止整本
- 标准 Prompt 填完后，把 `designer.md`「收尾硬卡」原文贴在 prompt **最后**（抗 FIFO）
- 若 `wave_plan` / bundle 声明 `closing_card`：再把该 `*-short` **原文**紧贴其后（**唯一**允许全文贴的短卡；profile 关键点，禁止改写、禁止贴 rules 全文）

**【必含】**

- 角色、`doc_id`（或 unit id）、输出绝对路径（均在 `module_dir` 下解析）
- `input_files`（已替换 `<module>`）+ 依赖已产出文件（路径）
- extract / publish 模板路径（若有）
- 本 unit `domain_cards`（≤2）+ `must_read` 路径 + `focus`
- 通用业务约束：只消费 hld 公共约定，不改契约；hld 自相矛盾 ⇒ blocked 回 `3-design-arch`；禁止最终文档留占位符；禁止贴短卡全文

**禁止**把 `agents/xc_architect.md` 当本阶段 Prompt（HC-A1 会让弱模型只写提纲）。

领域「怎么写」只在本 unit `domain_cards` / publish 模板 / `closing_card` 里，**禁止**在本 SKILL 复述，也 **禁止**把全部 rules 原文塞进每个子任务。

## 6. blocked 与完成

**blocked**：上游契约缺口或 hld 自相矛盾 → 回 `3-design-arch`；单端路径无法证实 → blocked。禁止用占位符代替 blocked。

**完成**：

- 所选 lane 的选中文档已生成
- `validation.tools`（若声明）退出 0
- `both`：两端均过闸
- 所有 blocked / 遗留已告知用户

## 7. 资源（只指路）

| 资源 | 用途 |
| --- | --- |
| `skills/bundle-orchestrator-skill/SKILL.md` | bundle / phase / `bundle_file` |
| `agents/xc_designer.md` | 4-design-detail 子 Agent 完整 Prompt（**不是** `architect.md`） |
| `xc/tools/design-detail/` | 通用 launcher（ensure / scaffold / plan_waves / check / mark_phase） |
| `knowledge/template/<profile>/design-detail/` | **全部**领域结构、rules、端侧 bundle、profile 闸门 |
| 顶层 `bundle.yaml` | `lanes` / `default_lane` / `validation` / `report_artifact` |
| `bundle.server.yaml` / `bundle.client.yaml`（若拆分） | 逻辑侧 / 客户端 docs 与可选 `lane_hooks` |

本 skill **无** `scripts/`。
