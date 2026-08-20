---
name: xc-code-flow
description: >
  玄武领域完整 AI 开发流水线：从需求文档到代码实现。包含 7 个阶段，
  0-init-env → 1-spec-clarify → 2-spec-check → 3-design-arch →
  4-design-detail → 5-task → 6-code-implement。支持 game-mahjong / activity-go 双 profile。
whenToUse: >
  当需要从需求文档出发完成完整的代码开发流程时使用，包括环境初始化、需求澄清、校验、
  架构设计、详细设计、任务拆解和代码实现。
user-invocable: true
---

# xc-code-flow — 玄武领域 AI 开发流水线

## 概述

本技能封装了从**需求文档到代码实现**的完整 AI 工作流，专为**玄武（xc）游戏活动领域**设计。
技能目录为自包含结构，所有依赖的脚本、知识库、模板均已内嵌。

### 管线一览

```
0-init-env      环境初始化 + 需求原始文档落盘
    ↓
1-spec-clarify  需求澄清：从非结构化文档提取结构化需求
    ↓
2-spec-check    需求校验：四维质量检查 + 反问确认
    ↓
3-design-arch   概要设计：双端公共契约 hld.md
    ↓
4-design-detail 详细设计：design_server.md / design_client.md
    ↓
5-task          任务拆解：task_server.md / task_client.md
    ↓
6-code-implement 编码实现：按 task card 写码 + 闸门校验
```

### 横切检查（非 0-6 阶段）

- **principle-check**：设计原则合规校验，各阶段写 phase 前 P0 硬拦
- **completeness-check**：落点覆盖 + 实现深度分析

## 技能目录结构

```
xc-code-flow/
├── SKILL.md                          ← 主入口
├── commands/                         ← 阶段入口（确认参数 + 闸门）；对应原 OpenCode .opencode/commands/
│                                        含 0-init-env ~ 6-code-implement + completeness-check / principle-check / xf-implement 别名
├── skills/<name>-skill/SKILL.md      ← 阶段编排正文；对应原 OpenCode .opencode/skills/<name>-skill/
├── agents/xc_<role>.md               ← 子 Agent 标准 Prompt；对应原 OpenCode .opencode/agents/
└── xc/                                ← 核心依赖（原 .xflow/xc/），技能本体与工作区数据在此解耦
    ├── tools/                        ← 技能本体：Python 工具脚本
    ├── knowledge/                    ← 技能本体：知识库（frameworks/ + template/）
    ├── AGENTS.md                     ← 项目规则
    ├── flow.yaml                     ← 流程定义
    └── workspace.root                ← 工作区根指针（相对 xc/）；下面没有 doc/xtemp/xcodeDev/xref，
                                          这四个目录随 workspace.root 指向的外部工作区走
```

与原始 OpenCode 版本（`.opencode/commands` + `.opencode/skills/<name>-skill/` + `.opencode/agents/` + `.xflow/xc/`）相比，本技能只解耦了一处：`xc/` 不内嵌 `doc/xtemp/xcodeDev/xref` 工作区数据，改用 `xc/workspace.root` 一行指针指向外部工作区（本机当前指向 `E:\deepseek\deepseek-temp`）。其余目录命名、层级与原版一致，不再额外拆出 `process/`/`standards/`/`templates/`/`references/`/`docs/` 等分类目录；相应内容已并回各自 `skills/<name>-skill/SKILL.md` 正文或指回 `xc/knowledge/` 里的权威出处。

## DSH 用法（必须先读）

本技能跑在 DeepSeek Harness 里，不是 OpenCode。

1. Web 输入 `/xc-code-flow`，或让模型调用 `skill` 加载 `xc-code-flow`。
2. `skill` 返回的 `resourceBase.path` 就是本技能根目录（本文件所在目录）。**之后所有 `pwsh` / `py -3` 的 cwd 必须是这个目录**，不要用会话的 git 仓库根。
3. 只有这一个 skill 名。禁止再 `skill` 加载 `spec-clarify-skill` 等 OpenCode 旧名——那是本技能 `skills/` 目录下的文件命名，不是可独立加载的 skill。阶段入口在 `commands/`；编排正文在 `skills/<name>-skill/SKILL.md`。进入某阶段：先 `read` 对应 `commands/*.md` 确认参数，再 `read` 对应 `skills/<name>-skill/SKILL.md` 按步骤执行。
4. 派发子代理用 DSH 的 `subagent` / `subagent_fork`，把**该阶段** `agents/xc_<role>.md` 里的标准 Prompt 全文写入任务。阶段与角色不得混用：`xc_architect.md` 仅 3；`xc_designer.md` 仅 4；`xc_implementer.md` 仅 6。写码弱模型预算数字见 `xc/knowledge/frameworks/server/game-mahjong/meta/fw-meta-global-hard-constraints.md`（`HC-I1`～`HC-I4`）。
5. 脚本同时认 `xc/`（本布局）和 `.xflow/xc/`（旧 xc-flow 布局）。工具脚本写 `xc/tools/...`。`xc/xtemp`、`xc/xcodeDev`、`xc/doc`、`xc/xref` 只是逻辑名，由 `workspace.root` 相对 `xc/` 算出实目录，技能里没有这些文件夹。先 `py -3 xc/tools/print_workspace.py`。Write 禁止写技能目录。
6. 麻将/活动代码只落工作区 `xcodeDev/`，不要写进 harness 的 `packages/`。输入、产物、对照源码都是工作区数据。

## 使用方式

在新会话中输入：

```
/xc-code-flow
```

然后从 `0-init-env` 开始，按用户意图进入下一阶段。进入某阶段时先 `read` 对应 `commands/*.md`，确认参数后再 `read` `skills/` 里的编排正文。飞书读写见 `skills/xc-feishu-reader-skill/SKILL.md` / `skills/xc-feishu-uploader-skill/SKILL.md`；提交见 `skills/git-commit-skill/SKILL.md`；bundle 调度见 `skills/bundle-orchestrator-skill/SKILL.md`。`xf-implement` 是 `6-code-implement` 的别名，见 `commands/xf-implement.md`。

## 路径约定

技能本体与工作区数据分开。工作区根写在 `xc/workspace.root`（相对 `xc/` 的路径，不要写死盘符）。四个子目录一律是 `<工作区根>/<名>`：

| 路径 | 归属 | 说明 |
|------|------|------|
| `xc/tools/` | 技能本体 | 工具脚本 |
| `xc/knowledge/` | 技能本体 | 框架知识库与阶段模板 |
| `xc/workspace.root` | 指针 | 一行相对路径，指向工作区根 |
| `<工作区>/doc/` | 工作区 | 需求 / 玩法规则输入 |
| `<工作区>/xtemp/` | 工作区 | `source_doc.md`、各阶段产物、中间过程 |
| `<工作区>/xcodeDev/` | 工作区 | 代码 clone |
| `<工作区>/xref/` | 工作区 | 线上对照源码（可选） |

逻辑名 `xc/xtemp/...`、`.xflow/xc/xcodeDev/...` 仍可写在脚本参数里，bootstrap 会按 `workspace.root` 换算。

## 工作目录约定

| 路径 | 说明 |
|------|------|
| `xc/workspace.root` | 相对 `xc/` 的工作区根；`set_xtemp.py` 写入 |
| `<工作区>/doc/<玩法或活动>/` | 原始需求；`--input` 用这里 |
| `<工作区>/xtemp/change.yaml` | 方言基线 |
| `<工作区>/xtemp/source_doc.md` | 0-init-env 落档的拼接源文档 |
| `<工作区>/xtemp/<module>/` | 各阶段产物与中间过程 |
| `<工作区>/xcodeDev/<profile>/` | 代码仓库（client/server/local-dev） |
| `<工作区>/xref/` | 线上对照 clone |
| `xc/knowledge/template/<profile>/` | 领域模板知识库（技能本体） |

## 核心规则

### 路径纪律
- 脚本 cwd = `resourceBase.path`；技能本体相对路径用正斜杠，以 `xc/` 为前缀
- 工作区子目录相对 `workspace.root` 计算：`doc` / `xtemp` / `xcodeDev` / `xref`，不要写死绝对盘符
- 本机指定工作区根：`py -3 xc/tools/set_xtemp.py <path>`。脚本写入相对 `xc/` 的 `workspace.root`，并删掉技能里残留的这四个目录

### 阶段闸门
- 每个阶段写 phase 前必须通过前置阶段校验
- `principle-check` 在写 phase 前 P0 硬拦

### 并行约束
- 同阶段内可并行：独立模板/卡片可并行处理
- 波次间必须串行：依赖未满足的波次不能提前执行
- 文件互斥：同文件修改必须在同一波次串行

## 子 Agent 角色

| 角色 | 用途 | 定义文件 |
|------|------|----------|
| extractor | 需求提取，按模板拆解需求 | `agents/xc_extractor.md` |
| reviewer | 需求校验，四维质量检查 | `agents/xc_reviewer.md` |
| architect | 概要设计，产 hld.md（仅 3；禁止用于 4/5/6） | `agents/xc_architect.md` |
| designer | 详细设计，产 `design_server.md` / `M-*.md`（仅 4） | `agents/xc_designer.md` |
| implementer | 代码实现，按 Task Card 写码 | `agents/xc_implementer.md` |

## 知识库

| 目录 | 内容 |
|------|------|
| `xc/knowledge/frameworks/` | 按端拆的领域框架知识库（编码规范、领域短卡、参考材料均在此） |
| `xc/knowledge/template/<profile>/` | 各阶段模板、项目骨架与产物模板 |

## 外部工具

以下 Python 工具脚本位于 `xc/tools/` 中，可通过 `pwsh` 工具调用：

- `init_xcodedev.py` — 环境初始化
- `set_xtemp.py` — 写入 `xc/workspace.root`（相对 `xc/`），子目录按根推算
- `print_workspace.py` — 打印工作区 `doc` / `xtemp` / `xcodeDev` / `xref` 实路径
- `spec-clarify/coverage_check.py` — 需求覆盖检查
- `feishu/feishu_read.js` / `feishu_upload.js` — 飞书读写
- `tool-*-*.py` — 各阶段工具脚本
- `tool-common-*.py` — 横切工具

## 约束

1. 不依赖原始项目路径（`E:\work_server_xflow\...`）
2. 现有 `xc/tools/` 脚本保持原位；路径解析已同时支持 DSH `xc/` 与旧 `.xflow/xc/`
3. 知识库模板引用 `xc/knowledge/template/<profile>/` 下的现有文件
4. 输入 / 产物 / clone / 对照源都是工作区数据。本机用 `set_xtemp.py <workspace>` 写 `xc/workspace.root`；技能里不建 `doc` / `xtemp` / `xcodeDev` / `xref`
