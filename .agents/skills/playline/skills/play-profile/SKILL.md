---
name: play-profile
user-invocable: true
description: "playline profiler 报告与优化分析入口：report <1-7> 读取 profiler-usage-result 下对应阶段 trace.json，套用阶段 HTML 模板生成报告；optimize [<报告名|目录>] 基于报告或 trace 做性能瓶颈分析与历史回归，不传 input 时自动扫 reports/ 找最新报告，输出优化 HTML。横切能力，不进入 0~7 阶段链，不改 phase，不改 G1-G10。"
---

> DSH：本技能可单独调用。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把工作区联接目录、`.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# play-profile

> 横切能力，**不是** 0~7 阶段节点。
> 调用：读取 `skills/play-profile/play-profile-skill/SKILL.md`
> 数据源：`run/profiler-usage-result/<flow>_<YYYYMMDDNN>/trace.json`（`scripts/profiler-usage/` 采集）
> 模板：`skills/play-profile/play-profile-skill/templates/<phase>.html.template`
> 产出：`run/profiler-usage-result/reports/<phase>-report-<ts>.html`（report） + `<原名>-optimize.html`（optimize）

## 角色

把 `scripts/profiler-usage/` 在各阶段采集的 trace 数据渲染成可读 HTML 报告，并基于报告做性能优化分析。**只读** profiler 产物，不改 phase、不改 G1-G10、不改源码、不改 trace.json。

## 子命令

```text
play-profile report   <1-7>  [--trace-dir <dir>] [--all] [--out <path>] [--no-open]
play-profile optimize [<报告名|trace目录名>]  [--out <path>] [--no-open]
```

### report

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `<1-7>` | 是 | 阶段号：1=spec.clarify 2=spec.check 3=design.arch 4=design.detail 5=task 6=code.implement 7=test.verify |
| `--trace-dir` | 否 | 显式指定 trace 目录（相对 `profiler-usage-result/` 或绝对路径） |
| `--all` | 否 | 汇总该阶段所有 trace 目录，生成综合报告 |
| `--out` | 否 | 输出路径，缺省 `profiler-usage-result/reports/<phase>-report-<ts>.html` |
| `--no-open` | 否 | 不自动打开浏览器 |

数据源选择优先级：`--trace-dir` > `--all`（汇总） > 默认取序号最大的目录。

### optimize

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `<input>` | 否 | HTML 报告路径（解析内嵌 JSON）或 trace 目录名（读 trace.json），自动识别；**不传时自动扫 `reports/` 找最新 `*-report-*.html`**（跳过已有的 `-optimize.html`），找不到则阻断 |
| `--out` | 否 | 输出路径，缺省输入同目录 `<原名>-optimize.html` |
| `--no-open` | 否 | 不自动打开浏览器 |

## 执行

### report

1. 读取 `skills/play-profile/play-profile-skill/SKILL.md`，按 `<1-7>` 映射 flow_type + 阶段名。
2. 解析数据源（`--trace-dir` / `--all` / 默认最新）。
3. 调脚本：
   ```bash
   py -3 <技能包根>/skills/play-profile/play-profile-skill/scripts/generate_report.py <1-7> [--trace-dir <dir>] [--all] [--out <path>] [--no-open]
   ```
4. 脚本读 `templates/<phase>.html.template` + trace.json，渲染占位符，写出 HTML + 浏览器打开。
5. 把报告路径 + 关键指标（duration / llm_steps / tool_count / tokens / cost）返回给用户。

### optimize

1. 读取 `skills/play-profile/play-profile-skill/SKILL.md`，识别输入是 HTML（含内嵌 `profile-meta` JSON）还是目录（读 trace.json）。
   **input 不传时**自动扫 `reports/` 下 `*-report-*.html`（跳过已有的 `-optimize.html`），按 mtime 取最新；找不到则阻断，提示先跑 `play-profile report <1-7>` 生成报告。
2. 调脚本：
   ```bash
   py -3 <技能包根>/skills/play-profile/play-profile-skill/scripts/generate_optimize.py [<input>] [--out <path>] [--no-open]
   ```
3. 脚本分析：瓶颈 Top3 / 耗时占比 / 历史回归（读 runs.jsonl 同 flow_type P50/P95）/ 规则式建议。
4. 读 `templates/optimize.html.template`，渲染优化报告 HTML，输出到输入同目录 `<原名>-optimize.html`。
5. 把瓶颈清单 + 优化建议前 5 条返回给用户。

## 输出

- report：`run/profiler-usage-result/reports/<phase>-report-<YYYYMMDD-HHMMSS>.html`
- optimize：输入同目录 `<原名>-optimize.html`（或 `--out` 指定）

## 约束

- **只读**：不改 trace.json / events.jsonl / runs.jsonl / run/change.yaml / 源码 / G1-G10。
- **不写 phase**：本命令不触碰 `run/change.yaml.phase`。
- **数据源缺失**：profiler-usage-result 不存在或无匹配 flow_type 目录 → 阻断，提示先跑对应阶段命令产生 trace。
- **trace.json 缺失**：目录存在但无 trace.json → 阻断，提示跑 `rebuild.py <events.jsonl>` 重建。
- **模板缺失**：对应阶段模板文件不存在 → 阻断，提示检查 skill 安装完整性。
- **解释器**：一律 `py -3`（AGENTS.md 强制）。
- **时间**：所有时间显示用北京时间 UTC+8。
