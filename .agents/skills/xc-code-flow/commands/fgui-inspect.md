---
description: "查看 FairyGUI 工程结构"
---

检查 FairyGUI 工程：$1

执行：

!`node host-tools/runtime/fairygui-tools.mjs inspect "$1"`

整理执行结果，重点输出：

- Project 路径 / ID / Type / Version
- Packages 总数与资源统计（Images / Sounds / Fonts / MovieClips / Components / DisplayObjs / Gears / Controllers / Transitions）
- 各 package 详情（名称 / id / img / snd / font / comp 数量）
- 工程整体结构概览
