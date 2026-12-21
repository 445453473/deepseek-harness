---
name: xc-flow
user-invocable: true
description: "统一流程：选择起止阶段和端别，自动执行并校验。"
---

> DSH：本技能可单独调用。技能包根是本文件向上两级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# xc-flow

用户参数：`$ARGUMENTS`

```text
/xc-flow [--from 1|2|3|4|5] [--to 1|2|3|4|5] [--lane server|client|both|three|server,test] [--module <module>] [--profile <profile>]
```

- 阶段：1 需求、2 概要、3 详设、4 写码、5 自动测试；起止均包含。缺起点或终点时询问；未传 `--lane` 时默认 `three`，服务端、客户端、测试端一起开。非法参数、重复参数或起点晚于终点时报告错误并停止。
- 身份以 `doc/xc_spce_info.json` 为准；显式 `--module` / `--profile` 必须与固定身份一致。涉及第 2～5 阶段时，`change.yaml` 身份也必须与固定身份一致；从第 1 阶段开始时先执行需求阶段，再核对生成的身份。缺失或不一致则停止。
- 选择的端被 profile 的 `common.lanes` 关闭则停止。第 1、2 阶段是公共阶段，端别仅作用于第 3、4 阶段。第 5 阶段是游戏逻辑规则测试，不按服务端、客户端拆开。本命令连续执行到所选终点，终点可以是 5；不自动进入第 6 阶段验收。

## 执行

启动前先解析参数；缺起点或终点时调用 `question`，询问缺失阶段；未传 `--lane` 时在同一弹窗加入端别单选，默认第一项，用户不改直接确认就是 `three`。起止阶段都已传且未传 `--lane` 时不再询问，直接用 `three`。阶段问题的 `header` 分别是 `起始阶段`、`结束阶段`，选项按 1 需求、2 概要、3 详设、4 写码、5 自动测试 顺序排列，禁止乱序，这两题单选。端别问题的 `header` 是 `执行端别`，同样单选，禁止 `multiple`。Enter 确认当前项并进入下一步，不做成勾选。选项按顺序只列这些，第一项为默认：`服务端、客户端、测试端`（`three`）、`服务端`（`server`）、`客户端`（`client`）、`测试端`（`test`）、`服务端和客户端`（`both`）、`服务端和测试端`（`server,test`）、`客户端和测试端`（`client,test`）。提问被拦截、失败、取消、无回答或选项无效时立即停止，提示用户重试或显式传参数。已传 `--lane` 不再询问端别。只接受用户明确选择或命令参数。禁止依据当前 phase 推断范围，禁止启动阶段或写运行记录。

按范围顺序执行，阶段成功并通过对应闸门后自动进入下一步，不要求用户再选择；失败立即报告阶段和原因，禁止跳闸门、手改 phase、降级为后台 CLI 或主会话串行代跑双端。已经用可视化 CMD 打开的某一端，重派或续跑时禁止主会话及其他会话执行 `opencode run` / `opencode.CMD run`（含 `-s`、`--session`、`--format json`，以及把输出收进当前工具）。只能在该端原来的 CMD 窗口里续跑，或用首次双端同一套可视化 launcher 再开一个 CMD。原窗口已退出且新窗口开不出来就停止并报告。用户在当前会话显式执行单端 `/xc-flow --lane server` 或 `--lane client` 仍留在本会话，那不是重派已开窗口的端。子技能做完立刻做下一条，直到所选范围的终点。禁止以工作量、进度、等待确认、会话容量、上下文长度、承载体量或剩余步骤数量为由停止、汇总或询问，包括请用户回复「继续」。本命令里，技能写了反问或「未得到选择就停止」时不调用 `question`。已标为推荐的选项直接写入后继续。没有推荐项，且原卡写了「原文未写」、基线也没有时，才写「原文未写，本轮不新增规则」，此时不编造倍数、次数或超时。只有启动时缺起点、终点或端别才询问。禁止建议新开会话、换会话，或让用户用 `/xc-flow --from` 接着跑。禁止用「未伪造完成标记」「如实汇总」代替继续执行。只有闸门失败、参数非法、身份不一致才停，并报告阶段与原因。

服务端自动阶段（第 1～4 阶段及其闸门）只向下游写；发现上游缺口只登记 `blockers.md` 并停，不自动回跑 2-arch/3-design。回修仅在最终人工阶段进行：确认交付后从缺口所在阶段起重新交卷，不在此前的自动执行中回头补上游。客户端侧暂维持既有逻辑（按用户要求，不改客户端），其回修话术不在本规则内。本命令第 1～4 阶段禁止调用 `fixcode`。第 5 步测试循环里面不调用 `fixcode`。循环结束后，程序缺陷移交 `fixcode`；用例问题仍由测试循环自己改。

Todo 五个阶段同一套：还没进入的阶段只留一条「全流程 + 闸门」。进入该阶段时，按该阶段 `phases` 拆开，一个 skill 一条，收口闸门另列一条。每做完一个子技能立刻勾上，并把下一条标成进行中，禁止做完仍停在上一条。该阶段通过后，收成一条「全部子技能 + 闸门」。阶段 1、2 的 `phases` 读公共 `flow.yaml`；阶段 3、4 读所选端 `flow-<lane>.yaml`；阶段 5 读 `skills/5-test-rule/test-rule-skill/references/yaml/flow-gamelogic.yaml`。

1. 范围含 1：读取 `commands/1-spec-clarify.md`，执行前置、运行开始和收口闸门。读取 `skills/1-spec-clarify/spec-clarify-skill/SKILL.md`，并读取 `skills/1-spec-clarify/spec-clarify-skill/references/yaml/flow.yaml`，按 `phases` 逐个执行并检查全部子步骤；每步 `runner` 只认该 phase 的配置。进入本阶段时 Todo 按子 skill 逐条列出。每做完一个子技能立刻勾上，并把下一条标成进行中。通过后收成一条。再运行 `py -3 <技能包根>/xc/tools/common/tool-common-check-phase.py checked`，非 0 停止。
2. 范围含 2：读取 `commands/2-design-arch.md --module <module> --profile <profile>`，执行前置、运行开始和收口闸门。读取 `skills/2-design-arch/design-arch-skill/SKILL.md`，并读取 `skills/2-design-arch/design-arch-skill/references/yaml/flow.yaml`，按 `phases` 逐个执行并检查全部子步骤；每步 `runner` 只认该 phase 的配置。进入本阶段时 Todo 按子 skill 逐条列出。每做完一个子技能立刻勾上，并把下一条标成进行中。通过后收成一条。再运行 `py -3 <技能包根>/xc/tools/common/tool-common-check-phase.py architected`，非 0 停止。
3. 范围含 3 或 4：按所选端别执行。`mode` 与 `model` 只认该端编排卡。

### 单端：当前会话

选择 `server` 或 `client` 时，本会话即本端编排器；禁止启动 `run_design_detail.py`、`run_code.py` 或端级 CMD。依次执行所选阶段：

- 第 3 阶段：读取 `commands/3-design-detail.md`，执行本端前置、运行开始、阶段收口及其闸门。执行 `design-detail-skill` 的部分改在当前会话读取 `skills/3-design-detail/design-detail-skill/references/yaml/flow-<lane>.yaml` 和 `skills/3-design-detail/design-detail-skill/references/agents/lane-orchestrator.md`，按其本端流程执行并检查所有子步骤；编排卡中独立会话和 `done_path` 的要求不适用。禁止在本端详设后再串行重跑测试设计（测试端只在 `--lane three` 或逗号组合里出现）。进入本阶段时 Todo 按该端 `phases` 逐条列出。每做完一个子技能立刻勾上，并把下一条标成进行中。通过后收成一条。再运行 `py -3 <技能包根>/xc/tools/common/tool-common-check-lane.py --module <module> --stage 3-design --lane <lane> --or-phase detailed`；非 0 停止。这里不核测试设计 specified，specified 留到第 5 阶段。
- 第 4 阶段：读取 `commands/4-code.md`，执行本端前置、运行开始、快照、归属、预检、回归及收口闸门。执行 `code-skill` 的部分改在当前会话读取 `skills/4-code/code-skill/references/yaml/flow-<lane>.yaml` 和 `skills/4-code/code-skill/references/agents/lane-orchestrator.md`，按其本端流程执行并检查所有子步骤；编排卡中独立会话和 `done_path` 的要求不适用，步骤完成后继续执行命令收口。进入本阶段时 Todo 按该端 `phases` 逐条列出。每做完一个子技能立刻勾上，并把下一条标成进行中。通过后收成一条。再运行 `py -3 <技能包根>/xc/tools/common/tool-common-check-lane.py --module <module> --stage 4-code --lane <lane>`；非 0 停止。

第 1 至 4 阶段每步的执行模式只认对应 `flow.yaml` / `flow-<lane>.yaml` 里该 phase 的 `runner`，严禁自造。`runner=main` 时由当前编排会话执行 Skill，其内部独立任务直接并发派子 Agent，禁止调用 workflow；`runner=workflow` 按对应编排卡调用。用法以各编排 skill 的 Runner 说明为准。禁止执行另一端；失败按端内编排卡处理并汇总，不写伪造完成标记。当前阶段未到所选终点时，禁止因本会话容量停在子技能之间。

### 双端：并行窗口

- 重派已经开过可视化终端的某一端：禁止 `opencode run -s` / `--session` / `--format json` 在主会话后台续跑。只能回到该端原来的 CMD，或再开一个可视化 CMD。
- 范围同时含 3 和 4：先核对 `architected` 与冻结协议；Windows 执行 `py -3 <技能包根>/xc/tools/common/tool-common-run-detail-code.py --lane <lane> --detach`，由顶层编排独立运行编排器。`both` 只开服务端和客户端。端别含 test 时，测试设计（`flow-test.yaml`）与服务端、客户端的详设和写码并行开窗，写码不等测试设计 specified。禁止各端窗口在详设后再串行重跑测试设计。禁止后台 CLI 替代。启动失败即停；启动成功只表示运行中，记录输出的编排目录、PID、`runner.log` 和 `result.json`，禁止宣称完成。编排目录的 `run.json`（编排器 PID）与 `lane-*.pid`（各端 PID）即 PID 登记，必须在报告中原样记录；用户打断或中止时立即执行 `py -3 <技能包根>/xc/tools/common/tool-common-run-detail-code.py --stop <编排目录>` 终止整个进程树，核实无残留进程后才允许停止本轮，禁止让编排器脱离控制继续写产物。启动成功后只执行一次 `py -3 <技能包根>/xc/tools/common/tool-common-run-detail-code.py --wait <编排目录>`，由该进程阻塞到 `result.json` 写出或编排器退出，不设固定总时限。禁止主会话循环读取 `result.json`、查询 PID 或进程命令行。这次等待被用户打断时，先结束等待，再执行上面的 `--stop`。`--wait` 退出码 0 且 status 为 pass 后，分别运行 server/client 的 `3-design` 和 `4-code` 的 `tool-common-check-lane.py --module <module> --stage <stage> --lane <lane>`；退出码非 0 时报告 `[WAIT]` 里的原因，没有结果文件则写原因未知，另一端可能仍在执行，禁止假报完成。异常重派、原 CMD 续跑和 `--stop` 终止进程树保持原样。status 为 failed 则报告原因；为 pass 后才跑上述检查，lane 检查非 0 则停，全通过才完成。写码不核测试设计 specified。端内业务失败只阻断该端，全部结束后汇总。Windows 以外执行 `python3 <技能包根>/xc/tools/common/tool-common-run-detail-code.py --lane <lane>`，可视化终端启动失败则报告并停止，不替代执行。
- 范围只含 3：读取并执行 `commands/3-design-detail.md --module <module> --profile <profile> --lane <lane>`；运行 `py -3 <技能包根>/xc/tools/common/tool-common-check-lane.py --module <module> --stage 3-design --lane <lane> --or-phase detailed`，非 0 停止。这里不核测试设计 specified。
- 范围只含 4：读取并执行 `commands/4-code.md --module <module> --profile <profile> --lane <lane>`；`three` 在写码阶段只开服务端和客户端。运行 `py -3 <技能包根>/xc/tools/common/tool-common-check-lane.py --module <module> --stage 4-code --lane <lane>`，非 0 停止。

范围含 4 时，写码 lane 检查通过后按 `4-code.md` 收口写 `implemented`：`both`、`three` 或逗号组合跑 `py -3 <技能包根>/xc/tools/common/tool-common-phase-gate.py --module <module> --stage 4-code --lane <lane> --set-phase --clear-stale`；单端在本端检查已写 `implemented` 后不再重跑。非 0 停止，禁止手改 phase。范围含 5 时，再运行 `py -3 <技能包根>/xc/tools/common/tool-common-check-phase.py implemented`，非 0 停止。

4. 范围含 5：读取 `commands/5-test-rule.md`，在当前会话执行，不另开测试 CMD，不进入 `6-test-verify`。先跑该命令的闸门和设计面检查：`implemented` 未过则停；`profile.common.lanes.test` 关闭则报告测试设计 lane 已关闭并停止；`py -3 <技能包根>/xc/tools/xc-test/cli.py check --module <module>` 未到 specified 则停，登记缺口，禁止回头重跑第 3 阶段。通过后执行运行开始，再读 `flow-gamelogic.yaml` 和 `skills/5-test-rule/test-gamelogic-rule-skill/SKILL.md`，按线头波次跑完测试循环。进入本阶段时 Todo 按该 yaml 的 `phases` 逐条列出。循环未结束必须继续下一波，禁止以工作量或会话容量停止。收口按 `5-test-rule.md` 做 `stage-run mark`、产物登记和 `summary`。本阶段不写 phase。测试循环里不调用 `fixcode`；循环结束后的程序缺陷再移交 `fixcode`。

失败只在同阶段内按报告补跑失败阶段（同阶段内补跑），不从头重来；服务端自动阶段不自动回跑上游（客户端侧暂维持既有逻辑，见上）。完成后输出各阶段与端别结果、产物路径及耗时；范围含写码时，报告 `4-code/reports/quality_report.md`、`4-code/reports/coverage_report.md`、编译状态。代码改动涉及概要时才有 `4-code/reports/arch_delta.md`，没有差异不另建文件，也不改已有概要和详设。范围含 5 时，报告 `5-test-rule/5-run/report.md` 和 `5-test-rule/runtime/state.json`。

## 人工跨阶段回修（仅人工验收阶段）

自动阶段发现上游缺口仍是「登记 `blockers.md` 并停」，不自动回跑。人工阶段按下述闭环回修，复用现有工具，不另造编排：

1. 重交上游：改上游产物后重新 `start`/`mark` 取新 run，必须带原流水线身份与旧 run 关联：
   `py -3 <技能包根>/xc/tools/common/tool-common-stage-run.py start --stage <上游> --lane <lane> --module-dir <module> --pipeline-id <原流水线ID> --rerun-of <上游旧 run_id>`，完成后同参数跑 `mark`。
   `原流水线ID` / `旧 run_id` 取对应 `runtime/stage_runs/<阶段>.start.json` 的 `pipeline_id` / `run_id`。上游重交与下游重跑都复用同一 `--pipeline-id`，使跨阶段同属一条 pipeline、`rerun_of` 链可追溯（脚本已支持，不改行为）。
2. 下游判失效并重跑：上游产物改动使下游 `lane_done` 快照不匹配，`py -3 <技能包根>/xc/tools/common/tool-common-check-lane.py --stage <下游> --lane <lane> --module <module>` 返回非 0，下游必须重新校验/续跑；重跑同样带原流水线身份与旧 run 关联：
   `py -3 <技能包根>/xc/tools/common/tool-common-stage-run.py start --stage <下游> --lane <lane> --module-dir <module> --pipeline-id <原流水线ID> --rerun-of <下游旧 run_id>`，完成后同参数跑 `mark`。下游旧 `lane_done` 由 `check-lane` 快照不匹配判失效，不手删。
3. 登记回修链：用稳定 `--owner` 与 `--repair-id` 表达「同一问题」，按 `trigger → execute → recheck` 记 `--phase`：
   `py -3 <技能包根>/xc/tools/common/tool-common-rework-event.py --module <module> --stage <1-4> --kind gate|note --name <说明> --owner <稳定 owner> --repair-id <稳定 id> --run-id <run> --phase <trigger|execute|recheck>`。
   需跨批/跨运行累计同根因上限时加 `--across-runs --limit <n>`（默认仍按 `run_id` 计数，达上限拒绝追加）。同因判定由人/Agent 用稳定 owner/repair-id 表达，脚本不做关键词判同因。
4. 汇总：`py -3 <技能包根>/xc/tools/common/tool-common-rework-report.py --module <module> --stage <阶段>` 输出回修链完整性与已记轮次。
