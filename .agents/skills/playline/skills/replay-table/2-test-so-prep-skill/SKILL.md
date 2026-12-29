---
name: 2-test-so-prep-skill
description: 按 1-env 的 so_action 调度编译/拷贝到 2-so。职责仅编译调度；回放通道验收归 1-env。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 2-test-so-prep-skill

规则索引：`../test-gamelogic-rule-skill/references/rules.md`。前置：`1-env` 已过（`replay_ready` + host）。`resolve_so` 只认 `2-so/` 下 debug Logic `.so`（或 `--so`；缺省时也可认 `1-so/`）。

## 判断（Agent）

- 读 `runtime/1-env/status.json` 的 `so_action`：
  - `skip`：权威 `2-so/` 已有且指纹未变 → 本步可记完成，不必再编。
  - `copy`：从 land-source build_context 拷到 `2-so/`。
  - `compile`：调 land-source docker 编译一次再拷。
- **fixcode 改完 Logic 之后（外环复验）**：必须 `--rebuild` 强制再编并覆盖 `2-so/`，禁止只拷已有 SO。见编排「自循环主轴」。

## 脚本 / 动作

```text
py -3 <技能包根>/scripts/xc-test/cli.py so-prep --module <module> [--game-id <id>] [--up]
# 仅拷、禁止编译：
py -3 <技能包根>/scripts/xc-test/cli.py so-prep --module <module> --reuse-cache
# fixcode 改完 Logic 后必用（覆盖 2-so）：
py -3 <技能包根>/scripts/xc-test/cli.py so-prep --module <module> --rebuild
```

默认尊重 env 的 `so_action`（`skip` 时直接成功返回已有 SO）。`--rebuild` 无视 skip/copy 强制编译。

## 产物

| 面 | 路径 |
| --- | --- |
| 权威（跑测） | `<module>/replay-table/2-so/<lib…-debug-Logic…>.so` |
| 编译上下文 | `<module>/land-source/runtime/build_context/` |
| 可选镜像（仅 `--publish`） | `OUTPUT_ROOT/<game>/requirements/replay-table/2-so/` |

## 禁止

- 禁止 env 未过时宣称 so-prep 完成。
- 禁止 fixcode 改完 Logic 后仍用默认 so-prep（只拷已有 SO）冒充已刷新。
- 禁止另开 replay-table 编译上下文。
