---
name: fgui-inspect
user-invocable: true
description: "查看 FairyGUI 工程结构"
---

> DSH：本技能可单独调用。技能包根是本文件向上两级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


检查 FairyGUI 工程：$1

执行：

!`node host-tools/runtime/fairygui-tools.mjs inspect "$1"`

整理执行结果，重点输出：

- Project 路径 / ID / Type / Version
- Packages 总数与资源统计（Images / Sounds / Fonts / MovieClips / Components / DisplayObjs / Gears / Controllers / Transitions）
- 各 package 详情（名称 / id / img / snd / font / comp 数量）
- 工程整体结构概览
