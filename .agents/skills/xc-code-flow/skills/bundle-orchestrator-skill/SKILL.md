---
name: bundle-orchestrator
description: Load bundle.yaml, resolve selected docs/templates, expand depends_on, and compute phase execution order using the shared management bundle loader. Use when a skill is driven by bundle.yaml, supports --docs/--templates, or needs execution_plan-based orchestration.
---

> DSH：本文件是编排正文，不是独立 skill。禁止再 `skill` 加载 OpenCode 旧名。由对应 `commands/*.md` 确认参数后 `read` 本文件。脚本 cwd = 本技能 `resourceBase.path`。派发用 DSH `subagent` / `subagent_fork`。

# Bundle Orchestrator

为基于 `bundle.yaml` 驱动的业务 Skill 提供统一的解析、选择和 phase 调度约定。

适用场景：

- 业务 Skill 使用 `xc/knowledge/template/<profile>/<category>/bundle.yaml`
- 需要支持 `--docs` / `--templates`
- 需要支持 `depends_on`
- 需要支持 `execution_plan.phases`

## 通用脚本

唯一实现：

`xc/tools/bundle/bundle_loader.py`

该脚本负责：

- 读取 bundle 文件
- 标准化 `docs[]`
- 按 `selection_aliases` 匹配用户选择
- 自动补齐 `depends_on`
- 计算 `execution_plan`
- 在 phase 内结合 `depends_on + execution.priority` 排序
- 为 `docs[]` 补齐 `extract_template` / `publish_template` 双模板兼容信息
- **路径解析**：自动将 bundle 中的相对路径解析为仓库相对路径（相对 bundle 所在目录）

**路径解析规则**：

```python
# bundle.yaml 中的相对路径
template: "extract-spec/overview.md"

# 自动解析为仓库相对路径（相对于 bundle 所在目录）
xc/knowledge/template/<profile>/spec-clarify/extract-spec/overview.md
```

## 使用方式

### Step 1：定位 bundle 文件

按业务 category 定位：

- spec-clarify：`xc/knowledge/template/<profile>/spec-clarify/bundle.yaml`
- design-arch：`xc/knowledge/template/<profile>/design-arch/bundle.yaml`
- design-detail：`xc/knowledge/template/<profile>/design-detail/bundle.yaml`
- task：`xc/knowledge/template/<profile>/task/bundle.yaml`
- testcase：`xc/knowledge/template/<profile>/testcase/bundle.yaml`
- code-implement：`xc/knowledge/template/<profile>/code-implement/bundle.yaml`

> **例外（逻辑侧/客户端拆分，跨 stage 通用）**：若该 profile 在 `lanes.<lane>` 下声明了 `bundle_file`（如 game-mahjong 的 `design-detail`、`task`），顶层 `bundle.yaml` 本身**不含** `docs[]`，需先按 `bundle_file` 打开对应端的子文件取 `docs`/`execution_plan`（及可选 `lane_hooks`），再继续下面的 Step 2+；顶层文件只保留 `lanes`/`default_lane`/`validation`/`report_artifact`/`main_artifact` 等编排字段。`bundle_file` 可以是单个文件，也可以是**列表**（如 `both: [bundle.server.yaml, bundle.client.yaml, bundle.both.yaml]`）——按声明顺序依次打开并**合并** `docs`/`execution_plan`（不去重、不排序，纯拼接）；列表中允许出现跨端专属（既非 server 也非 client 独占，如 `task` 的 `integration` 文档）的额外文件。未声明 `bundle_file` 的 profile（如 activity-go）不受影响，仍按本节默认单文件流程处理。端侧路径中的 `<module>` 为运行期动态占位（`xc/xtemp/<module>/`）。

### Step 2：读取 bundle

业务 Skill 先确定：

- `profile`
- `stage`
- `main_artifact`
- `report_artifact`
- `id_key`
- `spec_dir`（可选）：`xc/xtemp/<module>/` 目录路径，用于 `auto_enable` 判断时解析 `input_files` 中的相对路径

然后按这些参数调用通用 bundle loader。

常见 `id_key`：

- spec-clarify：`template_id`
- design-arch：`doc_id`
- task / design-detail / testcase / code-implement：`doc_id`

**`default_inputs` 字段说明**：
bundle 顶层的 `default_inputs` 声明主 Skill 在该阶段默认需要加载的输入类型。业务 Skill 应据此准备对应的输入文件：

- `spec-clarify`：`requirement_main_artifact: true` 表示需要需求主文件，`metadata: true` 表示需要元数据
- `design-arch`：`breakdown_dir: true` 表示需要 `xc/xtemp/<module>/` 下的需求拆解目录
- `design-detail`：`arch_hld_dir: true` 表示需要技术架构概要文档目录
- `task`：`design_dir: true` / `coverage_map: true` 等表示需要设计冻结文档或任务覆盖账本；实际读取范围仍以各 `docs[].input_files` 为准
- `testcase`：`task_handoff: true` 表示需要 `5-task` 产出的 `task-handoff.json`（testcase 节点本身仍未落地），测试用例生成输入仍以各 `docs[].input_files` 为准
- `code-implement`：`design_client_freeze: true` / `task_client: true` 等表示需要客户端/服务端冻结文档和任务卡

**`docs[].kind` 字段说明**：
bundle 可用 `kind` 声明文档在业务 Skill 中的语义类别。`skills/bundle-orchestrator-skill/SKILL.md` 不对 `kind` 做业务判断，只负责透传给业务 Skill 和子任务 prompt。常见取值示例：

- task 阶段：`freeze_shard`、`freeze_index`、`task_shard`、`coverage_reconcile`、`gap_scan`、`self_check`、`handoff`、`report`
- testcase 阶段：`testcase_shard`、`testcase_coverage`、`testcase_self_check`、`testcase_report`

新增 `kind` 不应要求修改业务 Skill；只要对应 phase、输入、模板、输出、规则以及可选 checklist 已由 bundle 声明，业务 Skill 应按通用 phase 调度规则执行。

### Step 3：解析用户选择

若用户未显式指定子集：

- 选择 `enabled_by_default: true` 的全部条目

若用户显式指定：

- 先按唯一 ID 匹配
- 再按 `selection_aliases` 匹配
- 自动补齐 `depends_on`
- 若仍未命中，报错并列出可选值

常见映射：

- spec-clarify：`--templates overview,reward`
- design-arch：`--docs proto,server`

#### 3.1 触发与选择规则

默认整套执行：

- 当用户说"生成整套""批量提取""全部生成""生成 tech""提取需求"这类泛化请求时
- 默认选择 bundle 中 `enabled_by_default: true` 的全部条目

指定子集执行：

- 当用户明确说"只生成某几个文档"或传入 `--docs` / `--templates` 时
- 只执行命中的条目及其自动补齐依赖

歧义处理：

- 若用户只说"生成协议""提取配置"这类局部目标，但 profile 或条目标识不够明确
- 先由业务 Skill 结合上下文判断
- 仍不明确时，再由业务 Skill 向用户澄清

#### 3.2 自动启用规则（auto_enable）

部分文档的 `enabled_by_default` 为 `false` 但配置了 `auto_enable: { enabled: true }`。解析器会：

1. 扫描该文档的 `input_files`，筛选出指向 `spec_*` 的路径
2. 检查这些文件在 `spec_dir` 下是否存在且有实质内容（超过 100 字符且不含大量占位符）
3. 若存在，将该文档的 `enabled` 自动设为 `true`，无需用户显式指定

典型用例：`client-payment-design` 仅在存在有效 `spec_payment.md` 时才启用。

### Step 4：计算 phase 顺序

1. 若 bundle 定义 `execution_plan.phases`，先按 phase 顺序执行
2. phase 内：
   - 先满足 `depends_on`
   - 再参考 `execution.priority`
3. 若无 `execution_plan`：
   - 回退为基于 `depends_on` 的拓扑执行
4. 加载器在每个 phase 上额外透传 `output_kind`（默认 `full`）与 `registry`，供业务 Skill 实现两遍法等 phase 语义（见 5.4）；同一 doc 可在多个 phase 重复出现，加载器不跨 phase 去重。

`execution_plan.phases` 允许业务 Skill 扩展阶段名。以 testcase 阶段为例，可声明：

- `testcase-docs`：并行生成 `testcase-qa` 与 `testcase-dev`

这些 phase 与普通 phase 一样遵守 `mode`、`depends_on`、`execution.priority`、失败回退和路径解析规则；测试维度与输出格式由 bundle 的 template/rules 决定，不应写进 Skill。

### Step 5：phase 执行规则

#### 5.1 执行模式

1. `phase.mode = sequential`
   - 逐项执行
   - 任一失败时，当前 phase 立即停止
2. `phase.mode = parallel`
   - 必须在**同一个 response message 中并发发出多个 `subagent` 调用**（同一消息内含多个 tool call block），禁止按列表顺序逐一启动
   - phase 结束后统一汇总成功/失败状态
   - ⚠️ 若不在同一消息内并发发出，子 Agent 将串行执行，失去并行意义
3. phase 内无 `priority` 时，保持 bundle 声明顺序
4. 若某条目依赖未满足，不得强行继续执行

#### 5.2 Agent 角色传递

启动每个子任务时：

1. 读取 `docs[].execution.agent_role`
2. 若未定义，默认使用 `extractor`
3. **解析角色定义路径**：按以下优先级查找（找到即用）：
   1. **仓库参考文档**：`agents/<agent_role>.md`（如 `agents/xc_extractor.md`，本仓库当前约定）
   2. **阶段 + 角色限定**：`agents/<stage>-<agent_role>.md`（如未来有阶段特化 Agent 时启用）
   3. **阶段专职**：`agents/<stage>-agent.md`（如 `spec-clarify-agent.md`，旧约定回退）
   4. **禁止兜底到 architect**：找不到角色文件则停手报错，**不得**把 `agents/xc_architect.md` 当未知角色默认 Prompt
4. 取该文件中的「标准 Prompt 模板」作为子任务 prompt 骨架；按本次任务填充输入清单、模板路径、输出路径、bundle 声明的 `shared_rules` / `validation.checklists` **路径**（**禁止**把 rules/shared_rules/hld 全文贴进 prompt；角色文件若有「收尾硬卡」则贴在 prompt 最后；若 wave/bundle 有 `closing_card` 再贴该短卡原文）
5. 使用 `subagent`启动子任务，`subagent_type` 一律设为 **`general`**，把上一步解析到的 prompt 全文注入 prompt 字段
6. **阶段隔离**：`agent_role: architect` / `agents/xc_architect.md` **仅允许** `design-arch`。`design-detail` / `task` / `code-implement` 出现 architect ⇒ 停手，改用该阶段自己的角色（4 = `designer`；5 = `tasker`；6 = `implementer`）

Agent 参考文档目录：`agents/`，文件名为 `extractor.md` / `reviewer.md` / `architect.md` / `designer.md` / `tasker.md` / `implementer.md`（YAML `name` 仍为 `xc_<role>`）。

当前已落地的玄武角色（角色定义在 `agents/`，对应 `skills/` 的 §X.A 提供调用约定）：

- `xc_extractor`（见 `agents/xc_extractor.md`，调用约定见 `skills/spec-clarify-skill/SKILL.md` §5.A）：1-spec-clarify 节点需求提取（默认）
- `xc_reviewer`（见 `agents/xc_reviewer.md`，调用约定见 `skills/spec-check-skill/SKILL.md` §5.A）：2-spec-check 节点质量校验
- `xc_architect`（完整 Prompt：`agents/xc_architect.md`）：**仅** 3-design-arch 节点架构设计（HC-A1：不写单端实现）
- `xc_designer`（完整 Prompt：`agents/xc_designer.md`）：**仅** 4-design-detail 节点详细设计（必须写单端蓝图；禁止 HC-A1）
- `xc_tasker`（完整 Prompt：`agents/xc_tasker.md`）：**仅** 5-task
- `xc_implementer`（见 `agents/xc_implementer.md`）：6-code-implement 单卡写码

角色与阶段默认映射（业务 Skill 可在 `bundle.yaml` 的 `docs[].execution.agent_role` 显式覆盖，但不得跨阶段盗用 architect）：

- `spec-clarify` 阶段 → `xc_extractor`
- `spec-check` 阶段 → `xc_reviewer`
- `design-arch` 阶段 → `xc_architect`
- `design-detail` 阶段 → `xc_designer`
- `task` 阶段 → `xc_tasker`
- `code-implement` 阶段 → `xc_implementer`

#### 5.3 子任务 Prompt 结构

子任务 prompt 必须包含：

1. **角色声明**：明确 `agent_role` 和职责
2. **输入清单**：bundle 为该文档声明的 `input_files` 和依赖文档
3. **模板路径**：`docs[].extract_template` / `docs[].publish_template` / `docs[].template` 解析后的仓库相对路径；双模板场景必须明确提取模板和发布模板
4. **输出路径**：`docs[].output` 的仓库相对路径
5. **执行要求**：只读取自己的模板、规则和输入；提取阶段使用 `extract_template`，最终落盘结构使用 `publish_template`
6. **校验标准**：输出文件存在、无占位符残留、关键字段一致

#### 5.4 phase 的 `output_kind` 与两遍法（registry）

phase 可声明 `output_kind`，加载器（`bundle_loader.build_phase_execution_order`）会随 `phase_id/description/mode/docs` 一并透传 `output_kind` 与 `registry` 两个字段。`skills/bundle-orchestrator-skill/SKILL.md` 只透传，不做业务判断；具体语义由业务 Skill 解释。常见取值：

- `output_kind: full`（默认）：本 phase 直接产出最终结果文件（`docs[].output`）。
- `output_kind: registry`：本 phase **只起号**，产出"编号清单"而非最终文件。配合 `registry` 字段使用：
  - `registry.artifact`：合并后的全局编号清单文件名（如 `spec_index.md`）
  - `registry.fragment_pattern`：各 doc 第一遍各自产出的碎片名模式（如 `spec_index.{template_id}.md`）
  - `registry.merge_by: main_agent`：碎片由主 Agent 合并为 `artifact`，**避免并行 phase 内多个子 Agent 写同一文件冲突**
  - `registry.input`（在后续 `full` phase 上声明）：该 phase 子任务的硬输入编号清单

**两遍法（two-pass）调度约定**：当 bundle 用两个 phase 覆盖同一批 docs（先 `registry` 后 `full`）时——

1. 先执行 `registry` phase：并行启动各 doc 子任务，子任务用 `docs[].enumerate_template`（加载器解析为 `enumerate_template_path`）只起号、各写碎片。
2. phase 结束后由**主 Agent 合并**碎片为 `registry.artifact`，再进入下一 phase。合并未完成不得进入 `full` phase。
3. 再执行 `full` phase：并行启动各 doc 子任务，把 `registry.input`（编号清单）作为硬输入，子任务用 `extract_template`/`publish_template` 产出最终文件，编号一律复用清单、禁止改号或新增。

> 同一 doc 出现在多个 phase 是允许的：加载器不跨 phase 去重，按 phase 声明顺序各渲染一次。
> `enumerate_template` 与普通模板一样按"相对 bundle 目录"解析路径。

### Step 6：失败回退

1. `sequential` phase 中任一条目失败：
   - 立即停止当前 phase
   - 标记下游依赖为 blocked
2. `parallel` phase 中部分失败：
   - 保留成功结果
   - 仅重跑失败项
3. 汇总后发现一致性问题：
   - 只重写受影响项
   - 再重建主报告/主索引文档
4. 若关键依赖项失败：
   - 不允许进入后续依赖 phase
5. 若条目 `execution.mode=deterministic` 且声明了 `fallback_mode: ai_subagent`：
   - 先记录 deterministic 失败原因
   - 将该条目按原有 `extract_template + input_files` 回退为一次 AI subagent 执行
   - 仅当 deterministic 与 fallback 均失败时，才阻断后续依赖 phase

### Step 7：业务 Skill 接入方式

业务 Skill 至少需要提供：

- bundle 路径
- `id_key`
- 阶段输入来源
- 输出目录
- 报告产物
- 是否推进阶段

若 bundle 使用双模板：

- 提取阶段读取 `extract_template`
- 最终落盘读取 `publish_template`
- 未声明时统一回退到 `template`

业务 Skill 不需要重复描述：

- `--docs` / `--templates` 匹配规则
- `depends_on` 补齐规则
- `execution_plan` phase 规则
- phase 失败后的 blocked / retry 策略
- “默认整套 vs 指定子集”的通用触发规则
- “整套执行 / 子集执行 / 独立目录模式”的通用示例模式

### Step 8：通用执行示例模式

整套执行：

- 输入一个工作项 ID 或输入目录
- 不显式指定子集
- 读取 bundle 后，执行 `enabled_by_default: true` 的全部条目

子集执行：

- 显式传入 `--docs` 或 `--templates`
- 匹配条目并自动补齐依赖
- 输出“实际命中项 + 自动补齐项”

独立目录模式：

- 输入 `profile + input + output`
- 不依赖 dmctl
- 仍按同一套 bundle 规则执行

## 业务 Skill 的职责边界

`skills/bundle-orchestrator-skill/SKILL.md` 只负责：

- bundle 解析
- 子集选择与依赖补齐
- phase 顺序与执行规则
- phase 失败回退规则

业务 Skill 仍负责：

- 输入源定位
- 报告结构
- 主文档汇总
- 阶段推进
- 领域特有校验

## 重要约束

- 不在业务 Skill 中重复实现 bundle 解析逻辑
- 不再为每个 Skill 新增一份 `parse_bundle.py` 包装层，优先直接复用 management 通用脚本
- 旧包装脚本若无兼容必要，应删除
- `bundle.yaml` 可以有注释，但注释不应承载机器依赖的语义
