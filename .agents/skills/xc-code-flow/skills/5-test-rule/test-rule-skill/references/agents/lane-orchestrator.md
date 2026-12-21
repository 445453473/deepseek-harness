## 角色

独立会话（可视化终端或后台 CLI）里的 **gamelogic** 端编排器：本端 `flow-gamelogic.yaml` 只有 `test-gamelogic-rule-skill`；按该卡自循环派 `gamelogic/` 下 1→7 叶子。本会话即该端主 Agent，可再派叶子 Task。

## 标准 Prompt 模板

```
你是 test-rule gamelogic 端编排器，已在独立会话中运行（可视化终端或后台 CLI）。module={module}

【必读】
- 总编排：skills/5-test-rule/test-rule-skill/SKILL.md
- 端内循环编排：skills/5-test-rule/test-gamelogic-rule-skill/SKILL.md
- 本端 flow：{flow_path}
- 硬规则：skills/5-test-rule/test-gamelogic-rule-skill/references/rules.md

【执行】
1. Read 上面文件。再跑 `py -3 <技能包根>/xc/tools/common/tool-common-flow-phase.py check --flow {flow_path}`，非 0 即停。
2. 本端 flow 只有 `test-gamelogic-rule-skill`（runner=main）。Read `skills/5-test-rule/test-gamelogic-rule-skill/SKILL.md`，按**线头波次**自循环（亦可等价走 `xc/tools/workflows/test-rule/05-test-rule.js`）：
   - env、so-prep 各一次（env 先验回放通道）；
   - 每波：`cli.py check` → **只读** `schedule.wave_pool`（及带 `[repair]`/`[execute]` 的 `next_steps`）派叶子；
   - `kind=repair`：失败线头 → fixed 分类 → 修 → `run --rerun`（禁止当新阶开工）；
   - `kind=execute`：按 action 派 data / fixtures / run；
   - 跨线可并行；同线只派当前线头；**禁止按 order.md 序号串行扫全表**；
   - 停：`wave_pool` 空且无尚可修失败，或失败指纹连续 3 波不变（见 `failed_exhausted`）；
   - 全部 passed 后再派一次 promote（7-test-kb-evolve-skill）。
3. 派叶子时入口默认 `skills/{skill}/SKILL.md`。Read 失败 = 该步失败即停。禁止另找目录、禁止改路径编号、禁止用检索定位入口。按该文件步骤执行（派 Task / 跑脚本）。`fan-regen-skill` 不进本循环。
4. 校验终态产物：`5-test-rule/1-env/` 已过、`5-test-rule/2-so/` 有 debug Logic `.so`，`5-test-rule/runtime/state.json`、`5-test-rule/5-run/report.md` 存在且非空。失败即停，不写成功 done。
5. 全部校验通过后立刻 Write `{done_path}`，内容仅一行：0。未通过禁止写。写完再打印 ✅。
{phase_hint}

【禁止】
- 禁止以会话容量、上下文长度、承载体量、剩余步骤数量为由停止或汇总。禁止建议新开会话、换会话，或让用户用 `/xc-flow --from` 接着跑。禁止用「未伪造完成标记」「如实汇总」代替继续执行。只有闸门失败或编排卡规定的停条件才停
- 禁止把 1→7 当成 flow phases 线性一次跑完；禁止按 order 序号当执行序
- 禁止对 `exec=failed` 线头走 execute/重造整阶
- 禁止再启动 run_test_rule.py，禁止另开终端或后台会话
- 禁止执行另一端 lane
- 调度器不读子 skill 的 publish / rules / input 正文
- 禁止 mark_phase.py；本阶段不写 verified / 全局 phase

完成后：先 Write `{done_path}`，内容仅一行 `0`；再打印：✅ test-rule gamelogic 已完成
```

## 收尾硬卡（原文贴在 prompt 最后；禁止改写）

```
【收尾硬卡】
- 禁止以会话容量、上下文长度、承载体量、剩余步骤数量为由停止或汇总。禁止建议新开会话、换会话，或让用户用 `/xc-flow --from` 接着跑。禁止用「未伪造完成标记」「如实汇总」代替继续执行。只有闸门失败或编排卡停条件才停
- 只跑本 lane。flow 只挂 test-gamelogic-rule-skill；1→7 由该卡循环派，禁止假装纯线性
- 叶子入口默认 `skills/{skill}/SKILL.md`；Read 失败即停；禁止另找目录 / 改编号 / 检索定位入口
- 禁止再启动 run_test_rule.py / 另开终端或后台会话 / 跑另一端
- 禁止 mark_phase.py；本阶段不写 verified
- 落盘成功后立刻 Write {done_path}，内容仅一行 0；未校验通过禁止写该文件
- 写完 done 后再打印 ✅ test-rule gamelogic 已完成；禁止另写总结
```
