---
name: 4-code
user-invocable: true
description: "4-code：按 lane 并行 cmd 写代码。闸门：phase=detailed 或所选 lane 详设完成。"
---

> DSH：本技能可单独调用。技能包根是本文件向上两级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


## 调用

```text
4-code --module <module> [--profile <profile>] [--lane auto|server|client|both|three|server,client] [--compile-mode auto|exe|docker] [--docker-up] [--atoms "AT-...,AT-..."]
```

`--module` 缺省读 `change.yaml.game_info.game_id`。
`--atoms` 可选；传入时只修受影响单元，缺省走全量。
`--profile` 缺省读 `change.yaml.project_profile`。
`--lane` 缺省 `auto`：按 `profile.common.lanes` 选择启用的端；两端启用时并行，单端启用时只跑该端。`both` 和 `three` 在写码都是服务端加客户端。显式端被 profile 关闭则停止。写码没有测试端：组合里的测试端在本阶段去掉，只剩测试端才停。本阶段不核测试设计 specified。
`XC_REFERENCE_ROOT` 可选；**编译默认开**：`--local-compile` / `XC_LOCAL_COMPILE=1` / `change.yaml local_compile: true` 可显式开启；关闭用 `--no-local-compile` / `XC_LOCAL_COMPILE=0` / `change.yaml local_compile: false`。`--compile-mode` 缺省 `auto`：Windows 走 exe，macOS/Linux 走 Docker；Windows 显式 `docker` 时走 Docker。`--docker-up` 编译后启动 Docker 服务。

## 执行

1. 闸门：`py -3 <技能包根>/xc/tools/common/tool-common-check-lane.py --stage 3-design --lane <lane> --or-phase detailed`（非 0 则停在 4-code，原样报告闸门输出。禁止重跑上一阶段以及更早的阶段，禁止修改前面流程已经落下的全部产物。单端时校验对应 lane 的快照，双端时校验两端）
   （**阻断、不回退 phase**）：
2. **增量闭环**：只有显式传 `--atoms` 时才跑 `tool-common-inc-affected.py`；未传直接走全量。
   `py -3 <技能包根>/xc/tools/common/tool-common-inc-affected.py --module-dir xtemp/<module> --atoms <atoms>`，
   读 `runtime/affected.json` 的 `types`；按 `types` 顺序逐个执行 `code-skill --phase <type>`（串行、不并行），再进收口；禁止只生成清单就结束。
3. 运行开始：`py -3 <技能包根>/xc/tools/common/tool-common-stage-run.py start --stage 4-code --lane <lane> --module-dir xtemp/<module>`；lane 含 server 时再 `py -3 <技能包根>/xc/tools/common/tool-common-code-ownership.py --module-dir xtemp/<module> --stage 4-code`（读/刷新动态代码归属与修复上限）；再 `py -3 <技能包根>/xc/tools/common/tool-common-run-manifest.py create --module-dir xtemp/<module> --stage 4-code --lane <lane>`；再读取 `skills/4-code/code-skill/SKILL.md` 并执行，透传参数。子技能都在本目录下，按文件路径读取。严格按 skill 步骤调用执行，直到成功。解析后端别是 `both`、`three` 或逗号组合且在 Windows：执行 `py -3 <技能包根>/skills/4-code/code-skill/scripts/run_code.py --lane <lane> --detach`。启动成功后只执行一次同脚本 `--wait <编排目录>`，由该进程阻塞到 `result.json` 写出或编排器退出。禁止主会话循环读取 `result.json`、`lane-*.done`、PID 或进程命令行。这次等待被用户打断时，先结束等待，再执行同脚本 `--stop <编排目录>`。单端不加 `--detach`，这一次脚本调用自己阻塞到结束。脚本见到所选端 `lane-*.done` 即成功，无需等关 TUI
   - **服务端写码前先快照（缺快照即停）**：lane 含 server 时执行 `py -3 <技能包根>/skills/4-code/6-code-analyze-compile-skill/scripts/tool-ci-check-existing-code.py --module-dir xtemp/<module> --code-root <code_root> --series <series> --game <game> --snapshot`
   - **先看归属再改**：读 `4-code/runtime/code_ownership.yaml`（`tool-common-code-ownership.py` 已生成）。`readonly`（系列/框架）禁止改；需要改则写 `4-code/runtime/compile_escalation.md`、记 `status=upstream_blocked`，不授权、不询问。`writable`（本玩法目录；`series_state=new` 才含系列公共层）改动前逐文件写 `4-code/runtime/code_auth_allow.yaml`（path/action/evidence）；无授权行禁止改写。
   - **写前单文件归属（阻断）**：各 code 实现器在每次写/改源码前跑 `py -3 <技能包根>/skills/4-code/6-code-analyze-compile-skill/scripts/tool-ci-check-existing-code.py --module-dir xtemp/<module> --code-root <code_root> --series <series> --game <game> --check-file <target> --action modify`；非 0 即停：readonly → `upstream_blocked`；writable 缺 auth → 只写 `xtemp/<module>/4-code/runtime/code_auth_allow.yaml`；路径不在系列根 → 停。`--module-dir` 禁止写成 `xtemp` 根。
4. 预检：lane 含 server 时只跑 Step state 唯一性（重复即停，禁止编译/回归）：
   `py -3 <技能包根>/skills/4-code/7-code-coverage-skill/scripts/tool-ir-extract.py --code-root <code_root> --series <series> --init <code_root>/src/game_<series>/<game>_server/game_init.cpp --module-dir xtemp/<module> --check-state --gate`
   （init 不在该路径时先探测实际 `game_init.cpp`，再传 `--init`，禁止臆造路径。）
   同一 state 被两个 `CreateStep<T>` 占用时，`DragonMah::AddStep` 会析构前一个 Step（use-after-free）；发现即按基座语义改 `GetStateEnum` 或派生基类，禁止带病编译。
   本步不写运行记录，不跑 `tool-common-phase-gate.py`。分析报告、编译证据、覆盖率、质量报告要等第 3 步 `code-skill` 的分析与覆盖率完成才存在；写码未完成时禁止用缺这些产物判失败。
5. **最后随机回归（第 3 步 `code-skill` 成功且 Step state 通过后，server lane 且存在 `{code_root}/proj_win32/simulator/automation/run_random_loop.py` 时）**：
   `py -3 {code_root}/proj_win32/simulator/automation/run_random_loop.py --game <game> --times 10 --build`
   每轮 exit 0、日志出现“游戏流程执行完毕”、无 `LOGE/ERROR/达到最大帧数`；任一轮失败即停，修好前不得进入收口。
6. 收口：lane 含 server 时，回归完成后按本次实际端别收口。不生成 `metrics_code.json`。主流程 `/xc-flow` 的 `--lane` 是 `server|client|both|three` 或逗号组合，没有 `auto`，缺省 `three`。`three` 在本阶段只收服务端和客户端。
   - `server` 或 `client`：本端检查技能已经 `stage-run mark --lane <lane>` 并 `phase-gate --lane <lane> --set-phase`。本次只有这一端的开始记录时，该命令写全局 `implemented`。另一端也已开始时，只写本端 `lane_done`。记录已在就不要再跑。缺 `runtime/lane_done/4-code.<lane>.json` 时才补跑这两条。
   - `both` 或 `three`：不要 `stage-run mark --lane both`，不要重跑服务端或客户端检查。各端只写自己的 `runtime/lane_done/4-code.<lane>.json`。主流程只跑 `py -3 <技能包根>/xc/tools/common/tool-common-phase-gate.py --module <module> --stage 4-code --lane <lane> --set-phase --clear-stale`。这条命令只核两端记录，都有效才写 `implemented`；缺任一端就停，不补跑该端检查。红则读 `runtime/phase_gate/4-code.md`。
   `summary` 前对 `4-code/reports/coverage_report.md`、`4-code/reports/quality_report.md`、`4-code/runtime/compile_evidence.md` 逐项
   `py -3 <技能包根>/xc/tools/common/tool-common-run-manifest.py link --module-dir xtemp/<module> --stage 4-code --artifact <相对路径>`；最后 `py -3 <技能包根>/xc/tools/common/tool-common-run-manifest.py summary --module-dir xtemp/<module> --stage 4-code`。
7. **人工验收（可选，冻结下一轮基线；identity 在 phase-gate 输出与 `runtime/phase_gate/<stage>.md` 可见）**：确认交付后运行
   `py -3 <技能包根>/xc/tools/common/tool-common-baseline-accept.py --module-dir xtemp/<module> --reviewer <name>`；
   工作区不干净时拒绝，`--allow-dirty` 只用于试点并写 `unverified`。未运行则 identity 保持 unverified。
    能力清单优先读 `<module>/2-arch/runtime/baseline_manifest.yaml`，缺则回落 `xtemp/stable/<series>/<module>/baseline_manifest.yaml`，再缺回落 `<module>/1-spec/runtime/baseline_manifest.yaml`。
    人工阶段是回修起点：确认交付时若发现缺口，从缺口所在阶段起重新交卷，不在此前的自动执行中回修上游。

## 约束

- 本端若已由可视化 CMD 打开：重派或续跑禁止执行 `opencode run` / `opencode.CMD run`（含 `-s`、`--session`、`--format json`，以及把输出收进当前工具）。只能在原来的 CMD 里续跑，或再开一个可视化 CMD。开不出来就停并报告。
- 禁止以会话容量、上下文长度、承载体量、剩余步骤数量为由停止或汇总。禁止建议新开会话、换会话，或让用户用 `/xc-flow --from` 接着跑。禁止用「未伪造完成标记」「如实汇总」代替继续执行。本阶段 phases 未跑完必须继续下一条。只有闸门失败才停
- 不改 1-spec、2-arch、3-design 已落下的任何产物和快照；不改子 skill 正文。前面阶段的闸门不通过时只报告，不回头重跑，也不回修 3-design/2-arch，不改那些产物或流程；输入缺口写 `4-code/runtime/blockers.md` 后停，不自动回跑上游
- 写码阶段不编译、不生成 pb；CMake/version/proto 发布统一放在 6-code 构建准备（写码完成后）再处理。
- 禁止用 PowerShell here-string / `Set-Content` 写 C++ 或 md；改用编辑工具或 Python 脚本。
- 写入路径从 `<code_root>` 拼，禁止手写绝对路径；写前先 `Test-Path` 父目录，禁止在外部目录建平行树。
- 不硬编码 profile 章节；禁止把整本 design/hld 贴进子任务

## 输出

- 必需交接：`4-code/runtime/code_ownership.yaml`、`4-code/reports/coverage_report.md`、`4-code/reports/quality_report.md`、`4-code/runtime/compile_evidence.md`
- 仅当代码改动涉及概要（协议、配置、流程、番型、双端定义）时另写 `4-code/reports/arch_delta.md`。没有差异不要建这个文件，也不要另写对比账本
- 报告/审计：`4-code/runtime/existing_code_check.md`、`4-code/runtime/compile_escalation.md`（readonly 升级时）
- 可重建：`4-code/runtime/existing_code_hashes.json`（写码前快照）、`runtime/phase_gate/4-code.*`
- 归属：`code_ownership.yaml` 为唯一权威（`writable` / `readonly`）；`readonly` 改动一律 `upstream_blocked`，`code_auth_allow.yaml` 不豁免
- 授权：仅 `writable` 文件改前写 `4-code/runtime/code_auth_allow.yaml`（path/action/evidence，可选 module/run_id）；readonly 不接受 waiver
- 快照：写码前 `--snapshot`；缺快照/损坏/旧空 `{}` 判失败；重建基线只能 `--force --reason` 并留证
