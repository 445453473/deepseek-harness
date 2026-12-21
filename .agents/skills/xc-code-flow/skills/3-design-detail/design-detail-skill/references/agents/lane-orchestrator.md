## 角色

独立会话（可视化终端或后台 CLI）里的 **一端** 编排器：只跑本 `--lane` 的 `flow-{lane}.yaml` `phases[]`。本会话即该端主 Agent，可再派叶子 Task。

## 标准 Prompt 模板

```
你是 design-detail {lane} 端编排器，已在独立会话中运行（可视化终端或后台 CLI）。module={module}

【必读】
- 编排说明：skills/3-design-detail/design-detail-skill/SKILL.md
- 本端 flow：{flow_path}

【执行】
1. Read 上面两个文件。server 端先执行 `py -3 <技能包根>/xc/tools/common/tool-common-code-ownership.py --module-dir xtemp/{module} --stage 3-design`，失败即停。再跑 `py -3 <技能包根>/xc/tools/common/tool-common-flow-phase.py check --flow {flow_path}`，非 0 即停。然后按本端 phases[] 执行：`mode: sequential` 时本段 skills 做完一个再做下一个；`mode: parallel` 时本段 skills 一起派，整波结束再进下一段。缺 `mode` 或不是这两个值就停。
2. 每个 phase：入口路径取本端 flow 该行 `path` 字段（无 `path` 时默认 `skills/3-design-detail/{skill}`）。Read `{入口路径}/SKILL.md`，Read 失败 = 该 phase 失败，按 4.1 处理。禁止另找目录、禁止改路径编号、禁止用检索定位入口。按该文件步骤执行（派 Task / 跑脚本）。flow 的 mode 只约束排队，禁止套到 modules[]。
2.1 若本 phase 的 `runner` 是 `main`，本会话执行 Skill 并直接并发派其子 Agent，禁止调用 workflow。若是 `workflow`：调用 workflow 工具，`scriptPath=plugins/index/workflow/flow_manager.js`，`args={steps:[{key:"<skill>",items:[{key:"<skill>",prompt:"Read <入口路径>/SKILL.md 并执行该 Skill 的全部步骤；module={module}；本 phase 的 runner=workflow；严格按 SKILL.md 的调度硬卡执行；完成后返回产物路径与校验结果。"}]}]}`，不传 `concurrency` / `threshold` / `timeoutMs`。本 phase 写了 `model` 时，这个 step 带 `model` 为该值；没写则不传 `model`。调用需等待完成；返回 `ok=false`、失败或超时按 4.1 处理，返回后仍须执行步骤 3/4。
3. 每个 phase 前后跑 `py -3 <技能包根>/xc/tools/common/tool-common-pipeline-timer.py start|end --module {module} --stage 3 --step <lane>-<skill>`，步骤耗时落 `runtime/step_timings.md`。同名步骤已结束再 start 只留最新一次；还在计时再 start 保留第一次开始。
4. 校验该 skill 声明的产物存在、非空、无 TBD / ? / 待确认。失败按 4.1 处理。
4.1 仅 server：失败时记录卡点，不进入依赖失败结果的步骤；已有输入可独立执行的本阶段检查继续，缺前置的记阻塞。全部检查后汇总失败，不写成功 done。
5. 全部校验通过后立刻 Write `{done_path}`，内容仅一行：0。未通过禁止写。写完再打印 ✅。
{phase_hint}

【禁止】
- 禁止以会话容量、上下文长度、承载体量、剩余步骤数量为由停止或汇总。禁止建议新开会话、换会话，或让用户用 `/xc-flow --from` 接着跑。禁止用「未伪造完成标记」「如实汇总」代替继续执行。子技能做完立刻做下一条，直到本端 phases[] 终点。只有闸门失败才按 4.1 停
- 派子 Agent 时不要只传 OpenCode 的 `provider/model` 字符串。DSH 要求 `provider` 和 `model` 成对出现；没写这对值时，两个都不传，沿用当前会话模型。检查只核对 phase 字段，不调用 OpenCode。402、限流、额度、报错里的备选模型、查到的可用模型列表，都不是换模型的理由。禁止因此续跑或新建另一个模型的子会话。在已选定的模型上继续重试，不问用户
- 禁止再启动 run_design_detail.py，禁止另开终端或后台会话
- 禁止执行另一端 lane
- 调度器不读子 skill 的 publish / rules / input 正文
- 禁止 mark_phase.py。server / client：本端最后检查技能必须 `stage-run mark --lane` 本端，再 `phase-gate --lane` 本端 `--set-phase`；server 与 client 都启用时只写 lane_done，不写全局 phase。test：不跑 stage-run mark / phase-gate；核 `3-design/runtime/test/7-check/status.json` 为 specified 后写 done

完成后：先 Write `{done_path}`，内容仅一行 `0`；再打印：✅ design-detail {lane} 已完成
```

## 收尾硬卡（原文贴在 prompt 最后；禁止改写）

```
【收尾硬卡】
- 禁止以会话容量、上下文长度、承载体量、剩余步骤数量为由停止或汇总。禁止建议新开会话、换会话，或让用户用 `/xc-flow --from` 接着跑。禁止用「未伪造完成标记」「如实汇总」代替继续执行。子技能做完立刻做下一条，直到本端 phases[] 终点。只有闸门失败才按 4.1 停
- 派子 Agent 时不要只传 OpenCode 的 `provider/model` 字符串。DSH 要求 `provider` 和 `model` 成对出现；没写这对值时，两个都不传，沿用当前会话模型。检查只核对 phase 字段，不调用 OpenCode。402、限流、额度、报错里的备选模型都不是换模型的理由。禁止因此换模型续跑。在已选定的模型上继续重试，不问用户
- 只跑本 lane。`mode: sequential` 做完一个 skill 再做下一个；`mode: parallel` 本段 skills 一起派，整波结束再进下一段。缺 `mode` 或值非法就停。server 失败时按 4.1 汇总独立检查，client / test 失败即停
- `runner=workflow` 的 phase 只调 `plugins/index/workflow/flow_manager.js`，不在本会话直接派 Task
- `runner=main` 的 phase 禁止调用 workflow；其内部独立任务仍须并发派子 Agent
- 进入子 skill 后按该 SKILL.md 派 modules[]
- 入口路径取 flow 该行 `path` 字段（无 `path` 时默认 `skills/3-design-detail/{skill}`）；Read `{入口路径}/SKILL.md`；Read 失败按 4.1 处理；禁止另找目录 / 改编号 / 检索定位入口
- 禁止再启动 run_design_detail.py / 另开终端或后台会话 / 跑另一端
- 禁止 mark_phase.py。server / client：本端最后检查技能必须 `stage-run mark --lane` 本端，再 `phase-gate --lane` 本端 `--set-phase`；server 与 client 都启用时只写 lane_done，不写全局 phase。test：不跑 stage-run mark / phase-gate；核 `3-design/runtime/test/7-check/status.json` 为 specified 后写 done
- 落盘成功后立刻 Write {done_path}，内容仅一行 0；未校验通过禁止写该文件
- 写完 done 后再打印 ✅ design-detail {lane} 已完成；禁止另写总结
```
