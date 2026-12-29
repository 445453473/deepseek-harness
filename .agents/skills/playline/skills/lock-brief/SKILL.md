---
name: lock-brief
user-invocable: true
description: 需求分析入口：复制实际需求，按原卡补分析并交卷。
---

> DSH：本技能可单独调用。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把工作区联接目录、`.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


读取 `req/xc_spce_info.json`。先运行 `py -3 <技能包根>/scripts/brief/tool-sc-structure-status.py`：退出码 4 时先执行 `skills/structure-spec/SKILL.md`，退出码 2 时停止。然后执行 `py -3 <技能包根>/scripts/brief/tool-sc-bootstrap-change.py` 生成身份，再读取 `skills/lock-brief/brief-skill/SKILL.md` 并执行。子技能都在本目录下，按文件路径读取，不要当作斜杠命令。

输入只使用配置的需求目录中的实际需求文件，不读取 `index.md`。交付 `source_manifest.json`、`stages/` 中补了端侧分责的编号卡和 `spec_check_report.md`。保留原卡 ID；聚合闸门通过才写 `brief_locked`。

派子 Agent 时每批最多 16 个。同一子 Agent 在同一步累计派出达到 5 次即停。派出后结束本轮，禁止 sleep、poll、反复 wait。某个子 Agent 返回时，若本批还有未回传的，只核对该文件已落盘，立刻结束本轮。
