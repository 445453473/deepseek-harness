---
name: brief-skill
description: 复制实际需求、补端侧分责并经聚合闸门交卷。用于需求分析。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# brief-skill

按 `references/yaml/flow.yaml` 依次执行原文准备、端侧分责、收口检查、反问补澄清；每步按配置的 `runner` 执行。`main` 由当前会话执行，内部独立任务直接并发派子 Agent；并行不可用时停止并报告。DSH 同时运行的子 Agent 上限是 16，每批最多 16 个，超出分批。同一子 Agent 在同一步累计派出达到 5 次即停，本步失败。每次派出前运行 `py -3 <技能包根>/scripts/common/tool-common-dispatch-budget.py take --module-dir run/<module> --stage brief --key <duty|check|resolve>:<分片或文件名> --limit 5`，非 0 即停。创建失败因为并发上限、且子 Agent 未启动时，运行同一脚本的 `release` 退回本次计数，结束本轮。派出后结束本轮，等子 Agent 回传；禁止 sleep、poll、反复 wait。某个子 Agent 返回时，若本批还有未回传的，只核对该文件已落盘，立刻结束本轮，不要重读全部卡片，不要写长进度。派子 Agent 时不要只传 DSH 的 `provider/model` 字符串。DSH 要求 `provider` 和 `model` 成对出现；flow.yaml 没写这对值时，两个都不传，沿用当前会话模型。开工先跑 `py -3 <技能包根>/scripts/common/tool-common-flow-phase.py check --flow <技能包根>/skills/lock-brief/brief-skill/references/yaml/flow.yaml`，非 0 即停。这项检查只核对 phase 字段，不读取工作区和技能包以外的目录。402、限流不是换模型的理由。失败记录具体卡点，不进入下一阶段。

第一步只读源码和需求原文，禁止主动修改；分析只写 `brief/` 副本。收口前发现缺口只记录位置和原因。收口后的待确认由 `4-spec-resolve-skill` 处理。差异原卡没写的事实按玩法配置 `project_info.baseline_specs` 从近到远沿用，命中即停，不反问。列表都没写才反问。选定或沿用的事实只写入生成副本的「澄清」槽。

1. 执行 `tool-common-stage-run.py start --stage brief --module-dir run/<module>` 和 `tool-common-run-manifest.py create --module-dir run/<module> --stage brief`。
2. 开始前运行 `py -3 <技能包根>/scripts/common/tool-common-pipeline-timer.py start --module <module> --stage 1 --reset`。按 flow 顺序执行每个子 skill，分别在前后运行 `py -3 <技能包根>/scripts/common/tool-common-pipeline-timer.py start --module <module> --stage 1 --step <skill>` 和 `py -3 <技能包根>/scripts/common/tool-common-pipeline-timer.py end --module <module> --stage 1 --step <skill>`；失败运行 `cancel` 并报告，不把计时结束视为通过。`3-spec-check-skill` 只要收口报告还有待确认，对该步运行 `end`、不 `cancel`，继续 `4-spec-resolve-skill`；`check --gate` 仅因剩余 P0 或待确认返回非 0 时，不算本步失败。没有待确认且原文保真或槽位错误时才 `cancel`。原文准备成功后执行 `py -3 <技能包根>/scripts/common/tool-common-run-manifest.py refresh-input --module-dir run/<module> --stage brief`，登记本轮需求文件清单指纹。
3. `3-spec-check-skill` 收口报告有待确认时，不记阶段失败，继续 `4-spec-resolve-skill`；此时原文保真或槽位错误不在收口检查停整阶段，带到反问补澄清复检。没有待确认、且仍有原文保真或槽位错误时，在 `3-spec-check-skill` 停止。`4-spec-resolve-skill` 未得到选择、澄清或职责槽改正后仍有 P0，或结构问题仍在，才记阶段失败。全部通过后执行 `py -3 <技能包根>/scripts/common/tool-common-stage-run.py mark --stage brief --module-dir run/<module>`，再执行 `py -3 <技能包根>/scripts/common/tool-common-phase-gate.py --module <module> --stage brief --lane server --set-phase --clear-stale`；仅闸门通过写 `brief_locked`。其余子步骤失败时，执行 `py -3 <技能包根>/scripts/common/tool-common-stage-run.py fail --stage brief --module-dir run/<module> --result failed --step <skill> --reason <原因>`，记录阶段失败。
4. 成功后运行 `py -3 <技能包根>/scripts/common/tool-common-pipeline-timer.py end --module <module> --stage 1`。成功或失败均将实际存在的 `source_manifest.json` 与 `spec_check_report.md` 分别运行 `py -3 <技能包根>/scripts/common/tool-common-run-manifest.py link --module-dir run/<module> --stage brief --artifact <文件路径>` 登记；再执行 `py -3 <技能包根>/scripts/common/tool-common-run-manifest.py summary --module-dir run/<module> --stage brief`，不因记录失败改变业务结果。

## 执行同步

每个子 skill 用独立命令执行，禁止复合命令；每批按规范 `wave-start` / `wave-end`；步骤完成调用 `tool-common-flow-log.py emit` 并调用 `todo_write` 更新任务列表。细则见 `skills/playline/flow-log-skill/SKILL.md` 与 `skills/playline/flow-progress-skill/SKILL.md`。
