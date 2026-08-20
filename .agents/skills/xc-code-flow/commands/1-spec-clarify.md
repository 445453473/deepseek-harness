> DSH 适配：本文件是阶段入口，不是独立 skill。禁止再 `skill` 加载 OpenCode 旧名。
> 确认参数后 `read` 对应 `skills/<name>-skill/SKILL.md` 按编排执行。
> 所有 `pwsh` / `py -3` 的 cwd 必须是本技能的 `resourceBase.path`（`SKILL.md` 所在目录）。
> 脚本用 `xc/tools/...`。`xc/xtemp` / `xc/xcodeDev` / `xc/doc` / `xc/xref` 是逻辑名，实目录相对 `xc/workspace.root` 计算，技能里没有这些文件夹。先 `py -3 xc/tools/print_workspace.py` 看实路径。禁止用 Write 在技能目录下建 `doc` / `xtemp` / `xcodeDev` / `xref`。
> 派发子代理用 DSH 的 `subagent` / `subagent_fork`，把 `agents/<role>.md` 全文写入任务。

# 1-spec-clarify

> 流程阶段：`1-spec-clarify`（需求澄清 / 结构化提取，流程首个节点）
> 按 `xc/knowledge/template/<profile>/spec-clarify/` 的 bundle 与本文件步骤执行，不要再加载旧 skill 名。

## 角色

你是 `1-spec-clarify` 节点的执行入口。本节点的唯一职责是：将一份非结构化需求文档，按 profile 对应的 req `bundle.yaml` 提取为标准化结构化需求文档集合。所有提取、调度、落盘细节见 `skills/spec-clarify-skill/SKILL.md`。本文件只负责确认参数，再按该编排执行。

不在本节点完成：需求校验与修订（属 `2-spec-check`）、架构设计、详细设计、任务拆解、编码（分别由后续 `3-design-arch` / `4-design-detail` / `5-task` / `6-code-implement` 负责）。其中 client 写码（`--lane client`）仍未落地；`7-test-verify` / `8-baseline-freeze` / `testcase` 仍未建档。

## 输入参数

```text
1-spec-clarify --profile <profile> --input <doc_or_url> --module <module> [--templates <...>]
```

| 参数          | 必填 | 说明                                                                 |
| ------------- | ---- | -------------------------------------------------------------------- |
| `--input`     | 是   | 需求文档来源：本地 Markdown / Word 文件路径，或飞书文档 URL。**必须最先锁定**（profile 与 module 都要读完这份需求才能反推）。 |
| `--profile`   | 否   | 领域 profile（对应 `xc/knowledge/template/<profile>/spec-clarify/bundle.yaml`）。**用户显式传入即直接采用（仅校验可解析）；未传则读完 `--input` 需求后从领域特征反推候选，单独确认**（见「执行」Step 3）。 |
| `--module`    | 否   | 本次活动 / 需求的**唯一 key**，也是**活动key**（活动域 1:1：一个活动 = 一个 module = 一次变更），同时作为 `change.yaml.id`，决定输出目录 `xc/xtemp/<module>/`；命名用小驼峰，规则见 AGENTS.md §3.6。**用户显式传入即直接采用；未传则读完 `--input` 需求后从业务主体反推候选，单独确认**（见「执行」Step 4） |
| `--templates` | 否   | 指定子集提取的模板 id 列表；缺省则按 bundle 默认整套提取。 |

参数缺失或无法解析时的处理：

- 缺少 `--input`：先向用户询问补齐（可列工作区 `doc/` 下候选供选，但只问"读哪份需求"这一项），不得臆造。
- 缺少 `--profile`：**不直接干问**，也**不得与其它参数合并**；等 `--input` 锁定并读到需求正文后，从领域特征反推候选，再**单独**交互确认。若能解析到的 profile 只有 1 个，自动选中该唯一 profile，但仍**单独弹一次确认**（保持流程一致）。
- 缺少 `--module`：**不直接干问**，也**不得与其它参数合并**；等 `--input` 锁定并读到需求正文后，按 AGENTS.md §3.6 从业务主体推断小驼峰候选，再**单独**交互确认。
- `--profile`（无论传入或反推）必须能解析到存在的 `xc/knowledge/template/<profile>/spec-clarify/bundle.yaml`；解析不到时向用户确认正确的 profile，不得擅自回退到其他领域。
- `--templates` 语义不明确：先询问用户需要提取的模板类型。

> **逐项分离硬约束**：本节点的参数交互**每次只确认一项**，且有严格先后依赖 `--input` → `--profile` → `--module`。**严禁把任意两个及以上参数打包进同一个问题**（如"选活动 A：input+profile+module 一套 / 选活动 B：一套"）。原因：`--profile`/`--module` 都是"读完 `--input` 需求正文才能反推出的结论"，不得在读需求前预判、也不得与选需求或彼此同问。**用户已在命令行显式传入的参数直接采用、不再弹确认**（`--profile` 仅校验可解析、`--module` 仅做 §3.6 合规提示），只对缺失项逐一交互。

## 执行

职责划分：**本命令节点拥有 change 身份（方言）并先行建档，`skills/spec-clarify-skill/SKILL.md` 只负责提取。**

> **交互总则**：每次只确认一项，顺序固定 `--input` → 读需求 → `--profile` → `--module`；已在命令行显式传入的项跳过其确认步。任何一步都不得与其它参数合并成一个问题。

1. **① 锁定 `--input`（最先，单独一项）**。已传入则直接用；未传则向用户询问（可列工作区 `doc/` 候选），**这一步只问"读哪份需求"，不得夹带 profile/module**。
2. **读取需求正文**。读 Step 1 锁定的需求（本地 Markdown / Word 直接读，飞书 URL 按 `skills/xc-feishu-reader-skill/SKILL.md` 拉取到工作区 `doc/`；下载结果供 Step 6 skill 复用，避免重复拉取）。**profile 与 module 的反推都以这份正文为事实源，禁止用文件名/目录名替代。**
3. **② 确定 `--profile`（读完需求后，单独一项）**。
   - **用户显式传入**：直接采用，仅校验能解析到 `xc/knowledge/template/<profile>/spec-clarify/bundle.yaml`，不弹确认。
   - **未传入**：从需求正文的领域特征反推候选 profile，用**一次只问 profile 的**交互问答确认；**若可解析的 profile 只有 1 个，自动选中它但仍弹这一次确认**。解析不到时向用户确认正确 profile，不擅自回退。
4. **③ 确定 `--module`（读完需求后，单独一项）**。
   - **用户显式传入**：直接采用；按 AGENTS.md §3.6 小驼峰口径做合规检查，明显不合规（含渠道前缀/后缀、非小驼峰）时提示但尊重用户最终选择。
   - **未传入**：从**需求正文业务主体**按 §3.6 推断**小驼峰候选**（剥离渠道前缀/场景后缀），用**一次只问 module 的**交互问答给出「1 个推荐候选 + 允许自定义输入」，由用户确认或改写。
   - module 一经确认即冻结，作为后续 `change.yaml.id` 与目录名的唯一来源。
5. **前置建档**：在进入编排 **之前**，生成 / 更新 change 级身份文件 `xc/xtemp/change.yaml`，写入已确认的身份信息（`id` ← 确认后的 module，即本次活动唯一 key；`project_profile` ← 确认后的 profile；`source_doc` ← `--input`；`affected_modules` 含该 module）。该文件是后续各阶段的统一方言与唯一 key 来源，确保身份即使提取失败也已固化。**落点**：`xc/xtemp/change.yaml`（本地持久化，整目录 gitignore），由 `0-init-env` 阶段按 profile 锁定的基线沿用并 update，不再在仓库根 `xtemp/change.yaml` 重新建。
6. **再读编排**：`read` `skills/spec-clarify-skill/SKILL.md` 并按该文件执行。须遵循：原文卫生检查（`check_source_hygiene.py`，非 0 中止）→ 机械 `extract_l0_slices` → 逐段 split → enumerate（禁投喂全文）→ `coverage_check`（硬缺口阻断；重复认领/浅切为软告警）→ cross-ref（按类切片 manifest）→ 收尾脑图/预览（二次合成仅供参考）。bundle 调度见 `skills/bundle-orchestrator-skill/SKILL.md`。
7. **原则校验（本阶段 P0 硬拦）**：写 phase **之前**跑
   `py -3 xc/tools/common/tool-common-principle-run.py --module <module> --mode all --block-on-p0 --expect-phase clarified`
   非 0 ⇒ **禁止** mark_phase。P1/P2 只汇报。
8. **写阶段标记**：编排全部产物（`xc/xtemp/<module>/spec_*.md`、`spec_index.md`、`澄清预览.html` 等）落盘完毕、覆盖闸门与原则 P0 通过后，运行
   `py -3 xc/tools/spec-clarify/mark_phase.py --path xc/xtemp/change.yaml`
   把 `xc/xtemp/change.yaml.phase` 写为 `clarified`。这一步是 phase 跟踪机制的事实写盘，详见 AGENTS.md §3.5；脚本内部已委托 `xc/tools/tool-common-change-phase.py --set clarified`。

## 输出

- change 级身份文件 `xc/xtemp/change.yaml`（本地持久化，不入库），固化贯穿全流程的方言与来源（与现有 `change.yaml` 约定一致，下游各阶段及 skill 以 `project_profile` 为方言依据）。`0-init-env` 阶段先按 profile 锁基线（`id` / `affected_modules` 留空），本节点 update 该文件补 `id` / `affected_modules`：

```yaml
id: <module>                    # 本次活动唯一 key（活动域 1:1：活动 = module = 变更）
project_profile: <profile>      # 方言：后续 design / task / implement 等阶段定位 bundle 的唯一依据
source_doc: <doc_path_or_url>   # 原始需求来源
affected_modules:
  - name: <module>
# 其余字段（name 等）沿用现有 change.yaml 约定，本节点不在此重定义
```

- 结构化需求文档落盘到 `xc/xtemp/<module>/`，文件名以 bundle `docs[].output` 为准（形如 `spec_<template_id>.md`）；主目录另含覆盖率分母 `spec_source.md`、全局编号清单 `spec_index.md`、给策划的只读预览 **`澄清预览.html`**（总流程图 + 条目清单，自包含可双击；只读、无确认/反写，正式校验/反问/修订在 `2-spec-check`，必出）。其余过程产物统一落 `runtime/`：覆盖缺口清单、编号碎片、总流程图 `runtime/实现思路脑图.md` + `mindmap_*.png`。不再产出「前后端交付流程图」。
- 返回结果必须包含：
  1. `change.yaml` 路径及其中确认的 `project_profile`
  2. 输出目录路径
  3. 原文切分 `spec_source.md`（L0 段落数 / REQ 编号区间）与覆盖缺口清单 `runtime/spec_coverage_gap.md`（缺口数，应为 0）
  4. 总流程图 `runtime/实现思路脑图.md` 与给策划的只读预览 `澄清预览.html` 绝对路径（提示用浏览器打开）
  5. 本次实际生成的模板列表
  6. 因依赖自动补齐的模板列表
  7. 执行方式说明（子 Agent 并行执行 / 主 Agent 串行退化）

## 约束

- 生成需求文档即结束：本节点不做校验、不输出校验报告、不修订已落盘的 spec（校验与修订交由 `2-spec-check`）。
- 模板是唯一输出结构来源，不得自行新增或修改结构。
- 必须先清理输出目录旧 `spec_*.md` 结果文件，再开始生成（全清重跑）。
- 需求原文卫生：只写业务规则；`check_source_hygiene.py` 非 0 不得进入 split。
