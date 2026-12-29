---
name: play-profile-skill
description: >
  Generate phase HTML reports from profiler-usage trace data and optimize analysis.
  report <1-7> reads profiler-usage-result/<flow>_<date>/trace.json, applies
  templates/<phase>.html.template, outputs reports/<phase>-report-<ts>.html.
  optimize <html|dir> parses embedded JSON or trace.json, analyzes bottlenecks
  and history regression, outputs <name>-optimize.html.
  serve opens a local page that shows step progress. Stages run in the current
  DSH session. Report and optimize stay read-only.
  Use for play-profile, profiler 报告, 性能优化分析, trace 报告, 阶段报告.
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# play-profile-skill

横切 profiler 报告与优化分析 skill。把 `scripts/profiler-usage/` 在各阶段采集的 `trace.json` 渲染成阶段 HTML 报告，并基于报告做性能瓶颈分析与历史回归。报告和优化分析只读 profiler 产物，不改 phase、不改 G1-G10、不改源码。`serve` 另开本机控制台，只展示进度。阶段由当前 DSH 会话执行。

## 1. 边界

**做**：

- `report <1-7>`：读 `profiler-usage-result/<flow>_<date>/trace.json`，套 `templates/<phase>.html.template` 渲染 HTML 报告
- `optimize <input>`：解析 HTML 内嵌 JSON 或读 trace.json，分析瓶颈 + 历史回归 + 规则式建议，套 `templates/optimize.html.template` 渲染优化报告
- `serve`：本机网页展示步骤进度。阶段由当前 DSH 会话执行

**不做**：

- 改 trace.json / events.jsonl / runs.jsonl
- 改 `run/change.yaml.phase`
- 改 G1-G10 / `runtime/gates/` / 源码
- 另开外部执行器（`serve` 不启动阶段）
- 建 0~7 阶段节点（本 skill 是横切，不进 flow.yaml）
- 重新采集 trace（那是 `scripts/profiler-usage/trace_mark.py` 的职责）
- 重建 trace.json（那是 `rebuild.py` 的职责；trace.json 缺失则阻断）

## 2. 数据源与阶段映射

```
profiler-usage-result/
  <flow>_<YYYYMMDDNN>/        # 每次运行一个目录
    events.jsonl              # 原始事件流（不读）
    trace.json                # reconcile 后（主数据源）
    summary.json              # 汇总（备用）
    trace.html                # 旧的单 trace HTML（不读，本 skill 自己生成）
  runs.jsonl                  # 所有运行汇总（optimize 历史回归用）
  history.html                # 旧的历史 HTML（不读）
  reports/                    # 本 skill 产出目录（自动创建）
    <phase>-report-<ts>.html
```

| 数字 | flow_type      | 阶段名           | 预期 span（RECOMMENDED_SPAN_TAXONOMY）                                            |
| ---- | -------------- | ---------------- | --------------------------------------------------------------------------------- |
| 1    | spec.clarify   | brief           | spec.clarify, spec.extract, spec.compile, phase.mark                              |
| 3    | design.arch    | contract    | design.arch, design.arch.tool, phase.mark                                         |
| 4    | design.detail  | write-blueprint  | design.detail, design.detail.tool, phase.mark                                     |
| 5    | task           | 5-task           | task.split, task.tool, task.check, phase.mark                                     |
| 6    | code.implement | land-source | code.implement, code.gate, code.fix, phase.mark                                   |
| 7    | test.verify    | accept-build    | test.prepare, server.compile, client.\*, docker.logs, report.generate, phase.mark |

目录命名规律：`<flow_type 去点>_<YYYYMMDDNN>`，如 `testverify_2026082401`、`designarch_2026082501`、`speccheck_2026082501`、`specclarify_*`、`codeimplement_*`、`task_*`、`designdetail_*`。

## 3. 调用

```text
play-profile report <1-7>  [--trace-dir <dir>] [--all] [--out <path>] [--no-open]
play-profile optimize <报告名|trace目录名>  [--out <path>] [--no-open]
play-profile serve  [--port 8765] [--no-open]
```

## 4. Workflow

### 4.1 report

1. 解析 `<1-7>` → flow_type + 阶段名 + 模板路径。
2. 解析数据源：
   - `--trace-dir`：直接用（相对 `profiler-usage-result/` 或绝对）
   - `--all`：扫描所有匹配 flow_type 的目录，报告取最新 trace 并列出全部来源；不合并数值
   - 默认：取序号最大的目录
3. 验证：trace.json 存在 + 模板存在，缺失则阻断。
4. 运行：
   ```bash
   py -3 <技能包根>/skills/play-profile/play-profile-skill/scripts/generate_report.py <1-7> [--trace-dir <dir>] [--all] [--out <path>] [--no-open]
   ```
5. 脚本流程：
   - `common.py build_context(trace, phase)` 构建占位符字典（含 hero 指标、span timeline、LLM 步骤表、工具表、慢点 Top3、耗时拆解、上下文足迹、阶段诊断）
   - 读模板文本，`str.replace` 替换所有 `{{key}}`
   - 末尾内嵌 `<script type="application/json" id="profile-meta">{指标}</script>`（供 optimize 解析）
   - 写 HTML + 浏览器打开
6. 返回报告路径 + 关键指标（duration / llm_steps / tool_count / tokens / cost）给用户。

### 4.2 optimize

1. 识别输入：
   - 以 `.html` 结尾 → 解析其中 `<script id="profile-meta">` 的 JSON
   - 是目录名或路径 → 读该目录 `trace.json`
   - 自动识别，两种都支持
2. 验证：能取到指标 JSON，缺失则阻断。
3. 运行：
   ```bash
   py -3 <技能包根>/skills/play-profile/play-profile-skill/scripts/generate_optimize.py <input> [--out <path>] [--no-open]
   ```
4. 脚本流程：
   - 读 `runs.jsonl` 取同 flow_type 的 P50/P95/Avg 做历史回归对比
   - 瓶颈识别：慢 LLM step / 慢 tool / 慢 span Top3
   - 占比分析：Reasoning / Tool / API / Gap 占比
   - 规则式建议（reasoning 占比高 / tool 多 / gap 大 / 上下文膨胀 / retry）
   - 读 `templates/optimize.html.template` 渲染优化报告
   - 输出到输入同目录 `<原名>-optimize.html`（或 `--out`）
5. 返回瓶颈清单 + 优化建议前 5 条给用户。

### 4.3 serve

这不是 playline 的启动入口。启动只走 harness：`tool/dev-web.bat`，打开 DSH Web，在会话里执行 `/playline`。本页最多作为可选进度查看，不代跑阶段。需要时才在本机执行：

```bash
py -3 <技能包根>/skills/play-profile/play-profile-skill/scripts/serve_flow.py [--port 8765] [--no-open]
```

容器里只放网页。DSH、worktree、写码和推送留在本机。先停掉本机上占用 8765 的控制台，再：

```bash
sh skills/play-profile/play-profile-skill/up.sh
```

`up.sh` 在本机拉起 `scripts/host_runner.py`，再构建并启动容器。浏览器开 `http://127.0.0.1:8765/`。镜像里没有 DSH，也没有 Node。仓库只读挂进容器；任务目录 `run/flow-console` 可写。本机 `.dshhome` 只读挂进容器，页面才能显示实时对话。

页面按七步展示：环境初始化、需求澄清、概要设计、详细设计、写码、规则测试、验收验证。阶段执行留在当前 DSH 会话，控制台不启动、不继续、不另开阶段会话。`run/change.yaml` 由 `ready-host` 按这一轮身份文件生成，不从主检出的 run 复制。

- 模块号只读 `xc_spce_info.json` 的 `game_id`
- 进度来自当前工作区 `run/`、阶段闸门和 DSH 会话
- 对话来自 DSH 会话日志
- 任务目录：`run/flow-console/jobs/<id>/`

## 5. 模板机制

模板是带 `{{key}}` 占位符的 HTML 骨架。`common.py` 提供：

- `render_css()` — 完整 CSS（light/dark 变量，复用 generate_trace_html.py 风格）
- `build_context(trace, phase)` — 构建占位符字典
- `render_span_timeline(spans, expected)` / `render_llm_steps_table(steps)` / `render_tools_table(tools)` / `render_slowest(...)` / `render_time_breakdown(...)` / `render_context_footprint(...)` — 复杂 section 预渲染成 HTML 片段

改报告结构改模板即可，无需改 Python。

## 6. 资源

| 路径                                                                 | 用途                                                                             |
| -------------------------------------------------------------------- | -------------------------------------------------------------------------------- |
| `skills/play-profile/play-profile-skill/scripts/common.py`                | 共享：CSS / 加载 trace / 模板渲染 / 北京时间 / 各 section 渲染 / 计价（pricing） |
| `skills/play-profile/play-profile-skill/scripts/generate_report.py`       | report 主脚本（读 trace.json + 模板 → HTML 报告）                                |
| `skills/play-profile/play-profile-skill/scripts/generate_optimize.py`     | optimize 主脚本（解析报告/trace → 优化分析 HTML）                                |
| `skills/play-profile/play-profile-skill/scripts/serve_flow.py`            | 网页控制台。容器里只提供页面、进度和对话                                         |
| `skills/play-profile/play-profile-skill/scripts/host_runner.py`            | 本机执行器：建运行目录。阶段由当前 DSH 会话执行                                            |
| `skills/play-profile/play-profile-skill/up.sh`                            | 先拉起本机执行器，再启动只含网页的容器                                            |
| `skills/play-profile/play-profile-skill/scripts/flow_console.py`           | 控制台的任务、进度和日志解析                                                      |
| `skills/play-profile/play-profile-skill/templates/flow-console.html`       | 控制台页面                                                                        |
| `skills/play-profile/play-profile-skill/templates/<phase>.html.template`  | 1~7 阶段报告模板（7 个，均含 `#pricing` section）                                |
| `skills/play-profile/play-profile-skill/templates/optimize.html.template` | 优化分析模板（含 `#cost` 成本洞察 section）                                      |
| `skills/play-profile/play-profile-skill/config/pricing.yaml`              | 计价配置（41 模型 + 汇率 + 默认 fallback）                                       |
| `run/profiler-usage-result/<flow>_<date>/trace.json`     | 主数据源                                                                         |
| `run/profiler-usage-result/runs.jsonl`                   | 历史回归数据源                                                                   |
| `scripts/profiler-usage/rebuild.py`                          | trace.json 重建（trace.json 缺失时提示用户跑）                                   |

## 7. Notes / Constraints

1. **只读**：不改 trace.json / events.jsonl / runs.jsonl / run/change.yaml / 源码 / G1-G10。
2. **不写 phase**：本 skill 不触碰 `run/change.yaml.phase`。
3. **解释器强制 `py -3`**（AGENTS.md）。
4. **北京时间 UTC+8**：所有时间显示用 `_BJT = timezone(timedelta(hours=8))`。
5. **零依赖**：单文件 HTML，CSS 变量 light/dark。计价依赖 PyYAML（缺失时降级为「未配置 pricing.yaml」，不阻断）。
6. **数据源缺失阻断**：profiler-usage-result 不存在或无匹配 flow_type 目录 → 退出码 1，提示先跑对应阶段命令产生 trace。
7. **trace.json 缺失阻断**：目录存在但无 trace.json → 退出码 1，提示跑 `rebuild.py <events.jsonl>` 重建。
8. **模板缺失阻断**：对应模板文件不存在 → 退出码 1，提示检查 skill 安装完整性。
9. **不进 flow.yaml**：本 skill 是横切，不与 0~7 阶段链关联。

## 8. 计价配置（pricing.yaml）

报告与优化分析的「成本」字段默认显示 0，因为 profiler 采集端只数 token 不算费用。本 skill 在 report/optimize 渲染时按 `config/pricing.yaml` 现算。

### 8.1 路径

`skills/play-profile/play-profile-skill/config/pricing.yaml`

### 8.2 结构

```yaml
exchange_rate_usd_to_cny: 7.20 # 改汇率只改这里，所有模型自动重算
currency: CNY
currency_symbol: "¥"
unit: 1000000

default: # 模型未命中时的 fallback（0 = 不计费）
  input_usd: 0
  output_usd: 0
  cache_read_usd: 0
  cache_write_usd: 0
  reasoning_as_output: true

models:
  glm-5.2: # key 优先用 model_id；也支持 "provider_id:model_id" 精确匹配
    context: 262K # 仅展示参考，不参与计费
    input_usd: 1.40 # 美金原价 $/1M token
    output_usd: 4.40
    cache_read_usd: 0.140
    cache_write_usd: 0.140
    reasoning_as_output: true # reasoning 是否按输出价计费（true=输出，false=输入）
  # ... 共 41 个对话模型（向量/重排序不收录），数据源 aimeter 模型广场
```

### 8.3 计算公式（参考 [分析价格计算.md](../../../Obsidian/newsky/每日一问/分析价格计算.md)）

```
输入费用    = input              × InputPrice    / 1M
缓存命中    = cache_read         × CacheReadPrice/ 1M
缓存写入    = cache_write        × CacheWritePrice/ 1M
输出费用    = (output+reasoning) × OutputPrice   / 1M   （reasoning_as_output=true 时）
总费用      = 上述四项之和
```

注：trace.json 的 `input` 已是「扣除 cache_read 的净输入」（验证：`input + cache.read + output + reasoning = total`），无需再减。

### 8.4 匹配优先级

1. `provider_id:model_id`（如 `biangfeng-gateway:glm-5.2`）
2. `model_id`（如 `glm-5.2`）
3. `default`（全 0 时显示「未配置价格」）

### 8.5 报告展示

- **阶段报告**：hero 增加花费卡 + `#pricing` section（命中模型表 + 4 行费用拆解 + 缓存价值对比）+ LLM 步骤表「成本」列每步金额
- **优化分析**：新增 `#cost` section（实际成本 / 无缓存估算 / 缓存省下 / 命中率 / 各项占比）+ 成本相关规则建议（缓存省 >¥10 时建议保持策略；成本 >¥50 时建议切换更便宜模型）

### 8.6 失败降级

| 情况                      | 行为                                                                    |
| ------------------------- | ----------------------------------------------------------------------- |
| `pricing.yaml` 不存在     | 报告正常生成，计价 section 显示「未配置 pricing.yaml」，花费卡显示 `¥—` |
| 模型未命中且 default 全 0 | 显示「模型 X 未配置价格」，费用列显示 `¥0.00`                           |
| `pricing.yaml` 语法错误   | stderr 警告，按 default 全 0 处理，不阻断                               |
| trace 无 tokens 字段      | 计价 section 显示「无 token 数据」                                      |
| PyYAML 未安装             | stderr 警告「PyYAML 未安装，跳过计价」                                  |

### 8.7 维护提示

- **模型调价**：改 pricing.yaml 对应模型的 `*_usd` 字段即可（数据源 [aimeter 模型广场](https://aimeter.xk-devops.com/model-square)）
- **汇率变动**：改顶部 `exchange_rate_usd_to_cny` 一处，所有模型自动重算（建议每月核对一次）
- **新模型**：在 `models:` 节追加条目即可，建议同时填 `context` 字段
- **reasoning 计费规则**：GLM/Claude/GPT 默认 true（reasoning 算输出），其他模型若不计费设 false

## 9. 资源（更新）
