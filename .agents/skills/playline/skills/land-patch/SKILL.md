---
name: land-patch
user-invocable: true
description: "`land-source` 的别名命令（历史命名 land-patch）：参数与执行流程完全一致，见 land-source.md。"
---

> DSH：本技能可单独调用。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把工作区联接目录、`.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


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
