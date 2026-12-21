---
name: flow-progress-skill
description: 查看和排查现有流程进度面板；用于流程面板、Todo 面板、步骤状态和交卷证据。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# flow-progress-skill

横切面板使用与排查，不进入阶段流程。本 skill 无 `scripts/`。

## 使用

1. 在 OpenCode 中执行 `/xc-flow`，流程实际启动后查看会话侧栏的「流程进度」。单独的阶段命令不挂载面板。步骤顺序来自对应阶段的 `flow.yaml` / `flow-<lane>.yaml`。
2. 双端主会话显示公共步骤及各端阶段汇总；端会话显示本端步骤。单端会话显示公共阶段及本端步骤。
3. 侧栏只显示阶段和 flow 里的大步骤。命令、脚本、子任务这些细行不占侧栏，点开该步骤后在详情里看；有子会话时按 Enter / O 打开，Esc / Q 返回。统一日志不因侧栏精简而少记。
4. 步骤完整交卷由执行者核对后调用 `flow_step_receipt` 记录；阶段完成以对应聚合闸门为准。计时结束、脚本单项成功或子任务返回不代表整步通过。
5. 执行期间每完成一步即时调用 `flow_step_receipt` 并更新 Todo 与「流程进度」，禁止收尾一次性补登；单步用独立命令，禁止复合命令。

## 排查

- `plugins/index/` 是唯一插件包。根上的 `index.js` 装配全部功能；`tui.tsx` 和 `gui-experimental.js` 只转发给流程进度界面，这三份按文件名分别加载，不能合成一个。进度实现在 `flow-progress/`：`model.mjs` 管理快照，`server/` 做服务端装配。OpenCode 不扫描功能子目录。无需 `tui.json`。桌面窗口不加载 `tui.tsx`。
- 运行快照位于 `.opencode-workflows/flow-progress/<runId>/<session>.json`；按实际运行 ID 和会话查看，缺失或未启动时不推断状态。
- 「已执行·待校验」和「待确认」不是通过；阶段闸门通过也不代表每个步骤已有单独交卷证据。面板显示与原闸门不一致时，以阶段实际结果和证据核对。
- 面板快照与统一日志独立，`runId` 不等同日志 `pipeline_id`；日志排查使用 `../flow-log-skill/SKILL.md`。
- 面板加载失败查 OpenCode 中的「流程进度」报错及注册配置；不手改快照伪造完成，也不以面板异常改变原流程结果。
