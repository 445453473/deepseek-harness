---
name: flow-log-skill
description: 查询、接入和排查双端统一流程日志；用于日志目录、任务输出、采集缺口、锁超时和暂存恢复。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# flow-log-skill

先读 `references/flow-log-spec.md`。日志只记录实际可观察的事实，不改变业务结果或闸门。

## 查询

入口为 `xc/tools/common/tool-common-flow-log.py`；Windows 用 `py -3`，macOS 用 `python3`。

1. 显式指定 `--module-dir`；用 `list` 查流程 ID，不按文件时间猜。
2. 指定 `--pipeline-id`，用 `summary` / `report` 查阶段与任务，`show` 可加 `--stage` / `--lane` / `--status` / `--task-id`。
3. 任务输出用 `output --task-id <id> --channel stdout|stderr`；运行中索引定期刷新，也可用 `refresh-stage-index` 手动刷新。
4. 缺事件用 `audit`；暂存未恢复用 `recover` 后再 `audit`；锁超时先查 `diagnostics`，无诊断数据如实报告。
5. 日志采集关闭或缺会话/流程上下文时，`wave-start` / `wave-end` / `flow_step_receipt` 可能报错；不得因此阻断业务流程，记录「未采集」后继续，禁止伪造波次或回执。

日志位于 `xtemp/logs/<game_id>/<pipeline_id>/`，与模块目录并列；各阶段索引和任务输出以 `flow_index.yaml` 及事件引用为准。`summary` 只查询，`report` 会写 `summary.md`。

## 接入与边界

- 开关、身份、脱敏、恢复和诊断按规范执行；关闭采集不关闭流程身份、计时或返工限次。
- 状态缺失或未采集时标明 `unknown` / `partial` / `unavailable`；未归属波次的日志目录用 `unassigned`，不猜来源；日志异常不改变原任务结果。
- 每个子步骤用独立命令执行，禁止复合命令；每批按规范 `wave-start` / `wave-end`，步骤完成调用 `flow_step_receipt` 并同步推进 Todo 与「流程进度」，禁止收尾一次性补登。
- 不复制敏感原文，不手动删除队列、锁或索引来消除告警；需要修改实现时先按现有治理规则检查和验证。
- 运行中禁止移动、改名或删除 `runtime/logs`。日志留在原目录。
- 流程进度面板使用独立快照；其 `runId` 与日志 `pipeline_id` 不可直接等同。面板使用和排查见 `../flow-progress-skill/SKILL.md`。
