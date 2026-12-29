---
description: 需求分析入口：复制实际需求，按原卡补分析并交卷。
---

读取 `req/xc_spce_info.json`。先运行 `py -3 <技能包根>/scripts/brief/tool-sc-structure-status.py`：退出码 4 时先执行 `skills/structure-spec/SKILL.md`，退出码 2 时停止。然后执行 `py -3 <技能包根>/scripts/brief/tool-sc-bootstrap-change.py` 生成身份，再读取 `skills/lock-brief/brief-skill/SKILL.md` 并执行。子技能都在 `skills/lock-brief/` 下，按文件路径读取。

输入只使用配置的需求目录中的实际需求文件，不读取 `index.md`。交付 `source_manifest.json`、`stages/` 中补了端侧分责的编号卡和 `spec_check_report.md`。保留原卡 ID；聚合闸门通过才写 `brief_locked`。

派子 Agent 时每批最多 16 个。同一子 Agent 在同一步累计派出达到 5 次即停。派出后结束本轮，禁止 sleep、poll、反复 wait。
