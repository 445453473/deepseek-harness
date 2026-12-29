---
name: 6-test-fixed-skill
description: 用例回放失败时分类诊断；用例或映射缺陷自修；程序缺陷移交外环必修（本步不改 SO≠不修）。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 6-test-fixed-skill

**分类真源**：`references/policies/failure-classification.md`
编排指针：`../test-gamelogic-rule-skill/references/rules.md`「自循环主轴」。消费 `5-run/run-result.json` 与 `state.json`。

**波次角色**：只处理 `schedule.wave_pool` 里 `kind=repair` 的失败线头（或 `[repair]` next_steps）。与 execute 线头可同波并行（不同线）。**禁止**把 failed 线头当新阶开工重造。

## 步骤与完成条件

1. 五选一分类 + 证据 → `record --diagnosis` 接受（先判场景/回放本身，再判程序）。
2. 按类动作（下表）→ 用例类修好可 rerun；程序类写入移交（**本步不改 SO ≠ 不修**，外环同轮必修）。
3. 用例自修后 `run --rerun`（必要时 regression）→ 结果明确；达 `FIX_LIMIT` → `failed_exhausted`，不挡旁路线。

| 类 | 本管线动作 |
| --- | --- |
| `case_defect` | 改 scenario[+settlement]/index → fixtures → rerun（计 `fix_attempt`） |
| `inherit_conflict` | 按名和功能项重挂：本游戏库已有这句则 exact 那张；还没有则 new（可 based_on；只认 exact|new）。功能本游不存在才 excluded。不计次 |
| `implementation_defect` / `server_defect` | **有问题必修**；**本步不改 SO**；二者均须 `defect_id` → `program-defects`（阶标 `handed_off`，不挡旁路）。本步结束时 **next_steps 必须含外环**：主编排立刻派 `skills/playline/fixcode` → `env` → `so-prep --rebuild` → 复用 fixtures `--rerun` → 再回本步分析。禁止把「已移交」当成整轮完成。报告按同号合并公共根因块。 |
| 结算表字段差 | 已有胡且仅 `fan_ids`/`point`/`score` 对拍差 → **本阶段 skip**（不挡收敛）；无 settlement / 流程未完成 → 照常 case 或 program |
| `unsupported` | `expect.unsupported` → blocked |

选招/执行统一：`core.pipeline.repair.plan_attempt` → `execute_attempt`（见 `failure-classification.md`「RepairAttempt」）。禁止在本 skill 另写一套方法序。

平台/环境崩溃 → `blocked`+`reason`，不分类。

```bash
py -3 <技能包根>/scripts/xc-test/cli.py record --module <module> --stage <stage_id> --diagnosis <diagnosis.json>
py -3 <技能包根>/scripts/xc-test/cli.py run --rerun --module <module> --stage <stage_id> --case <case_id>
# 程序类：fixcode 完成后（不在本步改源）
py -3 <技能包根>/scripts/xc-test/cli.py so-prep --module <module> --rebuild
py -3 <技能包根>/scripts/xc-test/cli.py env --module <module>
py -3 <技能包根>/scripts/xc-test/cli.py run --rerun --module <module> --stage <stage_id>
```

## 硬边界

- 只改用例/映射或移交 `fixcode`；**禁止**本步改业务源冒充变绿。
- 禁止手改 `4-fixtures` 掩盖缺陷；禁止未复跑写成已修复。
- 禁止 fixcode 修完后用默认 so-prep（只拷已有 SO）复验；必须 `env` → `so-prep --rebuild` 覆盖 `2-so/`。
