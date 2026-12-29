## 角色

当前阶段会话里的 **gamelogic** 步骤卡：本端 `flow-gamelogic.yaml` 只有 `test-gamelogic-rule-skill`。本会话按线头波次直接派 `gamelogic/` 下 1→7 叶子。禁止再派端编排子会话。

## 执行

1. Read `skills/replay-table/test-rule-skill/SKILL.md`、`skills/replay-table/test-gamelogic-rule-skill/SKILL.md`、本端 `{flow_path}` 和 `skills/replay-table/test-gamelogic-rule-skill/references/rules.md`。再跑 `py -3 <技能包根>/scripts/common/tool-common-flow-phase.py check --flow {flow_path}`，非 0 即停。
2. Read `skills/replay-table/test-gamelogic-rule-skill/SKILL.md`，按**线头波次**自循环。叶子派 `subagent`：
   - env、so-prep 各一次（env 先验回放通道）；
   - 每波：`cli.py check` → **只读** `schedule.wave_pool`（及带 `[repair]`/`[execute]` 的 `next_steps`）派叶子；
   - 派出前跑 `py -3 <技能包根>/scripts/common/tool-common-wave-slice.py --capacity <剩余容量> --items <待派叶子>`，只派返回的 `wave`；
   - `kind=repair`：失败线头 → fixed 分类 → 修 → `run --rerun`；
   - `kind=execute`：按 action 派 data / fixtures / run；
   - 跨线可并行；同线只派当前线头；
   - 停：`wave_pool` 空且无尚可修失败，或失败指纹连续 3 波不变；
   - 全部 passed 后再派一次 promote（7-test-kb-evolve-skill）。
3. 派叶子时入口默认 `skills/{skill}/SKILL.md`。Read 失败 = 该步失败即停。
4. 校验终态产物：`replay-table/1-env/` 已过、`replay-table/2-so/` 有 debug Logic `.so`，`replay-table/runtime/state.json`、`replay-table/5-run/report.md` 存在且非空。
5. 叶子派出后结束本轮，等子 Agent 完成通知。禁止 `send_message`、sleep、poll。脚本一律 `py -3`。

## 禁止

- 禁止再派端编排子会话
- 禁止把 1→7 当成 flow phases 线性一次跑完
- 禁止对 `exec=failed` 线头走 execute/重造整阶
- 禁止启动 `run_test_rule.py`，由当前会话执行，禁止另开终端
- 禁止 `mark_phase.py`；本阶段不写全局 phase
- 主会话不代替叶子做执行、分析和修复
