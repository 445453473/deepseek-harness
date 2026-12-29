---
name: 4-spec-resolve-skill
description: 收口有待确认时反问，并把选定事实写入生成副本。用于需求分析。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 4-spec-resolve-skill

收口报告里的待确认由人选定后，写入 `brief/stages` 副本的「澄清」槽，再复检。

## 调用

```text
spec-resolve-skill --module <module>
```

`--module` 缺省读 `run/change.yaml.game_info.game_id`。

## 执行

1. 读取 `brief/spec_check_report.md`、`brief/runtime/analysis/report.md` 和分责写入检查结果。没有待确认且该检查通过时，本步通过，不提问。没有待确认但仍有原文未保真或分析槽错误时，本步失败。有待确认时继续处理；原文保真、FGUI 子项都不提问、不用澄清改原槽。职责槽写入了原卡或已沿用基线已经否定、或原卡没有的规则，按第 4 步改正职责槽，不提问。
2. 先按 `3-spec-check-skill` 的 `project_info.baseline_specs` 顺序处理可沿用的条目，不提问。本次差异原卡没写的事实从第一项编号原卡查起，写了就停，没有再查下一项。命中后直接在生成副本写「澄清」：`沿用<name>。` 后接该项原句和单个 `文件:行`。更近的一项已经写了，不改用更远的一项。其余待确认才单独提问，至少两个选项。第一项用本次原卡已写的事实，并标为推荐。原卡已经写明取值的配置编号不再提问。配置编号、房规表行已经出现在本玩法卡片里的，不提问。界面位置不提问。列表里已经写明的事实不再做成选项。
3. 需要提问的条目未得到选择就停止。不编造答案，不写澄清。沿用基座不需要选择。
4. 只改 `run/<module>/brief/stages/` 中被沿用、被问到、或职责槽与原卡冲突的卡。四个职责槽之后追加一行 `- **澄清**：`，写入基座原句或选定事实。一张卡多条事实写在同一槽，用句号分开。职责槽与原卡或已沿用基线冲突时，只改生成副本里对应的服务端职责、客户端职责、协作边界、状态与恢复，使其承接原卡结果，不改原槽、不改编号。
5. 先重新准备分片：
   ```bash
   py -3 <技能包根>/scripts/common/tool-common-analysis.py prepare --stage brief --module-dir run/<module>
   ```
   再只重派改过的分片：`units.yaml` 的 REVIEW 列表、`output` 缺失、或已写 JSON 的 `inputs_hash` 与清单不一致的分片。未改动且指纹仍一致的分片保留原 JSON。派 `3-spec-check-skill/agents/spec-analyst.md`，注入本文件和澄清规则，末尾贴该角色卡的「收尾硬卡」。指纹用新的 `units.yaml`。禁止手写改哈希的脚本，禁止手改分片 JSON。
   - 每批最多 16 个，超出分批。
   - 每次派出前运行 `py -3 <技能包根>/scripts/common/tool-common-dispatch-budget.py take --module-dir run/<module> --stage brief --key resolve:<分片id> --limit 5`，非 0 即停。同一分片本步累计派出达到 5 次即停，本步失败。
   - 创建失败因为并发上限、且子 Agent 未启动时，运行同一脚本的 `release --key resolve:<分片id>` 退回本次计数，结束本轮；下一轮再派剩余分片。禁止立刻重派整批。
   - 派出后结束本轮，等子 Agent 回传。禁止 sleep、poll、反复 wait。
   - 某个子 Agent 返回时，若本批还有未回传的，只核对该分片 `output` 文件存在，立刻结束本轮。不要重读全部卡片，不要写长进度。
   - 子 Agent 返回后核对该分片 `output` 文件存在。缺失可重派，但同一分片本步累计派出不得超过 5 次。
   - 分析 Agent 只写新的分片结果，不手改旧 JSON，不恢复 `_stale`。每个分片 `output` 文件都存在后先运行：
   ```bash
   py -3 <技能包根>/scripts/common/tool-common-analysis.py check-shards --stage brief --module-dir run/<module>
   ```
   非 0 时只重派报错分片，禁止 merge。格式通过后再运行：
   ```bash
   py -3 <技能包根>/scripts/common/tool-common-analysis.py merge --stage brief --module-dir run/<module>
   py -3 <技能包根>/scripts/common/tool-common-analysis.py check --stage brief --module-dir run/<module> --gate
   py -3 <技能包根>/skills/lock-brief/brief-source-skill/scripts/tool-sc-cards.py check --module <module> --scope duty
   ```
   按结果重写 `spec_check_report.md`。澄清已写明、或职责槽已按原卡改正的事实不再保留为 P0。
6. 需要提问的条目选择未覆盖、澄清或职责槽改正后仍有 P0，或分责写入检查仍有原文未保真、分析槽错误，本步失败。已沿用基座的事实不再算未覆盖。

## 禁止

禁止修改 `doc` 下的需求原文。需要提问的条目，在得到选择前不写澄清。禁止用澄清改原槽、改编号或新增编号卡。禁止一次派出超过 16 个子 Agent。禁止同一分片累计派出超过 5 次。禁止 sleep、poll、反复 wait。禁止手写改哈希脚本或手改分片 JSON。禁止在分片文件缺失或 `check-shards` 未通过时 merge、重写 `spec_check_report.md`。
