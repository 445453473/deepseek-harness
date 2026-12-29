---
name: 7-test-check-skill
description: 设计闸只判 req_ready / case_ready / plan_ready / spec_ready；终态 specified。验证闸 data_ready / fixture_ready 同次 check 写出但不计入设计终态。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 7-test-check-skill

runner: `main`（编排主 Agent 直接跑 CLI 并读 `next`/`schedule`；无子 Agent 角色卡）

规则索引：`../test-design-skill/references/rules.md`（设计闸表、**匹配分流**、**质量推进方法**）。

## 功能

```bash
py -3 <技能包根>/scripts/xc-test/cli.py check --module <module>
```

| 设计闸 | 失败则禁止 |
| --- | --- |
| `req_ready` | 4-case |
| `case_ready` | 本批次/阶及下游 |
| `plan_ready` | 6-stages 规格定稿 |
| `spec_ready` | 验证出稿；含 layout（禁设计面 data.md / fixtures 树）；**主要挡 `new`** |

验证闸 `data_ready` / `fixture_ready` 写 `status.verify_gates` 与每阶字段，**不计入**设计终态 `specified`。
`--json` 读取顺序：设计终检先看 `gates`（四项全 `pass` 即 `specified`，CLI 退出码为 0），此时验证面未出稿，`verify_gates` 为 `pending` 属预期；进入 `replay-table` 后再看 `verify_gates`。

产物：

| 路径 | 写者 |
| --- | --- |
| `blueprint/test/7-check/PLAN.md` | CLI 渲染（只读 · 可执行阶 + 数量） |
| `blueprint/runtime/test/7-check/status.json` | CLI |
| `blueprint/runtime/test/7-check/coverage.json` | CLI |

同次 `check` 还会规范化人读表：`3-req/requirements.md` → `# 需求（N）`（家族/维度/状态/匹配等中文）；`upstream.md` → `# 上游（N）`；重写 `5-plan/order.md`。读回时脚本把中文映射回机读码（`family_token` / `dim_token` / `human_token`），调度仍只认 `status.json` + `lanes.yaml` + `wave_pool`。

`PLAN.md` 标准：标题带「共 N 阶 / M 用例」；表内**只列要做的阶**（与 `order.md` 同一过滤）；不做/暂不排不进表。

`5-plan/order.md` 是第 5 步产物（由本步 `check` 重渲染）。验证面 `replay-table/PLAN.md` 由 report 写，不在本步。

`check` 打印 `next:`（机读 `status.next_steps` / `schedule.wave_pool`），派发只认线头波次：

1. 设计闸红 → 修 4-case / plan
2. 缺 SO 且本波有 run/repair → so-prep / env（各一次）
3. `schedule.wave_pool`：`kind=repair` → diagnose/fix → record → rerun；`kind=execute` → 按 `action` 做 data / fixtures / run
4. 同波 repair∥execute 跨线并行；同线只派线头；`failed_exhausted` 不进 pool

禁止停在 data 绿空转；勿跑 `requires` 未 passed 的下游；旁路失败阶不挡；禁止「先跑完再圈末修」。

## 进验证面门闩（按匹配分流）

模块级 `spec_ready` 可因支链 `new` todo 为红。**进入造数前**：

| 主链用例 | 门闩 |
| --- | --- |
| **exact** | 已入表；可程序 copy（无用例规格要求） |
| **new** | 所在阶 `design=specified`；无 `changes_quality` / 套话必须 |

详见 rules「匹配分流」「质量推进方法」。

## 禁止

- 禁止把 pending 写成通过；禁止设计面写验证执行结果。
- 禁止主链 `new`（）未 specified 就开始对其造数；禁止对 exact 强求规格后再 copy；只认 exact|new。
