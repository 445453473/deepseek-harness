---
description: "`6-code-implement` 的别名命令（历史命名 xf-implement）：参数与执行流程完全一致，见 06-code-implement.md。"
---

> DSH：本文件是编排正文，不是独立 skill。禁止再 `skill` 加载 OpenCode 旧名。由对应 `commands/*.md` 确认参数后 `read` 本文件。脚本 cwd = 本技能 `resourceBase.path`。派发用 DSH `subagent` / `subagent_fork`。

# xf-implement

> 本命令是 `6-code-implement` 的别名，仅为兼容历史命名保留。**完整定义以 [06-code-implement.md](06-code-implement.md) 为准**，本文件不复述内容，避免两处漂移。

## 使用方式

参数、执行步骤、报告产物、约束，全部照搬 `6-code-implement`：

```text
xf-implement --module <module> [--profile <profile>] [--lane server|client|both]
             [--range <task_range>] [--rewrite] [--series <series>]
```

等价于：

```text
6-code-implement --module <module> [--profile <profile>] [--lane server|client|both]
                 [--range <task_range>] [--rewrite] [--series <series>]
```

执行时按 `06-code-implement.md` 的「执行」「报告」「约束」三节原样进行，不做任何参数或行为上的差异化处理。
