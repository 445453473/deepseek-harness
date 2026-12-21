---
name: 5-test-rule
user-invocable: true
description: "5-test-rule：对游戏逻辑做规则回放测试。闸门：phase 必须为 implemented，且测试设计已 specified。"
---

> DSH：本技能可单独调用。技能包根是本文件向上两级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


## 调用

```text
5-test-rule --module <module>
```

`--module` 缺省读 `change.yaml.game_info.game_id`。只读 `doc/xc_spce_info.json` 确认身份；缺失或不一致时停止。

## 执行

1. 闸门：`py -3 <技能包根>/xc/tools/common/tool-common-check-phase.py implemented`（非 0 则停在 5-test-rule，原样报告闸门输出。禁止重跑上一阶段以及更早的阶段，禁止修改前面流程已经落下的全部产物）
2. 设计面：`profile.common.lanes.test: false`（如 zipai）时本阶段不跑——报告「测试设计 lane 已关闭」并停止，不伪造 specified。`test: true`（如 mahjong）时运行 `python3 <技能包根>/xc/tools/xc-test/cli.py check --module <module>`；`3-design/runtime/test/7-check/status.json` 未到 specified 则停，先回到 `3-design-detail --lane test`（或 `--lane three`）补测试设计。只读 `3-design/test/` 与 `3-design/runtime/test/`。
3. 运行开始：`stage-run start` 与 `run-manifest create` 之后，读取 `skills/5-test-rule/test-rule-skill/SKILL.md` 并执行（`flow.yaml` → `gamelogic`；`flow-gamelogic.yaml` 只挂 `test-gamelogic-rule-skill`）。子技能都在本目录下，按文件路径读取。由该卡按**线头波次**派 `gamelogic/` 下 1→7（**env→so-prep 各一次**；每波 `check`→`schedule.wave_pool`，`repair`∥`execute` 同波派工；全过再 `promote`）；`fan-regen` 不进 flow。也可走 `xc/tools/workflows/test-rule/05-test-rule.js`。测试循环只写 `xtemp/<module>/5-test-rule/`：人读 `1-env/`、`2-so/`、`3-data/`、`4-fixtures/`、`5-run/`、`6-fixed/`、`7-kb-evolve/`；机读 `5-test-rule/runtime/`。开轮前 `replay_ready` 硬缺（L0–L9，见 `1-test-env-skill`）可驱动 `fixcode` 补通道；`soft` 不挡过闸；波次里的 `repair` 只改用例，不改 Logic。程序缺陷等循环结束后再移交。SO 权威只在 `5-test-rule/2-so/`，不默认镜像到 `OUTPUT_ROOT`。
4. 收口：`py -3 <技能包根>/xc/tools/common/tool-common-stage-run.py mark --stage 5-test-rule --module-dir xtemp/<module>`；`summary` 前先在 `5-test-rule/2-so/` 找到实际的 `lib*-debug-Logic*.so`，再对该具体相对路径、`5-test-rule/runtime/state.json`、`5-test-rule/5-run/report.md` 逐项 `py -3 <技能包根>/xc/tools/common/tool-common-run-manifest.py link --module-dir xtemp/<module> --stage 5-test-rule --artifact <相对路径>`；最后 `py -3 <技能包根>/xc/tools/common/tool-common-run-manifest.py summary --module-dir xtemp/<module> --stage 5-test-rule`。本阶段不写 phase。
5. 阶段开始后任一步失败或中止，运行 `py -3 <技能包根>/xc/tools/common/tool-common-stage-run.py fail --stage 5-test-rule --module-dir xtemp/<module> --result <failed|aborted|partial> --step <步骤> --reason <原因>`；记录失败不替代原退出结果。

## 约束

- 禁止以会话容量、上下文长度、承载体量、剩余步骤数量为由停止或汇总。本阶段 phases 未跑完必须继续下一条。只有闸门失败才停
- 不改 1-spec、2-arch、3-design 已落下的任何产物
- 测试循环只写 `5-test-rule/`。用例问题在循环里改场景。程序缺陷只记报告，循环里不调用 `fixcode`，不改 Logic 源码
- 设计规格仍只在 `3-design/test/` 与 `3-design/runtime/test/`。测试循环读 `3-design` 与 `5-test-rule`
- 开轮 SO 由 so-prep 复用 `4-code/runtime/build_context` 已有产物；没有才编译一次
- 开轮前 `1-env` 通道缺项、以及循环结束后程序缺陷，均可移交 `fixcode` 改服务端 Logic。改完必须再 `env`（`replay_ready` 过）→ `so-prep --rebuild` 覆盖 `5-test-rule/2-so/`，用已有用例复验。不重开造数，不改 1-spec、2-arch、3-design
- 禁止用结算 Oracle demo 或人工金样流程代替本阶段游戏逻辑回放
