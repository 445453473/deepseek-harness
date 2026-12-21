---
name: design-arch-skill
description: 串联 design-arch：分流、骨架、其他模块与 proto（顺序，先 other 后 proto）。不生成槽位、名册或绑定。用于 design-arch、技术架构设计。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# design-arch-skill

**边界**：2-arch 只产服务端 HLD / proto / 契约；客户端只做 scaffold 与 define 映射，不产客户端实现。

开工先跑 `py -3 <技能包根>/xc/tools/common/tool-common-preflight.py --module <module> --stage 2-arch --tools-only`；非 0 即停。

**开工先跑归属**：`py -3 <技能包根>/xc/tools/common/tool-common-code-ownership.py --module-dir xtemp/<module> --stage 2-arch`。后续 flow / define / config / fan 一律读 `2-arch/runtime/code_ownership.yaml`：`readonly` 只允许复用，`writable` 才落实现；`series_state` 也必须以它为准。

读 `references/yaml/flow.yaml` 的 `phases[]`（profile 只提供 `lanes` 与路径）：`mode` 与 `runner` 严格按该 phase 的配置，严禁自造；未写则停止。各 `runner` 怎么执行见下文「Runner 执行」。失败时记录卡点，依赖失败结果的步骤阻塞，已有输入可独立执行的同阶段检查继续；最终汇总并判失败，不进详设。

## 调用

```text
design-arch-skill [--opencode-bin <path>] [--dry-run]
```

本 flow 读取 `references/yaml/flow.yaml`。阶段 YAML 的 `<...>` 路径变量从 `xc/profiles/<profile>/profile.yaml` 的 `code_root` / `layout` / `files` / `ai` 展开。

--module 只读 change.yaml.game_info.game_id。

`runner: main`（本 flow 全部 phase）：**强制计时**——开跑前 `py -3 <技能包根>/xc/tools/common/tool-common-pipeline-timer.py start --module <module> --stage 2 [--reset]`。每个 phase 开始跑 `start --stage 2 --step <子 skill 名>`。前四步结束后即可 `end --step`。`5-design-arch-gate-skill` 必须等 `phase-gate` 为 pass 才能 `end --step`；未通过时计时保持打开。阶段 `end --stage 2` 放在该步结束之后。步骤耗时落 `runtime/step_timings.md`。同名步骤已结束再 start 只留最新一次；还在计时再 start 保留第一次开始。

收尾统一 BOM（PowerShell 5.1 读 .md 不乱码）：
`py -3 <技能包根>/xc/tools/common/tool-common-utf8-bom.py --root xtemp/<module>
py -3 <技能包根>/xc/tools/common/tool-common-check-md-encoding.py --root xtemp/<module>`

收尾返工报告（必须把结论贴给用户）：
`py -3 <技能包根>/xc/tools/common/tool-common-rework-report.py --module <module> --stage 2`

计时结束后补采本轮统计：`py -3 <技能包根>/xc/tools/common/tool-common-perf-stats.py --module <module> --stage 2 --run-id <run_id> --label <run_id> --result <success|failed>`；`run_id` 取 `runtime/stage_runs/2-arch.start.json`。

`opencode` / `cmd`：不带 `--phase` 仅在全部步骤均由 CLI 执行时运行；含 `main` / `agent` 时停止并由主 Agent 按 yaml 执行。`--phase` 只用于 CLI 步骤重跑。`cmd` 支持 Windows CMD 与 macOS Terminal.app；任务完成后须退出各 TUI，编排器收到退出状态后继续执行产物闸门。

```bash
python3 <技能包根>/skills/2-design-arch/design-arch-skill/scripts/run_design_arch.py \
  [--phase <skill>] \
  [--opencode-bin "$OPENCODE_BIN"] \
  [--dry-run]
```

CLI 默认 `opencode`；未在 PATH 时用 `--opencode-bin` / `OPENCODE_BIN`。日志：`xtemp/<module>/2-arch/.orchestration/<run-id>/`

## Runner 执行（强制）

- 严格按 `flow.yaml` 的 `runner`：`main` 主 Agent 顺序执行 phase。子技能 SKILL 写了派几只，就按那个派：other 的 `modules[]` 各是一只，proto 的分批写在同一只 proto-architect 里。禁止调用 workflow；`opencode`/`cmd` 按配置开独立会话；`workflow` 走 `plugins/index/workflow/sdd_pool.js`。
- 并行或 workflow 不可用时停止并报告，禁止串行代跑。
- 派子 Agent 时不要只传 OpenCode 的 `provider/model` 字符串。DSH 要求 `provider` 和 `model` 成对出现；flow.yaml 没写这对值时，两个都不传，沿用当前会话模型。开工先跑 `py -3 <技能包根>/xc/tools/common/tool-common-flow-phase.py check --flow <技能包根>/skills/2-design-arch/design-arch-skill/references/yaml/flow.yaml`，非 0 即停。这项检查只核对 phase 字段，不调用 OpenCode，不读取工作区和技能包以外的目录。402、限流不是换模型的理由。

## 禁止

调度器不读 publish / rules / input 正文。
