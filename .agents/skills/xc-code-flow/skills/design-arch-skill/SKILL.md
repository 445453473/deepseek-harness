---
name: design-arch
description: Generate the client/server public contract hld.md from checked specs via profile design-arch bundle. Use when the user asks for 公共契约, 双端契约, 概要设计, or hld.
---

> DSH：本文件是编排正文，不是独立 skill。禁止再 `skill` 加载 OpenCode 旧名。由对应 `commands/*.md` 确认参数后 `read` 本文件。脚本 cwd = 本技能 `resourceBase.path`。派发用 DSH `subagent` / `subagent_fork`。

# design-arch

把校验放行后的需求转为**双端公共契约** `hld.md`（唯一契约产物）。
章节结构、输入文件、框架规则、phase 编排、附加产物一律由
`xc/knowledge/template/<profile>/design-arch/bundle.yaml` + 其模板/rules 决定。
本 skill **只写通用编排**，不写任何 profile 业务口径（活动 / 游戏共用；`hld.md` 是双端公共契约，不按 lane 拆分）。
章节骨架、质量硬约束、闸门脚本一律见该 profile `design-arch/publish/` + `rules/` + `scripts/`（例：`game-mahjong` 的 `rules/tpl-da-rule-01-overview.md` + `tpl-da-script-check-hld-md.py`），本 SKILL 不复述。跨阶段条目见 `meta/fw-meta-global-hard-constraints.md` 的 `HC-A*`。

委托：`skills/bundle-orchestrator-skill/SKILL.md`（解析 bundle、选 doc、补依赖、算 phase）。

## 1. 边界

**做**：按 bundle 派子 Agent 产 `docs[].output`；对 `main_artifact`（通常 `hld.md`）做校验；可选附加产物按 bundle 开关执行。

**不做**：

- 硬编码某 profile 的章节/字段/协议形态（一律读模板与 `shared_rules`）
- 改 `spec_*.md` / `spec_index.md` / 需求原文
- 写单端实现（model/tbl/Redis/FGUI/控制器等）
- 产技术架构报告
- 把线上 JSON/proto 字段名或产物编号当冻结源（字段名从业务规则起名；`CFG-` 只引用 spec）

**原则**：只写**逻辑 + 客户端都要依赖**的公共约定（PB/消息、配置 key、流程时序、错误码等）；
单端模块增量清单与类/UI 落点留给 `4-design-detail --lane server|client|both`。

## 2. 输入 / 输出

| 项 | 来源 |
| --- | --- |
| 需求 | `xc/xtemp/<module>/` 下文件，以各 doc 的 `input_files` 为准（通常含 `spec_*.md`、`spec_index.md`；也可含中间件如 `runtime/delta_*.md`） |
| 校验待确认 | **`spec_check_report.md` 顶部「待确认」表（必读）**：N>0 时须在 hld 未明确项中显式继承，不得假装已全部拍板 |
| Bundle | `knowledge/template/<profile>/design-arch/bundle.yaml` |
| 规则 | 各 doc 的 `rules` + `shared_rules`（frameworks 手册等） |
| 模板 | `extract_template` + `publish_template` |

| 产物 | 说明 |
| --- | --- |
| `main_artifact` | 默认 `hld.md`，路径 `xc/xtemp/<module>/` |
| 其它 `docs[].output` | 中间件或附属文件（如 `runtime/delta_*.md`、`protocol/*.proto`），以 bundle 为准 |
| 可选 excel | 仅当 `bundle.config_excel != false` 且规则要求时，见 §5 |

缺某 `input_files`：在产物中注明「未取得…按可得输入推断」，不静默忽略。
**禁止**为补全契约去读 `xcodeDev/`（除非某 profile 的 rules **显式**要求，默认禁止）。

调用：`skills/design-arch-skill/SKILL.md --profile <profile> --module <module> [--docs <doc_id,...>]`

返回须含：输出目录、`main_artifact` 路径、实际生成列表、依赖补齐列表、未明确项、执行方式（并行/串行退化）；若产 excel 则列路径。

## 3. 角色

| | 主 Agent | 子 Agent（`xc_architect`） |
| --- | --- | --- |
| 职责 | 确认参数、解析 bundle、按 phase 派发、校验 `main_artifact`、收尾 | 只处理分配到的 **一个** `doc_id`：读其 input/规则/双模板 → 落盘 `output` |
| 禁止 | 硬编码领域模板；替子 Agent 写正文 | 读/写职责外文件；偏离 publish 标题层级 |

默认必须派子 Agent；环境不支持时串行退化并**显式声明原因**。

## 4. 执行流程

不允许跳步。phase / parallel / depends_on 遵循 `skills/bundle-orchestrator-skill/SKILL.md`。

| Step | 动作 | 约束 |
| --- | --- | --- |
| 1 | 确认 `--module`、`--profile`（或从 `change.yaml`）、可选 `--docs` | profile 须能解析到 design-arch bundle |
| 2 | 校验输出目录；读 `spec_check_report.md`「待确认 🔴」；按各 doc `input_files` 检查输入（缺则降级注明） | 待确认 N>0 → 记入返回/未明确项；目录：`xc/xtemp/<module>/` |
| 3 | 加载 bundle：选 doc、补依赖、算 `execution_plan` | `main_artifact` 必存在；`doc_id`/output 不重复 |
| 4 | 按 phase 顺序执行：parallel 同消息并发；sequential 按序 | 见下「派发」；Phase B 按 profile rules（含契约/协议/脚手架等） |
| 5 | 可选附加产物（如 config excel） | 见 §5 |
| 5b | **Phase B 落盘闸门**（`protocol_artifact_patterns` / `scaffold` 等，以 bundle 为准） | 见 §5b |
| 5c | **hld 冻结闸门**（profile 有则跑）：`tools/design-arch/tool-da-check-hld-md.py` | 消息/配置冻结表；组装 = 模板骨架 + 本轮 delta「不得丢」表；§4.1 ⊇ 带 `score_type` 的时序消息；禁止把 publish 示例 mermaid 原样当正文 |
| 6 | 校验 `main_artifact` | 见 §6 |
| 7 | 完成并返回 | — |

### 派发（Step 4）

对 phase 内每个 doc 派 1 个 `xc_architect`（`DSH `subagent``），prompt 注入 [`agents/xc_architect.md`](agents/xc_architect.md) 标准模板（入口指针 `agents/xc_architect.md`），并填路径占位符。

**【禁止全文粘贴】**

- **禁止**把 `rules[]` / `shared_rules[]` / spec 全文贴进 prompt
- 只注入：**路径列表** + 本 doc focus（若有）
- 子 Agent **必须 Read** `input_files`（禁止只扫标题交差）；spec/hld 按章节锚点，禁止全文粘贴进 prompt
- 标准 Prompt 填完后，把 `architect.md`「收尾硬卡」原文贴在 prompt **最后**
- 若 bundle 声明 `closing_card`：再把该 `*-short` **原文**紧贴其后

另填：

- `doc_id`、角色、`input_files`（已解析路径）、依赖已产出文件
- `extract_template_path` / `publish_template_path`
- `shared_rules` / `rules` **路径**（**优先遵守规则，再遵守模板**）
- 本 doc `output` 绝对路径
- 执行要求：先 extract 提炼，再 publish 落盘；沿用标题层级；可推断则补全；关键未知才标未知；完整 Markdown
- 校验：无模板占位符残留；与本 doc rules 自检项一致

每完成一个输出：`✅ <output> (n/total)`。

## 5. 可选：配置 excel

由 bundle 顶层开关控制，**skill 不绑定具体 profile 名**：

| 条件 | 动作 |
| --- | --- |
| `config_excel: false` | **跳过**，不算未完成 |
| 未声明或为 `true` | 在 `main_artifact` 就绪后，若规则判定「需要落表」（通常看 hld 配置清单是否非空），则执行 bundle 声明的 excel 规则 |

执行时：派 1 个子 Agent，prompt 必含 bundle 挂载的格式规范（如 `config-style.md`）+ 落表规则文件（profile `rules/` 内）+ `main_artifact` 相关章节 + 输出路径 + `xc/tools/design-arch/tool-da-validate-config-xlsx.py`。
应产未产或校验失败 ⇒ 本阶段未完成。

## 5b. Phase B 落盘（契约附属 · 含在概要设计内）

Phase B（组装 `main_artifact` 的同一阶段）按 **profile bundle + rules** 一并完成附属落盘，**不另开流水线步骤**。
本 skill 只编排：**读 bundle / rules → 按声明顺序调 tools → 失败则停**。
顺序、命名、协议形态、空工程确认话术等 **一律**见 `template/<profile>/design-arch/rules/`（及挂载短卡）；**禁止**在本 SKILL 复述某 profile 的步骤表或业务口径。

通用约束：

- 默认 **禁止读** `xcodeDev/` 业务实现（rules 显式要求除外）
- `<series>` / `<game>` / `mode` 从 change、module、已有目录解析；不确定时按 profile rules 向用户确认，禁止猜测
- bundle 启用的附属项（登记 / 脚手架 / proto / sync / 冻结表校验等）任一项失败 ⇒ 不得 `mark_phase`

### 协议 / 冻结闸门（编排）

若 bundle/rules 要求协议落盘，落盘后须跑 profile 声明的校验入口（通常经 `tools/design-arch/tool-da-validate-proto-artifacts.py`、`tpl-da-script-check-hld-md.py`）。
路径模式读 bundle 的 `protocol_artifact_patterns`（`{series}` / `{module}` 占位，**不是**字面路径）。
退出非 0 ⇒ 回写再验，禁止 mark_phase。
闸门覆盖项与细则只在 tools + profile rules + 挂载短卡中维护。

## 6. 校验与完成

主 Agent 对 `main_artifact`：

1. 文件存在且非空
2. 无 `{...}` / `TBD` 类占位（rules 另有约定除外）
3. 结构符合该 profile 的 `publish_template`
4. 套用 `bundle.validation.checklists` / `validation.rules`（若有）
5. 与 `shared_rules` 冲突则重写受影响段
6. 若 bundle 启用协议/脚手架：对应 tools 校验退出 0

完成条件：`main_artifact` 通过校验；bundle 启用 doc 均已产出；§5 / §5b 若触发则对应产物通过；遗留问题已告知用户。
`check_hld_md` 等 profile 闸门脚本的额外校验项（未决表 / 兜底出处 / 字段对齐等）只在该 profile 的 `rules/` + `scripts/` 维护，本 SKILL 不复述、也不假设所有 profile 都有同类校验。

收尾（强制）：

```bash
py -3 xc/tools/design-arch/tool-da-mark-phase.py \
  --path xc/xtemp/change.yaml --module <module> \
  [--series <series> --game <game> --code-root <code_root>]
```

`mark_phase` 默认会再跑 profile 声明的闸门；非 0 **拒绝**写 `architected`。
禁止用 `--skip-gates` 绕过。具体拦项见 `template/<profile>/design-arch/rules/`。

## 7. 资源

| 资源 | 用途 |
| --- | --- |
| `skills/bundle-orchestrator-skill/SKILL.md` | bundle / phase 调度 |
| `agents/xc_architect.md`（指针 `agents/xc_architect.md`） | 子 Agent 完整 Prompt |
| `knowledge/.../meta/fw-meta-global-hard-constraints.md` | 3～6 硬约束条目（`HC-A*`） |
| `xc/tools/design-arch/` | mark_phase / validate / sync / scaffold 等通用入口 |
| `knowledge/template/<profile>/design-arch/` | **全部**领域结构、规则、Phase B 顺序、profile 闸门 |
| bundle `shared_rules` | 短卡 / 手册路径（由 profile 挂载，不在本 SKILL 枚举） |

本 skill **无** `scripts/`：一律调 tools；领域规则在 knowledge。
