---
name: fgui-inspect
user-invocable: true
description: "查看 FairyGUI 工程结构"
---

> DSH：本技能可单独调用。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把工作区联接目录、`.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


检查 FairyGUI 工程：$1

执行：

!`node host-tools/runtime/fairygui-tools.mjs inspect "$1"`

整理执行结果，重点输出：

- Project 路径 / ID / Type / Version
- Packages 总数与资源统计（Images / Sounds / Fonts / MovieClips / Components / DisplayObjs / Gears / Controllers / Transitions）
- 各 package 详情（名称 / id / img / snd / font / comp 数量）
- 工程整体结构概览
