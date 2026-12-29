---
name: 3-spec-check-skill
description: 核对分责写入和四个职责槽，并收口需求分析。触发：覆盖检查 / spec-check。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 3-spec-check-skill

核对这次分责写入和四个职责槽，汇总第一步收口结果。原卡格式已在复制入口查过。

## 调用

```text
spec-check-skill --module <module>
```

`--module` 缺省读 `run/change.yaml.game_info.game_id`。

## 执行

1. 读取 `references/yaml/check.yaml` 并展开输入与输出；运行：
   ```bash
   py -3 <技能包根>/skills/lock-brief/brief-source-skill/scripts/tool-sc-cards.py check --module <module> --scope duty
   ```
   只记录原文未保真、卡号或顺序变化、分析槽缺失、顺序错误或为空。
2. 运行 `py -3 <技能包根>/scripts/common/tool-common-analysis.py prepare --stage brief --module-dir run/<module>`。按生成的 `units.yaml` 分片派 `agents/spec-analyst.md`，注入输入、输出、指纹、检查项和基线需求目录，末尾贴该角色卡的「收尾硬卡」。检查项只覆盖四个职责槽。
   - 每批最多 16 个，超出分批。
   - 每次派出前运行 `py -3 <技能包根>/scripts/common/tool-common-dispatch-budget.py take --module-dir run/<module> --stage brief --key check:<分片id> --limit 5`，非 0 即停。同一分片本步累计派出达到 5 次即停，本步失败。
   - 创建失败因为并发上限、且子 Agent 未启动时，运行同一脚本的 `release --key check:<分片id>` 退回本次计数，结束本轮；下一轮再派剩余分片。禁止立刻重派整批。
   - 派出后结束本轮，等子 Agent 回传。禁止 sleep、poll、反复 wait。
   - 某个子 Agent 返回时，若本批还有未回传的，只核对该分片 `output` 文件存在，立刻结束本轮。不要重读全部卡片，不要写长进度。
   - 子 Agent 返回后核对该分片 `output` 文件存在。缺失可重派，但同一分片本步累计派出不得超过 5 次。
   - 禁止在等待期间改卡片、写对照脚本或提前 merge。

基线需求目录读工作区 `req/xc_spce_info.json` 的 `project_info.baseline_specs`。列表按书写顺序从近到远。本次差异原卡没写的事实，从第一项的编号原卡查起，写了就停，没有再查下一项。更近的一项已经写了，不用更远的一项覆盖。整份列表都没写，才记待确认。index 的功能点表和「不写」清单不是事实。目录不存在的一项跳过。列表为空或不存在时不沿用。
3. 每个 `units.yaml` 分片的 `output` 文件都存在后，先运行：
   ```bash
   py -3 <技能包根>/scripts/common/tool-common-analysis.py check-shards --stage brief --module-dir run/<module>
   ```
   非 0 时只重派报错分片，禁止 merge，禁止手改分片 JSON。同一分片本步累计派出不得超过 5 次。格式通过后再运行：
   ```bash
   py -3 <技能包根>/scripts/common/tool-common-analysis.py merge --stage brief --module-dir run/<module>
   py -3 <技能包根>/scripts/common/tool-common-analysis.py check --stage brief --module-dir run/<module> --gate
   ```
   先按第 4 步写出 `spec_check_report.md`，再看闸门结果。待确认写入报告，不在本步改卡片，交给 `4-spec-resolve-skill`。配置编号、房规表行不是缺卡，不写入待确认。原文未保真或分析槽错误写入报告；有待确认时不停止。`check --gate` 仅因剩余 P0 或待确认返回非 0 时，本步仍算收口完成，不进入定点复核，不恢复 `_stale`，不改 `units.yaml`。没有待确认且仍有原文未保真或分析槽错误时，本步失败。没有待确认且检查通过时，本步通过。
4. 按展开的 `publish` 和 `output` 汇总分责写入和职责槽结果，以及前面步骤和分片的待确认项；阶段状态由编排入口的聚合闸门写入。

本 skill 无 `scripts/`。

## 禁止

禁止修改源需求，或以分责写入检查代替四个职责槽的语义复核。禁止在本步修改 `brief/stages` 卡片，禁止为通过闸门手改分片、恢复旧结果或自写复核脚本。禁止一次派出超过 16 个子 Agent。禁止同一分片累计派出超过 5 次。禁止 sleep、poll、反复 wait。禁止在分片文件缺失或 `check-shards` 未通过时 merge、写 `spec_check_report.md` 或进入 `4-spec-resolve-skill`。
