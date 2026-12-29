---
name: flow-progress-skill
description: 查看和排查现有流程进度面板；用于流程面板、Todo 面板、步骤状态和交卷证据。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# flow-progress-skill

横切面板使用与排查，不进入阶段流程。本 skill 无 `scripts/`。

## 使用

1. 在 DSH 中执行 `/playline`，流程实际启动后用 `todo_write` 维护当前会话任务列表。步骤顺序来自对应阶段的 `flow.yaml` / `flow-<lane>.yaml`。
2. 双端主会话显示公共步骤及各端阶段汇总；端会话显示本端步骤。单端会话显示公共阶段及本端步骤。
3. 侧栏只显示阶段和 flow 里的大步骤。命令、脚本、子任务这些细行不占侧栏，点开该步骤后在详情里看；有子会话时按 Enter / O 打开，Esc / Q 返回。统一日志不因侧栏精简而少记。
4. 步骤完整交卷由执行者核对后调用 `tool-common-flow-log.py emit` 记录；阶段完成以对应聚合闸门为准。计时结束、脚本单项成功或子任务返回不代表整步通过。
5. 执行期间每完成一步即时调用 `tool-common-flow-log.py emit` 并调用 `todo_write` 更新任务列表，禁止收尾一次性补登；单步用独立命令，禁止复合命令。

## 排查

- 进度以当前会话 `todo_write` 列表、阶段闸门和 `run/logs/` 为准。DSH 不加载旧插件包。
- 运行快照位于 `run/logs/flow-progress/<runId>/<session>.json`；按实际运行 ID 和会话查看，缺失或未启动时不推断状态。
- 「已执行·待校验」和「待确认」不是通过；阶段闸门通过也不代表每个步骤已有单独交卷证据。面板显示与原闸门不一致时，以阶段实际结果和证据核对。
- 面板快照与统一日志独立，`runId` 不等同日志 `pipeline_id`；日志排查使用 `../flow-log-skill/SKILL.md`。
- 面板加载失败查 DSH 中的「流程进度」报错及注册配置；不手改快照伪造完成，也不以面板异常改变原流程结果。
