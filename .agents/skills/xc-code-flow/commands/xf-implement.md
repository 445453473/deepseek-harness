---
description: "`6-code-implement` 的别名命令（历史命名 xf-implement）：参数与执行流程完全一致，见 6-code-implement.md。"
---

# xf-implement

> 本命令是 `6-code-implement` 的别名，仅为兼容历史命名保留。**完整定义以 [6-code-implement.md](6-code-implement.md) 为准**，本文件不复述内容，避免两处漂移。

## 使用方式

参数、执行步骤、报告产物、约束，全部照搬 `6-code-implement`：

```text
xf-implement --module <module> [--profile <profile>] [--lane auto|server|client|both]
             [--range <task_range>] [--rewrite] [--series <series>]
```

等价于：

```text
6-code-implement --module <module> [--profile <profile>] [--lane auto|server|client|both]
                 [--range <task_range>] [--rewrite] [--series <series>]
```

执行时按 `6-code-implement.md` 的「执行」「报告」「约束」三节原样进行，不做任何参数或行为上的差异化处理。
