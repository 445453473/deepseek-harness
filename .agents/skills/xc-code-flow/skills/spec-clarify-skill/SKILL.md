---
name: spec-clarify
description: 从需求文档中按 profile 的 req bundle.yaml 提取结构化需求，输出标准化结果文件。支持 --templates 子集提取与依赖自动补齐。

---

> DSH：本文件是编排正文，不是独立 skill。禁止再 `skill` 加载 OpenCode 旧名。由对应 `commands/*.md` 确认参数后 `read` 本文件。脚本 cwd = 本技能 `resourceBase.path`。派发用 DSH `subagent` / `subagent_fork`。

# spec-clarify

req 阶段技能（由 `1-spec-clarify` 命令调用）。从需求文档（本地 Markdown / Word / 飞书文档）中按领域规范模板提取结构化需求，输出多份标准化 Markdown 文件，为后续开发阶段提供统一输入。生成需求文档即结束。

## 1. 定位与边界

- **职责**：把非结构化需求文档按 `xc/knowledge/template/<profile>/spec-clarify/bundle.yaml` 的模板提取为结构化文档集合；按运行环境决定子 Agent 并行或主 Agent 串行；生成即结束（校验与修订由 `2-spec-check` 负责）。
- **不职责**：不改模板结构（输出结构只来自 `publish_template`）；不把提取中间结果直接当最终文件落盘；不消费裁决补丁、不做 scoped 回填（修订落位在 `2-spec-check`）。
- **核心机制**：双模板（`extract_template` 提取 / `publish_template` 落盘）+ 三阶段（split → enumerate → cross-ref，详见第 4 节）+ 覆盖闭环（**机械 L0 切片**做分母骨架，再逐段切 REQ；覆盖脚本查硬缺口 + 软告警）。
- **委托**：bundle 通用解析与调度统一委托 `skills/bundle-orchestrator-skill/SKILL.md`；bundle 允许 YAML 注释。
- **路径纪律**：注入子 Agent 的路径一律 **仓库相对正斜杠**（如 `xc/xtemp/<module>/…`），禁止 `E:\…` 反斜杠绝对路径。

## 2. 输入与输出

**输入**：需求文档（本地 Markdown / Word 路径，或飞书 URL，飞书委托 `skills/xc-feishu-reader-skill/SKILL.md`）｜ Req Bundle `xc/knowledge/template/<profile>/spec-clarify/bundle.yaml`｜ 通用调度 `skills/bundle-orchestrator-skill/SKILL.md`。

**输出**（落盘到 `xc/xtemp/<module>/`）：

| 产物 | 文件（bundle 字段） | 说明 |
| --- | --- | --- |
| 原文切分（分母） | `spec_source.md`（`source_artifact`） | L0 段落清单 + L1 `REQ-xxx` |
| 全局编号清单 | `spec_index.md`（`registry_artifact`） | 第二遍唯一编号来源 |
| 覆盖缺口清单 | `runtime/spec_coverage_gap.md` | 硬缺口（差集）；正常应为空 |
| 覆盖软告警 | `runtime/spec_coverage_soft_warn.md` | 多类重复认领 / 摘录过短等（**不阻断**，须人复核） |
| L0 机械切片 | `runtime/l0_skeleton.md` + `runtime/source_slices/S-*.md` | `extract_l0_slices.py` 产出；split/cross-ref 硬输入 |
| 结构化需求文档 | `docs[].output`（通常 `spec_<template_id>.md`） | 各类最终结果 |
| 总流程图（实现思路脑图） | `runtime/实现思路脑图.md` + `mindmap_*.png` | **收尾必出**；**二次合成仅供参考，以 `spec_*.md` / `spec_index.md` 为准** |
| 澄清只读预览页 | `澄清预览.html` | **收尾必出**；只读，正式校验在 `2-spec-check` |

> 过程产物统一落 `runtime/`。主目录只留交付物：`spec_source.md`、`spec_index.md`、各类 `spec_*.md`、`澄清预览.html`，以及 spec-check 产物。

**调用口径**：`1-spec-clarify --profile <profile> --input <doc_or_url> --module <module> [--templates <...>] [--lane server|client|both]`；参数组合 / 依赖补齐遵循 `skills/bundle-orchestrator-skill/SKILL.md`。

**`--lane` 选模板范围（通用规则；具体哪个模板算哪端只在 bundle 里维护）**：

| 步骤 | 规则 |
| --- | --- |
| ① 读分类 | 按各 `docs[].lane`（该 profile 自行声明，可选）分组；**未声明 `lane` 的 doc 视为 `both`（两端共用，始终入选）** |
| ② 过滤 | 传了 `--lane server\|client` 时，候选集 = `lane==both` ∪ `lane==该值`；不传或 `--lane both` = 全量，与不加过滤的现状一致 |
| ③ 与 `--templates` 求交 | 两者都传时取交集；`--templates` 点名的模板不在 `--lane` 候选集里时先问用户，不擅自丢弃 |
| ④ 兼容现状 | 该 profile 的 `docs[]` 若全部未声明 `lane`（如 game-mahjong 现状：全部模板都是双端共用的玩法规则），`--lane` 不产生过滤效果——**不影响当前默认全量提取行为** |

某模板具体算 server / client / both（如 activity 域的 UI/埋点类多偏 client，规则/结算类多偏 server），**只在该 profile 的 `spec-clarify/bundle.yaml` 的 `docs[].lane` 里维护，本 SKILL 不列举**——未来要分端的 profile 自行按需补该字段，不影响已在跑的 profile。

**返回结果必须含**：输出目录；`spec_source.md`；`spec_index.md`；`spec_coverage_gap.md`（缺口数，应 0）；`实现思路脑图.md`（已合成）；`澄清预览.html`（已合成）；实际生成模板列表；自动补齐依赖列表；执行方式（并行 / 串行退化）。

## 3. 执行流程

不允许跳步；通用 phase 调度 / 依赖补齐遵循 `skills/bundle-orchestrator-skill/SKILL.md`。主 Agent 负责确认输入、预处理、解析 bundle、按 phase 调度、汇总；子 Agent（`extractor` 角色）独立提取单个模板并落盘。

| Step | 动作 | 关键约束 |
| --- | --- | --- |
| 1 | 确认输入：需求文档、`--module` 输出目录、可选 `--profile`/`--templates` | 输出目录固定 `xc/xtemp/<module>/` |
| 2 | 校验 profile：能解析到 `xc/knowledge/template/<profile>/spec-clarify/bundle.yaml` | 解析不到则中止提示，不擅自回退 |
| 3 | 预处理：清旧 `spec_*.md`、读需求文档、**原文卫生检查** | 见下「预处理」；卫生失败则中止 |
| 4 | 加载 bundle：解析、选模板、补依赖、算 phase 顺序 | 双模板 `extract_template`/`publish_template` |
| 5 | 三阶段提取：split → enumerate → cross-ref | 见第 4 节；每完成一个输出 `✅ <文件名> (n/total)` |
| 6 | 收尾：合成总流程图 `实现思路脑图.md`，再生成只读预览 `澄清预览.html` | 见第 4 节「收尾」；总流程图 + 预览页均必出，不可跳 |
| 7 | 完成：汇总返回（见第 2 节返回结果） | — |

**预处理（全清重跑）**：清理输出目录旧 `spec_*.md`（`spec_source.md`/`spec_index.md` 及 **bundle 声明的各类** `spec_*.md`；类数以 profile `spec-clarify/bundle.yaml` 为准，禁止写死 7/8）、旧 `澄清预览.html`，以及整个 `runtime/` 子目录（含旧 `spec_index.*.md` / `spec_coverage_gap.md` / 历史遗留的 `实现思路脑图.md` / `前后端交付流程图.md` / `mindmap_*.png` / `delivery_*.png` / `*.mmd` 等），保留非结果文件；`runtime/` 不存在则创建；本地 Markdown / Word 直接读（Word 自动转 MD），飞书 URL 委托 `skills/xc-feishu-reader-skill/SKILL.md` 拉取。

**原文卫生（硬拦 · 切 L0 前）**：需求原文**只写业务规则**。禁止流水线产物编号（`CFG-018` / `FAN-` / `BASE-` / `SRC-…` 等）和线上/协议字段名（`` `cha_jiao_type` `` 这类 snake_case）。编号由本节点起，JSON 字段名留给 `3-design-arch` 冻结。检查：

`py -3 xc/tools/spec-clarify/check_source_hygiene.py --input <需求.md或目录>`

非 0 **中止**，不切 L0。`extract_l0_slices.py` 会再拦一次。命中则改原文后再跑，禁止把产物编号/线上字段名带进 split。

## 4. 三阶段执行（split → 两遍法）

按 `execution_plan` 三阶段调度，每 phase 带 `output_kind`（`full`/`registry`）与 `registry`，由 `skills/bundle-orchestrator-skill/SKILL.md` 透传。子任务统一用 `extractor` 角色（`agents/xc_extractor.md`，通用纪律见该文件，本节只述编排）。

**默认必须派子 Agent，主 Agent 不得自己逐类包办**（用 `task` 工具，遵循 `skills/bundle-orchestrator-skill/SKILL.md` 5.1/5.2）：

- `enumerate` / `cross-ref` 是 `parallel` phase —— **同消息并发 N 个** `task`（N = docs 数），禁止主 Agent 逐类串行自写。
- `split`：先跑机械切片脚本，再派 extractor **按 L0 逐段**切 REQ（可一段一派或同 Agent 循环；**禁止**一次通读全文浅切）。
- **仅当环境不支持子 Agent** 才串行退化，且须显式声明原因。

**阶段闸门**：原文卫生失败 → 不切 L0；无合格 `spec_source.md` / 无 `runtime/l0_skeleton.md` → 不进 enumerate；`coverage_check.py` **硬缺口**非空 → 不进 cross-ref。软告警不阻断但必须写入返回摘要。

### 第〇遍 split（`full`）——机械 L0 + 逐段切 REQ → `spec_source.md`

1. **机械 L0（强制）**：先过原文卫生，再切段。
   `py -3 xc/tools/spec-clarify/check_source_hygiene.py --input <需求.md相对路径>`（非 0 中止）
   `py -3 xc/tools/spec-clarify/extract_l0_slices.py --input <需求.md相对路径> --out-dir xc/xtemp/<module>/runtime`
   产出 `l0_skeleton.md` + `source_slices/S-*.md`。L0 表以脚本为准，禁止 LLM 另起炉灶漏段。`extract_l0_slices` 内会对 `--input` 再跑卫生检查。
2. **逐段切 L1**：对每个 `S-xxx`，**只读**对应 `runtime/source_slices/S-xxx.md`，拆最小原子 `REQ-xxx`（或显式「无功能点」）；跨段复用写「同 REQ-0xx」不重号。每段强制 ≥1 REQ 或「无功能点」。
3. 合并为 `spec_source.md`（L0 表对齐 skeleton；L1 含锚点/摘录/所属段落）。
4. **覆盖检查 1**：跑 `coverage_check.py`（或至少核对 L0→L1）；失败阻断。
5. 冻结 REQ；只做原子化 + 编号 + 锚段，不分类。

### 第一遍 enumerate（`registry`）——起号 + 回溯来源 → `spec_index.md`

1. N 类**全并行**，各读：本类 `extract_template` + 共享 `enumerate_template` + **`spec_source.md`（硬输入）**。
   **禁止再投喂整本需求原文**（分母已在 spec_source；防中点衰减与重复解读）。
2. 各产碎片 `runtime/spec_index.<id>.md`（编号 / 实现功能 / 来源锚点或 REQ）；不填引用、不出明细。
3. 主 Agent 合并为 `spec_index.md`（按 `publish/0-编号清单.md`），校验前缀唯一、无重号。
4. **覆盖检查（强制脚本）**：
   `py -3 xc/tools/spec-clarify/coverage_check.py xc/xtemp/<module>`
   - 硬缺口 → 写 `spec_coverage_gap.md` 并**阻断**
   - 多类重复认领 / 摘录过短 → `spec_coverage_soft_warn.md`（WARN，人复核，默认不阻断）

> ⚠️ 漏列 = 两遍法破功；错归类不会被硬缺口抓住——靠检查 3 软告警 + 后续 spec-check。

### 第二遍 cross-ref（`full`）——填引用 + 明细 → `spec_*.md`

1. 派发前为每类准备切片清单：
   `py -3 …/resolve_class_slices.py --module-dir xc/xtemp/<module> --template-id <id> --write`
   → `runtime/slices/<id>.manifest.txt`（正斜杠相对路径）。
2. 各类**全并行**，各读：`spec_index.md` + 本类模板 + **manifest 内切片（及 `spec_source` 中本类相关 L1 行）**。
   **禁止再读整本需求原文**；切片缺失时仅允许退回读 `spec_source` 摘要，并在结果声明。
3. 只填明细；编号复用 `spec_index.md`，禁改号/新增；跨类引用写实号，禁占位。
4. 按 `publish_template` 落盘 `spec_<id>.md`。

> 确需补漏：回 enumerate / 必要时回 split，再重跑受影响项。

### 收尾——总流程图 → `实现思路脑图.md` → `澄清预览.html`

**二次合成仅供参考，机器与下游以 `spec_index.md` / `spec_*.md` 为准。**

**A. 总流程图 → `runtime/实现思路脑图.md`**

1. 读 `spec_index.md` + 各类（可只读 FLOW/相关节摘要），按 `publish/实现思路脑图.md` 合成 **1 张** `flowchart TD`。
2. 节点文案**只允许**引用已冻结编号（如 `FLOW-`/`OP-`/`HU-`…）或 `spec_index` 已有标题；**禁止新造未登记分支名**。
3. 源码 `runtime/mindmap_runtime.mmd` → Kroki 渲 PNG；正文嵌入图。
4. 文档开头必须含：「二次合成仅供参考，以 spec_*.md 为准」。

**B. 澄清预览 → `澄清预览.html`**

1. `py -3 …/build_clarify_preview.py xc/xtemp/<module>`
2. 只读；正式校验在 `2-spec-check`。返回相对路径即可。

## 4.5 「实现功能」书写规范（决策就绪 · 忌过粗）

`实现功能` 列是策划在 `spec_index.md` / `澄清预览.html` 里**唯一直接读到的需求描述**（各类 `spec_*.md` 已无总表）。必须写成决策就绪句，**第一遍起号时就要立得住**；明细只补结构字段，**不得把关键倍数/例外只藏在明细里**。

每条覆盖原文已有信息（有则写、无则省；**有却不写 = 过粗**）：

1. **做什么**（动词开头，禁止纯名词标签）
2. **关键取值 / 倍数 / 选项 / 默认**
3. **触发 / 条件**
4. **例外 / 边界 / 待确认**
5. **影响**（玩家可见结果或模块联动）

**写法约束**：1~3 句、分号串关键点；只写需求层。

- ✅ `杠上炮时将杠者本局已获全部杠分转给胡牌者；一炮多响时不转移`
- ✅ `开奖时从本期票池按权重随机抽 X-Y 张票；权重默认 1张90%/2张8%/3张2%；一人仅中一次，撞车重抽`
- ❌ `呼叫转移` / `开奖抽取与去重`（标签，无法拍板）

## 5. 执行单元规范

子任务**通用纪律**（只读给定输入、保留模板结构、提取 ≠ 输出模板、不写抽象 / 占位、出完整文件，及两遍法「只起号、必列全、编号冻结、来源可回溯、禁止占位编号」）由本节附 A 的 `xc_extractor` 子 Agent 角色承载，完整 Prompt 在 `agents/xc_extractor.md`；派子任务时按 `skills/bundle-orchestrator-skill/SKILL.md` 注入该角色标准 Prompt。

本 skill 只补 **req 编排层**：

1. 各遍输入边界：split = 机械 L0 + 逐段切片；enumerate = `spec_source`（禁全文）；cross-ref = `spec_index` + 类切片 manifest（禁全文）。
2. 执行方式：默认必派子 Agent；退化须显式声明。
3. 重建回路：补功能点回 split；补类条目回 enumerate。
4. 路径：子 Agent prompt 只填仓库相对正斜杠路径。

## 5.A 子 Agent 引用：xc_extractor

完整角色定义、标准 Prompt 模板、输入/输出契约、验收清单见仓库参考文档：

**[`agents/xc_extractor.md`](../../../agents/xc_extractor.md)**

派发约定（与文档同步）：

- xc-flow `DSH `subagent``，把上述文档"标准 Prompt 模板"章节全文注入 prompt 字段
- enumerate / cross-ref 同一 phase 必须同消息并发 N 个 `Agent` 调用
- split 阶段单派 1 个 `Agent`
- 失败不回退：单条失败不阻断 phase 内其他条目，回传主 Agent 决定 retry / skip

## 6. 触发与约束

- **触发**：整套提取（需求提取 / 分析需求 / 批量提取）默认全模板；子集提取（提取 UI / 算法 / 配置…）仅命中模板；`--lane` 是另一条可叠加的选择轴（见第 2 节）；语义不明先问。匹配 / 补齐 / 调度遵循 `skills/bundle-orchestrator-skill/SKILL.md`。
- **bundle**：固定 `xc/knowledge/template/<profile>/spec-clarify/bundle.yaml`，路径相对 bundle 解析，`docs[].output` 可与模板名不同。
- **覆盖闸门不可跳过**：原文卫生失败不切 L0；split 缺合格 `spec_source.md` 不进 enumerate；`spec_coverage_gap.md` 有缺口不进 cross-ref（内建覆盖自检，区别于 `2-spec-check` 的质量校验）。
- **性能**：模板数 > 5 强制并行子 Agent。
- 子任务人格统一 `agents/xc_extractor.md`；bundle 协议与调度统一遵循 `skills/bundle-orchestrator-skill/SKILL.md`。
