# AGENTS.md — xc-code-flow 项目 AI 行为约定

本文件约束 AI Agent 在本技能内工作的行为规范。优先级高于本技能内一切 phase / workflow / 子 Agent 的本地约定。

**DSH 布局（当前）**：本文件位于技能目录的 `xc/AGENTS.md`。唯一可 `skill` 加载的名字是 `xc-code-flow`。阶段入口在技能根 `commands/`，编排正文在 `skills/<name>-skill/SKILL.md`，子 Agent Prompt 在 `agents/`，弱模型预算数字见 `xc/knowledge/frameworks/server/game-mahjong/meta/fw-meta-global-hard-constraints.md`（`HC-I*`），脚本与知识库在 `xc/tools/` 与 `xc/knowledge/`。工作区 `doc/` `xtemp/` `xcodeDev/` `xref/` 由 `xc/workspace.root` 指向，不在技能目录里。派发用 DSH `subagent` / `subagent_fork`。禁止再 `skill` 加载 OpenCode 旧名。

## 1. 项目定位

本仓库是 **玄武（xc）游戏活动领域 Cursor Skills 集合**，承载从需求提取到代码实现的 AI 工作流。流程节点链：

```
0-init-env → 1-spec-clarify → 2-spec-check → 3-design-arch → 4-design-detail → 5-task → 6-code-implement
（环境）     （需求澄清）      （需求校验）     （技术架构）      （详细设计）       （任务）   （编码）
```

- **skill/bundle 已落地**：`1-spec-clarify` / `2-spec-check` / `3-design-arch` / `4-design-detail` / `5-task` / `6-code-implement`（及工具型 skill；`xf-implement` 为 6 的别名）。
- **横切能力（非 0～6 节点）**：放在 `knowledge/template/<profile>/common/`，当前为 `principle-check`（原则合规；独立命令 + 1–6 写 phase 前 P0 硬拦）与 `completeness-check`（落点覆盖 + 实现深度；不对照线上代码）。均不改 G1–G10。禁止与 `spec-clarify/` 等阶段目录平级。
- **仍未建档 / 待补充**：`7-test-verify`、`8-baseline-freeze`、客户端代码生成规则（`--lane client` 与 `bundle.client.yaml` **只保留入口**）、`testcase`。引用时必须标明「未落地 / 待补充」，禁止假装执行。

## 2. 目录约定

```
<skill>/                         # resourceBase.path；唯一 SKILL.md 在此
  ├── SKILL.md
  ├── commands/                    # 0-init-env + 1~6 + xf-implement + 横切入口
  ├── skills/<name>-skill/SKILL.md # 阶段编排正文
  ├── agents/                     # 子 Agent 标准 Prompt（xc_<role>.md）
  └── xc/
      ├── knowledge/             # 框架知识库与阶段模板
      ├── tools/                 # 闸门与脚手架
      ├── AGENTS.md              # 本文件
      ├── flow.yaml
      └── workspace.root         # 相对 xc/；doc/xtemp/xcodeDev/xref 都在工作区
```

工作区（`workspace.root` 指向的目录）含 `doc/` `xtemp/` `xcodeDev/` `xref/`。`xtemp/change.yaml` 与 `xtemp/<module>/` 的产物约定与旧 `.xflow/xc/xtemp/` 相同，只是实目录外置。

> 阶段入口在 `commands/`，编排正文在 `skills/`，子 Agent Prompt 在 `agents/`，脚本与知识库在本目录 `xc/`。

## 3. 关键路径规则

### 3.1 飞书文档默认下载到工作区 `doc/`

**所有飞书文档默认下载到工作区 `doc/` 下**（`xc/workspace.root` 解析出的目录），不得写进技能目录、仓库根或散落其他位置：

- 按 `skills/xc-feishu-reader-skill/SKILL.md` 读取飞书时，`--out` 默认路径为工作区 **`doc/<feishu-doc-name>.md`**（脚本：`node xc/tools/feishu/feishu_read.js`）
- 文件名优先使用飞书文档原始标题（去除 `/`、`\` 等非法字符）；如有冲突追加 `-<序号>`
- 子 Agent / 脚本临时产物（如 `doc/_feishu_output.md`）允许存在，但运行结束应清理
- 完整目录下载（如多 sheet 表格）按 `doc/<doc-name>/<tab-name>.md` 组织子目录

### 3.2 工作目录（统一工作区 `xtemp/`）

**所有 xtemp 相关路径统一落在工作区 `xtemp/` 下**（逻辑名仍可写 `xc/xtemp/...`，脚本按 `workspace.root` 换算）。禁止在技能目录创建 `xtemp/`。先 `py -3 xc/tools/print_workspace.py` 看实路径。Write 工具必须写打印出来的工作区路径，不要写 `xc/xtemp/...` 相对技能 cwd。

| 路径 | 性质 | 用途 | 写盘节点 |
|---|---|---|---|
| `<工作区>/xtemp/change.yaml` / `source_doc.md` | gitignored,本地持久化 | **change 级产物**:方言基线 + 需求源文档 | `0-init-env` 落基线,`1-spec-clarify` 回填 id/affected_modules |
| `<工作区>/xtemp/<module>/` | gitignored,volatile | **per-module 产物**:需求拆解 / 校验 / 架构 / 详细设计 / 任务 / 配置 excel | 1~6 各自落 |

**per-module 主目录（`<工作区>/xtemp/<module>/`）**保留下游节点直接消费的最终交付物：
- 1-spec-clarify 输出：`spec_source.md` / `spec_index.md` / **按 profile bundle 的需求类** `spec_*.md`（`game-mahjong` = 7 类 `CFG/BASE/FLOW/OP/FAN/HU/SETTLE`；`activity-go` = 8 类，含 `spec_track`）/ `澄清预览.html`
- 2-spec-check 输出：`spec_check_report.md`（四维校验 + 反问裁决；不再产确认单）；用户拍板「需改」时**本节点直接修订** `spec_*.md` / `spec_index.md`（不再产 `spec_decisions.yaml`、不回 1）
- 3-design-arch 输出：以 profile `design-arch/bundle.yaml` 为准（通常 `hld.md`；可选 excel / proto / runtime 中间件）。skill 只做通用编排；**不产**技术架构报告。单端实现留给 `4-design-detail`
- 4-design-detail 输出：`design_server.md` / `design_client.md`
- 5-task 输出：`task_server.md` / `task_client.md`（排期唯一权威；零件卡 + 焊装卡；麻将服务端见 `task/rules/server/tpl-tk-rule-01-server-hard-constraints.md`）+ 兼容索引壳 `task.md`；有跨端依赖时另产 `integration.md`
- 6-code-implement 输出（`skills/code-implement-skill/SKILL.md`，仅逻辑服）：回写 `task_server.md`（或兼容 `task.md`）勾选；过程物 `runtime/tasks/server/` / `runtime/gates/server/` / `runtime/implement_report.md`；代码落 bundle `lanes.server.code_root`（`game-mahjong` = 工作区 `xcodeDev/game-mahjong/server/Logic/mahjong_server`）

**`<工作区>/xtemp/<module>/runtime/` 子目录**收纳 1-spec-clarify 阶段的过程产物：
- 过程产物：`runtime/spec_index.<template_id>.md`（碎片，可清理）/ `runtime/spec_coverage_gap.md`
- 总流程图：`runtime/实现思路脑图.md` + `mindmap_*.png`（`1-spec-clarify` 收尾必出，嵌入 `澄清预览.html`）。历史遗留的 `前后端交付流程图.md` / `delivery_*.png` 已停用，重跑时清理。

- 工作区 `xtemp/` 整目录 gitignore，change 级与 per-module 产物均不入库
- 与 `flow.yaml` 的 `workspace.rootDir`（逻辑名 `xtemp/`）对齐
- 技能目录与仓库根的 `xtemp/` 已废弃；若本地仍残留，可安全删除，勿再写入

### 3.3 模板引用 `xc/knowledge/template/`

- 所有 profile 模板路径以 `xc/knowledge/template/<profile>/<category>/bundle.yaml` 形式引用。`bundle.yaml` 里仍可写 `.xflow/xc/...` 逻辑名，闸门 runner / bootstrap 会换算到本布局。
- **阶段包**（`spec-clarify` … `code-implement`）与 **横切包**（`common/<name>`，如 `common/principle-check` / `common/completeness-check`）分开；`common/` **不是**流程阶段
- 目录名 `template` **不带**任何不可见字符

### 3.4 阶段入口与编排正文

- 阶段入口：技能根 `commands/<N>-<stage>.md`（横切为 `commands/principle-check.md` 等）
- 编排正文：`skills/<name>-skill/SKILL.md`。进入阶段后先读 phase，再读对应 workflow，禁止再 `skill` 加载 OpenCode 旧名
- 脚本：`xc/tools/<stage>/...` 或 `xc/tools/spec-clarify/` / `xc/tools/feishu/`

### 3.5 阶段跟踪（工作区 `xtemp/change.yaml.phase`）

为避免跳阶段执行（如跳过 2-spec-check 直接跑 3-design-arch），用工作区 `xtemp/change.yaml` 顶层字段 `phase` 单一事实源追踪阶段进度。阶段链：

`clarified → checked → architected → detailed → tasked → implemented`

| 字段值 | 含义 | 写盘点 | 校验点 |
|---|---|---|---|
| `clarified` | 1-spec-clarify 已产出 `spec_*.md`、`spec_index.md`、`澄清预览.html` 等 | `py -3 xc/tools/spec-clarify/mark_phase.py --path xc/xtemp/change.yaml`（编排跑完后执行） | — |
| `checked` | 2-spec-check 已完成四维校验 + 对不合理项反问用户；拍板需改时已直接修订 spec（软模式，永不阻断） | `py -3 xc/tools/spec-check/mark_phase.py --path xc/xtemp/change.yaml`（编排跑完后执行） | `py -3 xc/tools/tool-common-check-phase.py checked`（3-design-arch Step 1 闸门预检） |
| `architected` | 3-design-arch 已产出 bundle `main_artifact`（通常 `hld.md`）且校验通过；附加产物以该 profile bundle 为准 | `py -3 xc/tools/design-arch/tool-da-mark-phase.py --path xc/xtemp/change.yaml`（编排跑完后执行） | `py -3 xc/tools/tool-common-check-phase.py architected`（4-design-detail Step 1 闸门预检） |
| `detailed` | 4-design-detail 已产出 `design_server.md`（及可选 client） | `py -3 xc/tools/design-detail/tool-dd-mark-phase.py --path xc/xtemp/change.yaml` | `py -3 xc/tools/tool-common-check-phase.py detailed`（5-task Step 1） |
| `tasked` | 5-task 已产出 `task_server.md`（及可选 `task_client.md` / `integration.md`；麻将须含焊装卡；`task.md` 为索引壳） | `py -3 xc/tools/task/tool-tk-mark-phase.py --path xc/xtemp/change.yaml` | `py -3 xc/tools/tool-common-check-phase.py tasked`（6-code-implement Step 1） |
| `implemented` | 6-code-implement（逻辑写码）约定范围内任务全部完成且验证通过 | `py -3 xc/tools/code-implement/tool-ci-mark-phase.py --path xc/xtemp/change.yaml` | — |

**硬阻断规则**：

- `3-design-arch --module <module>` 第一步必须先跑 `py -3 xc/tools/tool-common-check-phase.py checked`（脚本读工作区 `xtemp/change.yaml.phase` 与 `checked` 比对），**退出码非 0 则阻断后续、不调编排、不生成任何产物**。
- `4-design-detail` / `5-task` / `6-code-implement` 同理，分别预检 `architected` / `detailed` / `tasked`；且须先通过命令内「skill/bundle 落地可用性检查」，否则明确退出、禁止假装执行。
- `checked` 缺失的最常见原因：`phase == "clarified"`（即 1 跑完、2 没跑），按命令文档 Step 1 提示先跑 `2-spec-check --module <module>`（其收尾会写 `phase=checked`）。

**逆写**：phase 是单一字段，写盘覆盖即可。逆序重跑（如跑过 2 又想重跑 1）只需重跑对应阶段的 `mark_phase.py`，不会自动回退下游 phase，需要手工再跑下游 `mark_phase.py` 才能恢复。`mark_phase` 会给模块产物打戳（`<module>/runtime/artifact_stamps.json`）；下游阶段 Step 1 在 `check_phase` 之后跑 `tool-common-check-artifact-freshness.py`，上游文件比戳新则 **WARN、exit 0、不回退 phase**。无戳则跳过。

**2 直接修订（拍板落位）**：2-spec-check 反问里用户拍板「需改 / 另定」时，由 **2 的主 Agent 当场改**对应 `spec_*.md` / `spec_index.md`（主干变化可重渲 `澄清预览.html`），并写 `phase=checked`。**不再**产 `spec_decisions.yaml`、**不再**回 `1-spec-clarify --apply-decisions`。首轮提取仍只由 1 负责；拍板后的修订写者是 2。

**底层实现**（避免脚本三份重复）：

- 写盘实现：`xc/tools/tool-common-change-phase.py --set <value>`（regex 解析 `phase:\s*(\S+)`，无 PyYAML 依赖；写盘前自动备份到 `<change.yaml.bak.<ts>>`）。
- 预检实现：`xc/tools/tool-common-check-phase.py <expected>`（透传 `--check <expected>` 给 `xc/tools/tool-common-change-phase.py`，返回 0 = 通过、2 = 阻断）。
- **解释器（强制）**：所有工具脚本一律用 `py -3 …` 调用；**禁止**裸 `python` / `python3` / 依赖 `sys.executable` 当跨脚本解释器。Windows 上 PATH 的 `python` 常为 2.7。便捷入口：`xc/tools/py3.cmd <script> …`。闸门入口（`check_phase.py` / `change_phase.py`）在误用 python2 时会自动转调 `py -3`。
- **Windows 终端编码**：处理 `template/` 下中文文件名时建议 `chcp 65001`（或系统开启 UTF-8）；批处理优先用 `py -3` + `pathlib`，避免 PowerShell 默认代码页下按文件名字符串匹配失败。
- 阶段封装：各阶段 `mark_phase.py` 仅为 `xc/tools/tool-common-change-phase.py` 的转调，便于在 phase 文档中引用、不重复 YAML 解析逻辑。
- **3～6 维护入口（麻将 · meta 模块，增规则改 meta 不必改本段细则）**：硬约束 [fw-meta-global-hard-constraints.md](knowledge/frameworks/server/game-mahjong/meta/fw-meta-global-hard-constraints.md)；规则分类 [fw-meta-rule-class-map.md](knowledge/frameworks/server/game-mahjong/meta/fw-meta-rule-class-map.md)；**一类规则 vs 探针** [fw-meta-rule-layering.md](knowledge/frameworks/server/game-mahjong/meta/fw-meta-rule-layering.md)（HC-G5）；改动传播 [fw-meta-change-propagation.md](knowledge/frameworks/server/game-mahjong/meta/fw-meta-change-propagation.md)。索引总表 [meta/README.md](knowledge/frameworks/server/game-mahjong/meta/README.md)。

### 3.6 命名约定（module 名 = 活动key，小驼峰）

**知识库 / 模板 / tools / 闸门脚本资产命名**（层码前缀、`@xc.asset` 文件头、迁移波次）：见 [knowledge/frameworks/server/game-mahjong/meta/fw-meta-asset-naming.md](knowledge/frameworks/server/game-mahjong/meta/fw-meta-asset-naming.md) 与 [fw-meta-asset-naming-rename-map.md](knowledge/frameworks/server/game-mahjong/meta/fw-meta-asset-naming-rename-map.md)。**冻结不改名**：全部 `commands/**` 与 `skills/**`、各 stage `bundle.yaml`、`0/1/2` template 与产物、概要设计产物名 `hld.md`。

**单一事实源**：本次活动的业务唯一标识只在 `1-spec-clarify` 时随 `--module` 确定一次（写入工作区 `xtemp/change.yaml.id`），module 名、活动key、工作区 `xtemp/<module>/` 目录名、`hld.md` §1 活动key 全部是**同一个字符串**，所有派生命名都由它推导，不另造。

- **格式：小驼峰（camelCase）**，剥离渠道前缀与场景后缀，只保留业务主体。
- **需 PascalCase 处由首字母大写派生**（记 `{ActivityKey}` = 活动key 首字母大写）：
  - proto message：`{ActivityKey}QueryRequest` / `{ActivityKey}<Verb>Response`
  - cmd 常量：`kRequestId{ActivityKey}<Verb>`
  - excel 表名：`{ActivityKey}.xlsx`
  - Go / TS 生成类型沿工具链派生，均大驼峰
- **直接用小驼峰活动key 处**：配置 key、proto 字段名（camelCase）。
- 代码/协议里出现的大驼峰绝大多数是**派生形态**（message / cmd / 生成类型），不是活动key 本身；活动key 事实源恒为小驼峰。

### 3.8 `tools/` 与 `template/<profile>/` 职责边界（强制）

**背景**：`3-design-arch` ~ `6-code-implement` 的 `tools/<stage>/tool-*.py` 曾经混入过游戏专属硬编码（模块清单、系列默认值、正则模板），导致换游戏/换 profile 时无法复用。以下规则用来收敛并防止再退化：

- **硬性约束**：`xc/tools/**/*.py`（`common/` 除外）禁止出现任何游戏/活动专属字面量——具体游戏模块名清单、系列默认值（如写死 `series="hzmj"`）、正则化的业务判断、路径布局假设。只允许：参数解析、profile 路径解析（`bootstrap.profile_scripts_dir` / `template_dir`）、`bundle.yaml` 声明式配置的读取与转发、subprocess 调度。
- **命名映射约定（强制）**：`tools/<stage>/tool-<prefix>-<name>.py`（通用 launcher）与 `knowledge/template/<profile>/<stage>/scripts/tpl-<prefix>-script-<name>.py`（领域实现）一一对应，文件名去掉 `tool-`/`tpl-…-script-` 前缀后主体必须相同，方便机器核对。
  - **例外**：`code-implement` 的 `gate-g<N>-*.py`（G1–G10）沿用既有命名，不套用 `tpl-*-script-*` 前缀——它们本身就在 profile `scripts/` 目录内，属于专用层；`tools/` 侧若需要独立通用入口（如 G9 终检），文件名用 `tool-<prefix>-check-<name>.py` 直接转发到对应 `gate-*.py`（参考 `tool-ci-check-final-coverage.py` → `gate-g9-final-feature-coverage.py`）。
- **mark_phase 统一规则**：所有 `tool-*-mark-phase.py` 只能通过各 stage `bundle.yaml.validation.tools`（`entry`/`args`/`when`，`args` 用 `<key>`/`<key?>` 占位符）驱动闸门，经共享 `tools/common/tool-common-bundle-gate-runner.py` 执行；禁止在 `mark_phase.py` 里硬编码具体检查脚本路径或默认 `code_root`/`series`/`game`。允许提供 `--skip-*-check` 逃生舱（默认关闭，仅用于分批中间态），但正常路径必须过闸门才能写 phase。
- **专用层数据例外**：已经位于 `knowledge/template/<profile>/<stage>/` 下的业务数据/白名单（如 `gate-g2-forbidden-paths.py` 的 `EXISTING_SERIES_COMMON_READONLY`、`design-arch/series_id_presets.yaml`）本身位置正确，不算"硬编码在 tools/ 里"，不需要再搬迁。
- **新增 profile checklist**：新增/修改 `tools/` 脚本时，若发现需要写"业务判断"，必须新增/修改对应的 `tpl-*.py`（或数据 YAML）而不是直接写进 `tools/`；提交前建议手动跑一次 `py -3 xc/tools/tool-common-check-profile-boundary.py` 自检（`LEAK` 阻断，`SUSPECT_FULL_IMPL` 仅提示人工 review）。本脚本当前**不接入**任何 phase 的硬闸门流程，属于开发期自检工具。

## 4. 编排触发规则

Agent 在以下场景必须 `read` 对应文件（不可绕过；禁止再 `skill` 加载旧名）：

| 触发场景 | 必须阅读 |
|----------|----------|
| 用户提供飞书 URL 要读内容 | `skills/xc-feishu-reader-skill/SKILL.md` |
| 用户说「读飞书/抓飞书/下载飞书」 | `skills/xc-feishu-reader-skill/SKILL.md` |
| 本地 .md 生成后要分享到飞书 | `skills/xc-feishu-uploader-skill/SKILL.md` |
| 用户要求生成/提交 commit | `skills/git-commit-skill/SKILL.md` |
| 节点 `1-spec-clarify` 执行 | `commands/1-spec-clarify.md` → `skills/spec-clarify-skill/SKILL.md` |
| 节点 `2-spec-check` 执行 | `commands/2-spec-check.md` → `skills/spec-check-skill/SKILL.md` |
| 节点 `3-design-arch` 执行 | `commands/3-design-arch.md` → `skills/design-arch-skill/SKILL.md` |
| 节点 `4-design-detail` 执行 | `commands/4-design-detail.md` → `skills/design-detail-skill/SKILL.md` |
| 节点 `5-task` 执行 | `commands/5-task.md` → `skills/task-skill/SKILL.md` |
| 节点 `6-code-implement` / `xf-implement` 执行 | `commands/6-code-implement.md` → `skills/code-implement-skill/SKILL.md` |
| 用户说「原则校验 / principle-check」 | `commands/principle-check.md` → `skills/principle-check-skill/SKILL.md` |
| 用户说「完整度分析 / completeness-check」 | `commands/completeness-check.md` → `skills/completeness-check-skill/SKILL.md` |
| bundle.yaml 调度 | `skills/bundle-orchestrator-skill/SKILL.md` |

## 5. AI 行为准则

1. **不得臆造**：参数、文件路径、模板结构未确认时必须先向用户询问，禁止猜测。
2. **不得跳过闸门**：覆盖闸门 / 完整性检查未通过时不进入下一阶段。
3. **不得静默退化**：主 Agent 串行替代子 Agent 并行执行时，必须在输出显式说明退化原因。
4. **不得伪造未落地节点**：`testcase` 等仍未建档节点禁止假装存在；已落地节点按对应 `skills/` 执行。麻将写码不回退 `game-logic-generator` 目录作入口，靠焊装验收 + domain_cards + G1/G2/G3。
5. **路径引用严格匹配**：禁止出现带 U+200C（ZWNJ）等不可见字符的目录名。
6. **变更需提交**：所有代码/文档改动按 `skills/git-commit-skill/SKILL.md` 提交，遵循 Conventional Commits 规范（中文描述，type 关键词英文）。
7. **大文件不入库**：超过 1MB 的图片/二进制资源统一上传 OSS 或 LFS，不直接入库。
8. **需求原文只写业务规则**：禁止把流水线产物编号（`CFG-018` / `FAN-` / `SRC-…`）或线上/协议字段名写进策划需求文档；编号由 `1-spec-clarify` 起，字段名由 `3-design-arch` 冻结。检查 `xc/tools/spec-clarify/check_source_hygiene.py`。

## 6. DSH 加载约定

本技能跑在 DeepSeek Harness：用户输入 `/xc-code-flow` 或模型调用 `skill`（`name: xc-code-flow`）。只有这一份 `SKILL.md` 会被注入。阶段入口在 `commands/`，编排在 `skills/`。

### 6.1 目录结构

见 §2。脚本 cwd 必须是技能根（`SKILL.md` 所在目录）。

### 6.2 编排与子 Agent 清单

| 类别 | 文件 |
|---|---|
| 流程编排 | `skills/spec-clarify-skill/` / `spec-check-skill/` / `design-arch-skill/` / `design-detail-skill/` / `task-skill/` / `code-implement-skill/`（均 `SKILL.md`） |
| 横切校验 | `skills/principle-check-skill/SKILL.md`、`skills/completeness-check-skill/SKILL.md` |
| 通用调度 | `skills/bundle-orchestrator-skill/SKILL.md` |
| 工具 | `skills/xc-feishu-reader-skill/` / `xc-feishu-uploader-skill/` / `git-commit-skill/`（均 `SKILL.md`） |

| 子 Agent | Prompt | 调用约定 |
|---|---|---|
| extractor | `agents/xc_extractor.md` | `skills/spec-clarify-skill/SKILL.md` §5.A |
| reviewer | `agents/xc_reviewer.md` | `skills/spec-check-skill/SKILL.md` §5.A |
| architect | `agents/xc_architect.md` | `skills/design-arch-skill/SKILL.md` 派发节（**仅 3**） |
| designer | `agents/xc_designer.md` | `skills/design-detail-skill/SKILL.md` §5.2（**仅 4**；禁止 architect） |
| implementer | `agents/xc_implementer.md` | `skills/code-implement-skill/SKILL.md` §A |

派发用 DSH `subagent` / `subagent_fork`，把「标准 Prompt 模板」章节全文注入任务。同波必须同一条消息并发派齐。

### 6.3 失败处理分级表（3-design-arch → 6-code-implement）

> 差异化策略是有意设计；数值以各 skill 现行逻辑为准。1/2 阶段不在本表。

| 阶段 | 失败预算 | 升级 / 人工 | 决策者 |
|---|---|---|---|
| 3-design-arch | 单条 doc 失败不阻断同波其它条目；建议同条 retry ≤2 | 超预算或闸门非 0 → 停、不 mark `architected` | 主 Agent |
| 4-design-detail | 闸门 `check_design_md` 非 0 不得 mark `detailed` | blocked（hld 矛盾）回 3 | 主 Agent |
| 5-task | `check_task_md` 非 0 不得手改交差 / 不得 mark `tasked` | 骨架/depends 方向错误 → 重跑 scaffold+填卡 | 主 Agent |
| 6-code-implement | FAIL ≤3 条：split / 补短 ctx / rewrite | 同卡连续 FAIL 或超预算 → 人工；全量 G9 失败不得 mark `implemented` | 主 Agent + gate |

### 6.4 client lane（预留，不改行为）

`4` / `5` / `6` 保留 `--lane client|both` 参数面；**client 写码 skill 未落地**。6：`--lane client` 阻断，`both` 仅 server 并说明。勿删除预留，也勿假装端到端已通（HC-G2 / HC-D3）。
