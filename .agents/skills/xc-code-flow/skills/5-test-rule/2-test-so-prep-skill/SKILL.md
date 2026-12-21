---
name: 2-test-so-prep-skill
description: 按 1-env 的 so_action 调度编译/拷贝到 2-so。职责仅编译调度；回放通道验收归 1-env。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# 2-test-so-prep-skill

规则索引：`../test-gamelogic-rule-skill/references/rules.md`。前置：`1-env` 已过（`replay_ready` + host）。`resolve_so` 只认 `2-so/` 下 debug Logic `.so`（或 `--so`；缺省时也可认 `1-so/`）。

## 判断（Agent）

- 读 `runtime/1-env/status.json` 的 `so_action`：
  - `skip`：权威 `2-so/` 已有且指纹未变 → 本步可记完成，不必再编。
  - `copy`：从 4-code build_context 拷到 `2-so/`。
  - `compile`：调 4-code docker 编译一次再拷。
- **fixcode 改完 Logic 之后（外环复验）**：必须 `--rebuild` 强制再编并覆盖 `2-so/`，禁止只拷已有 SO。见编排「自循环主轴」。

## 脚本 / 动作

```text
python3 <技能包根>/xc/tools/xc-test/cli.py so-prep --module <module> [--game-id <id>] [--up]
# 仅拷、禁止编译：
python3 <技能包根>/xc/tools/xc-test/cli.py so-prep --module <module> --reuse-cache
# fixcode 改完 Logic 后必用（覆盖 2-so）：
python3 <技能包根>/xc/tools/xc-test/cli.py so-prep --module <module> --rebuild
```

默认尊重 env 的 `so_action`（`skip` 时直接成功返回已有 SO）。`--rebuild` 无视 skip/copy 强制编译。

## 产物

| 面 | 路径 |
| --- | --- |
| 权威（跑测） | `<module>/5-test-rule/2-so/<lib…-debug-Logic…>.so` |
| 编译上下文 | `<module>/4-code/runtime/build_context/` |
| 可选镜像（仅 `--publish`） | `OUTPUT_ROOT/<game>/requirements/5-test-rule/2-so/` |

## 禁止

- 禁止 env 未过时宣称 so-prep 完成。
- 禁止 fixcode 改完 Logic 后仍用默认 so-prep（只拷已有 SO）冒充已刷新。
- 禁止另开 5-test-rule 编译上下文。
