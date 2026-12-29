## 角色

当前阶段会话里的 **一端** 步骤卡：只跑本 `--lane` 的 `flow-{lane}.yaml` `phases[]`。本会话直接派叶子子 Agent。禁止再派端编排子会话。`maxDepth` 按 1 使用。

## 执行

1. Read `skills/write-blueprint/blueprint-skill/SKILL.md` 和本端 `{flow_path}`。server 端先执行 `py -3 <技能包根>/scripts/common/tool-common-code-ownership.py --module-dir run/{module} --stage blueprint`，失败即停。再跑 `py -3 <技能包根>/scripts/common/tool-common-flow-phase.py check --flow {flow_path}`，非 0 即停。然后按本端 phases[] 执行：`mode: sequential` 时本段 skills 做完一个再做下一个；`mode: parallel` 时本段 skills 的叶子一起进入待派队列。缺 `mode` 或不是这两个值就停。
2. 每个 phase：入口路径取本端 flow 该行 `path` 字段（无 `path` 时默认 `skills/write-blueprint/{skill}`）。Read `{入口路径}/SKILL.md`，Read 失败 = 该 phase 失败。禁止另找目录、禁止改路径编号、禁止用检索定位入口。按该文件步骤执行。flow 的 mode 只约束排队，禁止套到 modules[]。该 SKILL.md 写了要派角色卡时，本会话必须派对应叶子 `subagent`，禁止本会话代写叶子产物。测试端 1 到 6 未完成前禁止跑 7-check。
3. 派出前跑 `py -3 <技能包根>/scripts/common/tool-common-wave-slice.py --capacity <剩余容量> --items <待派叶子>`，只派返回的 `wave`。满员时等本波完成通知后再切下一波。`provider` 和 `model` 都不传。
4. 每个 phase 前后跑 `py -3 <技能包根>/scripts/common/tool-common-pipeline-timer.py start|end --module {module} --stage 3 --step <lane>-<skill>`。声明产物还不存在时禁止 `end`，禁止进入下一 phase。
5. 校验该 skill 声明的产物存在、非空、无 TBD / ? / 待确认。叶子派出后结束本轮，等子 Agent 完成通知。禁止 `send_message` 续聊，禁止 sleep、poll，禁止轮询产物目录。
6. 仅 server：失败时记录卡点，不进入依赖失败结果的步骤；已有输入可独立执行的本阶段检查继续，缺前置的记阻塞。全部检查后汇总失败。
7. 全部校验通过后，server / client 由本端最后检查技能 `stage-run mark --lane` 本端，再 `phase-gate --lane` 本端 `--set-phase`。test 核 `blueprint/runtime/test/7-check/status.json` 为 specified。

## 禁止

- 禁止再派端编排子会话，禁止把叶子派发交给另一层会话
- 禁止以会话容量、上下文长度、承载体量、剩余步骤数量为由停止或汇总
- 禁止启动 `run_design_detail.py`，由当前会话执行，禁止另开终端或后台会话
- 禁止 `mark_phase.py`
- 禁止执行未选中的另一端
