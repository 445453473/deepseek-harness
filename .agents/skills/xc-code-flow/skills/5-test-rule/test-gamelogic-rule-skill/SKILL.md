---
name: test-gamelogic-rule-skill
description: 游戏逻辑规则测试端内编排：造数、夹具、回放、失败分类与知识库回写。触发：5-test-rule、规则测试、case-run。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# test-gamelogic-rule-skill

游戏逻辑测试 **gamelogic 端**编排卡。总编排入口是 `test-rule-skill`；本卡只负责端内自循环。设计面在 `3-design/test`；本阶段只消费已 `specified` 的规格，对 Logic SO 做规则回放与断言。测试管线只落 `3-design` 与 `5-test-rule`。

硬规则唯一 home：`references/rules.md`。节点：`references/yaml/advance.yaml`。`flow-gamelogic.yaml` 只挂本卡；1→7 叶子在同级 `gamelogic/`，由本卡与 `05-test-rule.js` 按循环派；`fan-regen-skill` 不进 flow。

## 边界

前置：`3-design/runtime/test/7-check/status.json` 为 specified；`code_root/src/game_<logic_series>` 可编（默认 xcodeDev）。本阶段写 `xtemp/<module>/5-test-rule/`，不写 `verified`；不改 1-spec / 2-arch / 3-design 已落产物。业务语义只由 Agent 判定，脚本只做闸与机械动作。

## 调用

```text
/5-test-rule [--module <module>]
```

`--module` 缺省读 `xtemp/change.yaml` 的 `game_info.game_id`。只读 `doc/xc_spce_info.json` 确认身份；缺失或不一致时停止。总编排也可：

```bash
python3 <技能包根>/skills/5-test-rule/test-rule-skill/scripts/run_test_rule.py
```

## 步骤与完成条件

| 步 | 技能 | 完成条件 |
| --- | --- | --- |
| 1 | 1-test-env-skill | `replay_ready`（L0–L9 硬项）+ host 过（挡 so-prep / run）；`soft` 不挡；硬缺开轮前驱动 fixcode |
| 2 | 2-test-so-prep-skill | 按 `so_action` 落 `2-so/` debug Logic `.so`（run 前置） |
| 3 | 3-test-data-skill | `data_ready` |
| 4 | 4-test-fixture-skill | `fixture_ready`（不依赖 SO） |
| 5 | 5-test-run-skill | 本批 run 结局已写 |
| 6 | 6-test-fixed-skill | 失败已分类（或无失败） |
| 7 | 7-test-kb-evolve-skill | 已定种的才进计划；没有 `--kind` 不生成计划；证据齐可 `--apply` |

## 编排（波次自循环 · 线头制）

`/5-test-rule` 由主 Agent 按本卡调度。主 Agent 不代替子 Agent 做执行、分析和修复。总编排入口 `test-rule-skill` / `run_test_rule.py`；工作流等价入口 `xc/tools/workflows/test-rule/05-test-rule.js`。并行线标准见模块 `5-plan/parallel-lane-design.md`（A′）。

调度分成三段 + 波次环 + 外环。**整轮目标**：自循环「验证→确认→修复→再跑」到全绿；分类优先序与完成判据见 `references/rules.md`「自循环主轴」。有问题必修；`handed_off` ≠ 完成。

0. **双模式（L0）**：完整 KB，或删卡后自 `sources` 整链重建；两模式产物隔离。详见 `references/rules.md`「双模式入口」。
1. **环境、编译各一次。** 子 Agent：`env` →（`replay_ready` 过）→ `so-prep`。`replay_ready` 失败则开轮前驱动 `fixcode`，修完再 `env`；不进波次环。
2. **波次环（直到全案有明确结局）。** 每波：
   - `check` → 读 `schedule.wave_pool`（唯一派发清单；A∥B 分席）；有 `[outer]` 时优先外环
   - **A（KB-*）**：用例间无先后；`exec=failed` 仍有 case `not_run` → 继续派 execute
   - **B（lanes）**：线头；硬 `requires` 未终态 → 不派；上游卡死/耗尽/handed_off → 放行后续
   - 线头分类：
     - **repair**：`exec=failed` 且未卡死 → `fixed` / 改场景 / `run --rerun`
     - **execute**：`not_run` 或 KB 批剩余未跑 → `data` / `fixtures` / `run`
   - A∥B、repair∥execute 同波可并行；一侧 handoff 不停另一侧
   - 子 Agent 写回 `state` → 再 `check` → 下一波
   - **内环停**（仅停波次环，不是整轮收工）：全案有明确结局（含程序类已 `handed_off`）；或失败集连续 3 波不变；或 `wave_pool` 空且无尚可修 case
3. **外环 fixcode（硬接 · 可多轮）**——自循环主轴，禁止在 handoff 处停对话：
   - 触发（任一即开，**不得等用户再说「继续修」**）：`program-defects.json` 非空；或内环刚写出 `handed_off`；或 `program-defects-report.md` 有未复验缺陷号
   - 步骤：读报告 → 派 **`fixcode`**（本对话改 Logic）→ `env` → `so-prep --rebuild` 覆盖 `2-so/` → 复用 fixtures `run --rerun`（按缺陷号相关 case）→ 再 `6-fixed` 分析
   - 仍有程序红 → 外环再一轮；变 case 红 → 回内环 repair；全绿 → 步骤 4；不可修 → 写残留清单收口（禁止 promote）
   - **`handed_off` 只表示内环不再改 scenario，整轮目标仍是外环复验到绿或显式收口**
4. **回写一次。** 仅全绿且 `program-defects` 空后才派一次 `promote`（`confirm_block` 只约束写回）。

同一步且清点连续 3 次不变，才算没有推进。身份不一致、缺框架 `code_root`、设计面要改 3-req / 4-case / plan 时，停出循环。

| 步 | 次数 | 谁执行 | CLI | 子 Agent 在本步内排查并修复 |
| --- | --- | --- | --- | --- |
| 1 | 一次 | 子 Agent | `env` | 回放通道/host 未过则排查；读 `replay-defects` 硬缺驱动 fixcode 后重验 |
| 2 | 一次 | 子 Agent | `so-prep` | 按 `so_action` skip/copy/compile；失败则排查后重试 |
| 3 | 波次 | 子 Agent | `data` | 仅 `wave_pool` 中 `kind=execute` 且缺 scenario 的线头 |
| 4 | 波次 | 子 Agent | `fixtures` | 仅 execute 且 `data_ready` 的线头 |
| 5 | 波次 | 子 Agent | `run` | 仅 execute 且 `fixture_ready` 的线头；`requires` 未过不跑 |
| 6 | 波次 | 子 Agent | `fixed`+rerun | 仅 `kind=repair` 的失败线头；分类后修再 `--rerun`；程序类写报告并 `handed_off`（本循环不改源≠不修）→ **主 Agent 同轮必须派步骤 3 外环** |
| 7 | 一次 | 子 Agent | `promote` | 全绿且缺陷清后定种。没有 `--kind` 不生成计划 |

主 Agent 派工两路：
- **内环**：只按 `schedule.wave_pool` / `[repair]`·`[execute]` `next_steps`。失败线头下一波仍是 repair，直到 passed、达 `FIX_LIMIT`（`failed_exhausted`）、或程序类已移交外环。
- **外环**：`program-defects*` 非空或 `check` 出 `[outer]` 时 **强制** 派 `fixcode`→`rebuild`→复验，不依赖 `wave_pool` 里再出现该线头。禁止把「内环停 / handed_off」写成整轮完成。每步结束跟 `check` 的 `next`。

```bash
python3 <技能包根>/xc/tools/xc-test/cli.py check --module <module>
python3 <技能包根>/xc/tools/xc-test/cli.py env --module <module>
python3 <技能包根>/xc/tools/xc-test/cli.py so-prep --module <module>
python3 <技能包根>/xc/tools/xc-test/cli.py run --module <module> --stage <stage_id>
```

## 与设计面衔接

| 匹配 | 造数 |
| --- | --- |
| 名和功能项都相同，或本游戏库已有这句功能 | `exact`：程序复制那张卡 + limits |
| 功能不同或无卡（含同名不同功能） | `new`：自写 → **全绿后** promote add（可 `based_on`；禁止指定前先落未验证卡；只认 exact|new） |

## 调度（摘要）

全文 → `references/rules.md`「调度」。主 Agent 只调度和确认。子 Agent 执行、排查、修复。全部通过才回写一次。同一批失败连续 3 圈不变，就按明确错误停，并列出失败项和因依赖未跑的项。开轮前通道缺项与波次后程序缺陷均移交 `skills/xc-flow/fixcode`；修完后 `env` → `so-prep --rebuild` 覆盖 `2-so/` → 复验。回写标准 → `../7-test-kb-evolve-skill/references/policies/promote-writeback.md`。

## 禁止

详见 `references/rules.md`。本编排额外：禁止 env 未过推进 **so-prep / run**；禁止 promote 写 settlement / ladder-map 实跑证据；禁止多目录挑 SO。
