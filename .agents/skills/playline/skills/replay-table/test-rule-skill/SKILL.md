---
name: test-rule-skill
description: 串联 replay-table gamelogic 端：按 flow.yaml 在当前会话执行。用于 replay-table、规则测试。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# test-rule-skill

读 `references/yaml/flow-gamelogic.yaml` 的 `phases[]`。`flow.yaml` 把 `gamelogic` 做成 `mode: parallel` + `runner: main`，由当前会话执行。

端内**唯一 phase** 是 `test-gamelogic-rule-skill`（`runner: main`）：env→so-prep 各一次后进入**线头波次环**——每波 `check`→读 `schedule.wave_pool`，`repair`∥`execute` 跨线同波派工，写回后再 check；全过才 promote。1→7 叶子在 `gamelogic/`，由该卡按波次派 `subagent`；`fan-regen-skill` 不进 flow。由当前会话按波次派叶子，不另开外部编排脚本。

## 调用

```text
test-rule-skill [--lane auto|gamelogic] [--phase test-gamelogic-rule-skill]
```

--module 只读 run/change.yaml.game_info.game_id。`--lane` 缺省 `auto` → `gamelogic`。

当前会话读取 `references/agents/lane-orchestrator.md` 和 `flow-gamelogic.yaml` 执行。`--phase` 只接受本端 `phases[]` 里的编排卡名。禁止启动 `run_test_rule.py`，由当前会话执行。

## 端内串联

| `--lane` | yaml |
| --- | --- |
| `gamelogic` | `references/yaml/flow-gamelogic.yaml` |

缺省入口路径：`skills/{skill}`（见 `references/agents/lane-orchestrator.md`）。

## Runner 执行（强制）

- **严格按 `flow-gamelogic.yaml` 的 `runner: main` 执行编排卡**，再由编排卡按循环派 1→7；禁止把 1→7 当成 flow phases 线性跑完。
- DSH 里叶子由当前会话派 `subagent`。由当前会话派叶子。

## 禁止

调度器不读 publish / rules / input 正文。
禁止在 `flow-gamelogic.yaml` 再登记 1→7 叶子 phases。
产物只认 `run/<module>/replay-table/`；同名出现在 `run/` = 写飞，不算完成。
