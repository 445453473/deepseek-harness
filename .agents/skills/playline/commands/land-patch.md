---
description: "`land-source` 的别名命令（历史命名 land-patch）：参数与执行流程完全一致，见 land-source.md。"
---

# land-patch

> 本命令是 `land-source` 的别名，仅为兼容历史命名保留。**完整定义以 [land-source.md](land-source.md) 为准**，本文件不复述内容，避免两处漂移。

## 使用方式

参数、执行步骤、报告产物、约束，全部照搬 `land-source`：

```text
land-patch --module <module> [--profile <profile>] [--lane auto|server|client|both]
             [--range <task_range>] [--rewrite] [--series <series>]
```

等价于：

```text
land-source --module <module> [--profile <profile>] [--lane auto|server|client|both]
                 [--range <task_range>] [--rewrite] [--series <series>]
```

执行时按 `land-source.md` 的「执行」「报告」「约束」三节原样进行，不做任何参数或行为上的差异化处理。
