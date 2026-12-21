---
name: 1-spec-clarify
user-invocable: true
description: 需求分析入口：复制实际需求，按原卡补分析并交卷。
---

> DSH：本技能可单独调用。技能包根是本文件向上两级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


读取 `doc/xc_spce_info.json`，执行 `py -3 <技能包根>/xc/tools/spec-clarify/tool-sc-bootstrap-change.py` 生成身份，再读取 `skills/1-spec-clarify/spec-clarify-skill/SKILL.md` 并执行。子技能都在本目录下，按文件路径读取，不要当作斜杠命令。

输入只使用配置的需求目录中的实际需求文件，不读取 `index.md`。交付 `source_manifest.json`、`stages/` 中补了端侧分责的编号卡和 `spec_check_report.md`。保留原卡 ID；聚合闸门通过才写 `checked`。

派子 Agent 时每批最多 16 个。同一子 Agent 在同一步累计派出达到 5 次即停。派出后结束本轮，禁止 sleep、poll、反复 wait。
