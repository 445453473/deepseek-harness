---
name: 5-test-run-skill
description: 回放 4-fixtures → 5-run/ 与 state；只执行与汇总。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 5-test-run-skill

规则索引：`../test-gamelogic-rule-skill/references/rules.md`（执行态、fix_attempt）。
前置：`fixture_ready`；SO 只认 `replay-table/2-so/` 下 debug Logic `.so`（或 `--so`；缺省时也可认 `1-so/`）。节点图：`references/yaml/run.yaml`。

## 判断（Agent）

无。

## 脚本

```bash
py -3 <技能包根>/scripts/xc-test/cli.py run --module <module> --stage <stage_id> [--so <so>] [--case <case_id>]
py -3 <技能包根>/scripts/xc-test/cli.py run --module <module> --regression [--stage <stage_id>] [--so <so>]
py -3 <技能包根>/scripts/xc-test/cli.py record --module <module> --stage <stage_id> --results <results.json>
py -3 <技能包根>/scripts/xc-test/cli.py report --module <module>
```

- 证据：`5-run/replay/`；汇总：`run-result.json` / `state.json` / `report.md`。
- `passed`：正式 SO（debug 计 formal）+ `live_run=true`；temp / `live_run=false` 不计。
- `fix_attempt`：仅 `case_defect` 计次（用例自修）；程序类不计。达 `FIX_LIMIT=10` → 入报告队列跳过，不挡整轮。程序缺陷汇总见 `harness/program-defects.json`；未清时 `check` 会出 `[outer]`，run 成功不是整轮收工信号。
- 外环复验：复用已有 fixtures 走 `run --rerun`（不默认重造 fixtures）。
- `no_window` + `absent`：目标座未出现在该步认领广播 = 未提供该操作（通过）；勿当 `seat_missing` 假红（下家弃牌本家不在认领集）。
- 跟 `check` → `schedule.wave_pool`：只跑本波 `kind=execute` 且 `action=run`（含 KB 批 failed 仍有 case `not_run`）。`kind=repair` 不走本 skill（走 6-test-fixed）。B 阶：`requires` 上游未终态不跑；上游已卡死/耗尽/handed_off 可跑（摘要会标上游卡死）。A⊥B：旁路失败不挡本侧。
- 读任务行：认 `[execute] run --module … --stage <id>`；`--stage` 只跟阶段 id。说明另起一行。
- 同波可连做 wave_pool 里多条 execute/run（A∥B），再由编排 `check` 进入下一波。不要另写总控脚本把整条管线跑完。
- KB 批：整阶回放，用例间无先后；一案 failed **不**冻同批其余 `not_run`。`confirm_block` **不是** run 门闩，只在全绿 `promote` 写回时约束。
- FAN `settlement_full`：有胡即过；`fan_ids` / `point` / `score` 表字段对拍本阶段 skip。无 settlement / 流程未完成 → 仍 fail。有胡通过后仍要把「改什么」对上 Action；对不上走 `6-test-fixed`。

## 产物

| 面 | 路径 |
| --- | --- |
| 人读 | `replay-table/{PLAN.md,regression.yaml,5-run/report.md}` |
| 机读 | `replay-table/runtime/{state.json,5-run/...}` |

## 禁止

- 禁止改 `blueprint/**` 或业务码让回放变绿。
- 禁止把 blocked / temp SO / `live_run=false` 计通过。
