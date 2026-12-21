---
name: 3-design-detail
user-invocable: true
description: "3-design-detail：按 lane 并行 cmd 生成详细设计，并完成测试设计到 specified。闸门：phase 必须为 architected。"
---

> DSH：本技能可单独调用。技能包根是本文件向上两级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


## 调用

```text
3-design-detail --module <module> [--profile <profile>] [--lane auto|server|client|test|both|three|server,test] [--atoms "<原卡ID>,<原卡ID>"]
```

`--module` 缺省读 `change.yaml.game_info.game_id`。
`--atoms` 可选；传入时只重跑受影响 type，缺省走全量。
`--profile` 缺省读 `change.yaml.project_profile`。
先解析用户完整请求中的端别意图：用户明确只要服务端和客户端时选 `both`；三端选 `three`；只说某一端选 `server`、`client` 或 `test`；「测试端和服务端」这类组合写成 `server,test`。不要忽略命令后的自然语言。未指定端别时读 `profile.common.lanes`（缺省键算启用）：server、client、test 都启用则解析成 `three`，并让 stage-run、manifest、`run_design_detail.py` 都传 `--lane three`。禁止把未指定端别写成 `both`。`test: false` 时解析成 `both` 或唯一启用的一端，且不能选测试端或三端。显式 `--lane` 与明确意图冲突，或意图无法确定时停止并说明，不启动阶段；所选端被 profile 关闭则停止。后续步骤传这个解析结果，不传 `auto`。
不跑参考对照，不写 `reference_parity.md`。

## 执行

1. 闸门：`py -3 <技能包根>/xc/tools/common/tool-common-check-phase.py architected`（非 0 则停在 3-design，原样报告闸门输出。禁止重跑上一阶段以及更早的阶段，禁止修改前面流程已经落下的全部产物）
   （**阻断、不回退 phase**）：
2. **增量闭环**：只有显式传 `--atoms` 时才跑 `tool-common-inc-affected.py`；未传直接走全量。
   `py -3 <技能包根>/xc/tools/common/tool-common-inc-affected.py --module-dir xtemp/<module> --atoms <atoms>`，
   读 `runtime/affected.json` 的 `types`；按 `types` 顺序逐个执行 `design-detail-skill --phase <type>`（串行、不并行），再进收口；禁止只生成清单就结束。
3. 运行开始：`py -3 <技能包根>/xc/tools/common/tool-common-stage-run.py start --stage 3-design --lane <lane> --module-dir xtemp/<module>`；再 `py -3 <技能包根>/xc/tools/common/tool-common-run-manifest.py create --module-dir xtemp/<module> --stage 3-design --lane <lane>`；再读取 `skills/3-design-detail/design-detail-skill/SKILL.md` 并执行，透传参数。子技能都在本目录下，按文件路径读取。`flow.yaml` 将 `server` / `client` / `test` 做成 `mode: parallel` + `runner: cmd`；测试设计走 `flow-test.yaml`（1-source→7-check），与双端详设并行，禁止在 skill 完成后再串行重跑一遍。严格按 skill 步骤调用执行，直到成功。解析后端别是 `both`、`three` 或逗号组合且在 Windows：执行 `py -3 <技能包根>/skills/3-design-detail/design-detail-skill/scripts/run_design_detail.py --lane <lane> --detach`。启动成功后只执行一次同脚本 `--wait <编排目录>`，由该进程阻塞到 `result.json` 写出或编排器退出。禁止主会话循环读取 `result.json`、`lane-*.done`、PID 或进程命令行。这次等待被用户打断时，先结束等待，再执行同脚本 `--stop <编排目录>`。单端不加 `--detach`，这一次脚本调用自己阻塞到结束。脚本见到所选端 `lane-*.done` 即继续，无需等关 TUI。含 `test` 时须到 `3-design/runtime/test/7-check/status.json` 为 specified 才算该端完成；禁止设计面写出稿或 fixtures。
4. 收口看本次实际端别。主流程 `/xc-flow` 的 `--lane` 是 `server|client|both|three` 或逗号组合，没有 `auto`，缺省 `three`。`both` 不含 test。
   - `server` 或 `client`：本端检查技能已经 `stage-run mark --lane <lane>` 并 `phase-gate --lane <lane> --set-phase`。本次只有这一端的开始记录时，该命令写全局 `detailed`。另一端也已开始时，只写本端 `lane_done`。记录已在就不要再跑。缺 `runtime/lane_done/3-design.<lane>.json` 时才补跑这两条。
   - `test`：只核测试设计 specified；不写全局 `detailed`（除非本次仅跑 test 且命令另有约定）。
   - `both` 或 `three`：不要 `stage-run mark --lane both`，不要重跑各端检查。各端只写自己的 `runtime/lane_done/3-design.<lane>.json`。主流程只跑 `py -3 <技能包根>/xc/tools/common/tool-common-phase-gate.py --module <module> --stage 3-design --lane <lane> --set-phase --clear-stale`。这条命令核 server/client 两端记录，都有效才写 `detailed`；缺任一端就停，不补跑该端检查。红则读 `runtime/phase_gate/3-design.md`。详设收口不核测试设计 specified，也不因此拦住写码。测试端自己的窗口仍要跑到 specified 才算该端完成。specified 在第 5 阶段再核。
   `summary` 前对 `3-design/server/units.yaml`、`3-design/server/dd_*.md`、`3-design/server/unit_*.md`、`3-design/test/7-check/PLAN.md`、`3-design/runtime/test/7-check/status.json` 逐项 `py -3 <技能包根>/xc/tools/common/tool-common-run-manifest.py link --module-dir xtemp/<module> --stage 3-design --artifact <相对路径>`；最后 `py -3 <技能包根>/xc/tools/common/tool-common-run-manifest.py summary --module-dir xtemp/<module> --stage 3-design`
5. 阶段开始后任一步失败或中止，运行 `py -3 <技能包根>/xc/tools/common/tool-common-stage-run.py fail --stage 3-design --module-dir xtemp/<module> --result <failed|aborted|partial> --step <步骤> --reason <原因>`；记录失败不替代原退出结果。对实际存在的本端产物登记并执行 `summary`，登记失败不改原结果。

## 约束

- 本端若已由可视化 CMD 打开：重派或续跑禁止执行 `opencode run` / `opencode.CMD run`（含 `-s`、`--session`、`--format json`，以及把输出收进当前工具）。只能在原来的 CMD 里续跑，或再开一个可视化 CMD。开不出来就停并报告。
- 禁止以会话容量、上下文长度、承载体量、剩余步骤数量为由停止或汇总。禁止建议新开会话、换会话，或让用户用 `/xc-flow --from` 接着跑。禁止用「未伪造完成标记」「如实汇总」代替继续执行。本阶段 phases 未跑完必须继续下一条。只有闸门失败才停
- 不改 1-spec、2-arch 已落下的任何产物；不写业务实现
- 测试设计只写 `3-design/test/` 与 `3-design/runtime/test/`；造数、夹具、回放留给 `5-test-rule`
- 不硬编码 profile 章节。公共契约有缺口只登记并停，不回头改 2-arch（禁止自动回跑 2-arch），也不在本阶段补造双端 PB
