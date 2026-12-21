---
name: test-rule-skill
description: 串联 5-test-rule gamelogic 端：按 flow.yaml 以 cmd 拉起端会话。用于 5-test-rule、规则测试。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# test-rule-skill

读 `references/yaml/flow-gamelogic.yaml` 的 `phases[]`。`flow.yaml` 把 `gamelogic` 做成 `mode: parallel` + `runner: cmd`（单端也保留此结构），开一个独立会话根。

端内**唯一 phase** 是 `test-gamelogic-rule-skill`（`runner: main`）：env→so-prep 各一次后进入**线头波次环**——每波 `check`→读 `schedule.wave_pool`，`repair`∥`execute` 跨线同波派工，写回后再 check；全过才 promote。1→7 叶子在 `gamelogic/`，由该卡与 `xc/tools/workflows/test-rule/05-test-rule.js` 按波次派；`fan-regen-skill` 不进 flow。

## 调用

```text
test-rule-skill [--lane auto|gamelogic] [--phase test-gamelogic-rule-skill] [--opencode-bin <path>] [--dry-run]
```

--module 只读 change.yaml.game_info.game_id。`--lane` 缺省 `auto` → `gamelogic`。

`opencode` / `cmd`：不带 `--phase` 按 yaml 启动所选端；`--phase` 只接受本端 `phases[]` 里的编排卡名。单叶子重跑走编排卡/CLI/`05-test-rule.js`，不经本 flow 的 `--phase`。端内校验通过后写 `lane-gamelogic.done`（内容 `0`）。可视化终端启动失败即失败停止，**禁止**降级为后台 `opencode run`。

```bash
python3 <技能包根>/skills/5-test-rule/test-rule-skill/scripts/run_test_rule.py \
  [--lane gamelogic] \
  [--phase test-gamelogic-rule-skill] \
  [--opencode-bin "$OPENCODE_BIN"] \
  [--dry-run]
```

CLI 默认 `cmd`；未在 PATH 时用 `--opencode-bin` / `OPENCODE_BIN`。日志：`xtemp/<module>/5-test-rule/.orchestration/<run-id>/`

## 端内串联

| `--lane` | yaml |
| --- | --- |
| `gamelogic` | `references/yaml/flow-gamelogic.yaml` |

缺省入口路径：`skills/{skill}`（见 `references/agents/lane-orchestrator.md`）。

## Runner 执行（强制）

- **严格按 `flow-gamelogic.yaml` 的 `runner: main` 执行编排卡**，再由编排卡按循环派 1→7；禁止把 1→7 当成 flow phases 线性跑完。
- 工作流等价入口：`xc/tools/workflows/test-rule/05-test-rule.js`（STEP_SKILL 指向 `gamelogic/` 下叶子）。

## 禁止

调度器不读 publish / rules / input 正文。
禁止在 `flow-gamelogic.yaml` 再登记 1→7 叶子 phases。
产物只认 `xtemp/<module>/5-test-rule/`；同名出现在 `xtemp/` = 写飞，不算完成。
