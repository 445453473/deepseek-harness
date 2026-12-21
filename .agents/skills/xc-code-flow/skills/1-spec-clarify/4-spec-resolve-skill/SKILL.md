---
name: 4-spec-resolve-skill
description: 收口有待确认时反问，并把选定事实写入生成副本。用于需求分析。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# 4-spec-resolve-skill

收口报告里的待确认由人选定后，写入 `1-spec/stages` 副本的「澄清」槽，再复检。

## 调用

```text
spec-resolve-skill --module <module>
```

`--module` 缺省读 `change.yaml.game_info.game_id`。

## 执行

1. 读取 `1-spec/spec_check_report.md`、`1-spec/runtime/analysis/report.md` 和分责写入检查结果。没有待确认且该检查通过时，本步通过，不提问。没有待确认但仍有原文未保真或分析槽错误时，本步失败。有待确认时继续处理；原文保真、分析槽错误、FGUI 子项都不提问、不用澄清改原槽，留到第 6 点复检。
2. 先按 `3-spec-check-skill` 的 `project_info.baseline_specs` 顺序处理可沿用的条目，不提问。本次差异原卡没写的事实从第一项编号原卡查起，写了就停，没有再查下一项。命中后直接在生成副本写「澄清」：`沿用<name>。` 后接该项原句和 `文件:行`。更近的一项已经写了，不改用更远的一项。其余待确认才单独提问，至少两个选项。第一项用本次原卡已写的事实，并标为推荐。原卡已经写明取值的配置编号不再提问。界面位置不提问。列表里已经写明的事实不再做成选项。
3. 需要提问的条目未得到选择就停止。不编造答案，不写澄清。沿用基座不需要选择。
4. 只改 `xtemp/<module>/1-spec/stages/` 中被沿用或被问到的卡。四个职责槽之后追加一行 `- **澄清**：`，写入基座原句或选定事实。一张卡多条事实写在同一槽，用句号分开。
5. 先重新准备分片：
   ```bash
   py -3 xc/tools/common/tool-common-analysis.py prepare --stage 1-spec --module-dir xtemp/<module>
   ```
   再按改过的文件重派 `3-spec-check-skill/agents/spec-analyst.md`，注入本文件和澄清规则，末尾贴该角色卡的「收尾硬卡」。指纹用新的 `units.yaml`。全部分片完成后运行：
   ```bash
   py -3 xc/tools/common/tool-common-analysis.py merge --stage 1-spec --module-dir xtemp/<module>
   py -3 xc/tools/common/tool-common-analysis.py check --stage 1-spec --module-dir xtemp/<module> --gate
   py -3 skills/1-spec-clarify/1-spec-source-skill/scripts/tool-sc-cards.py check --module <module> --scope duty
   ```
   按结果重写 `spec_check_report.md`。澄清已写明的事实不再保留为 P0。
6. 需要提问的条目选择未覆盖、澄清后仍有 P0，或分责写入检查仍有原文未保真、分析槽错误，本步失败。已沿用基座的事实不再算未覆盖。

## 禁止

禁止修改 `doc` 下的需求原文。需要提问的条目，在得到选择前不写澄清。禁止用澄清改原槽、改编号或新增编号卡。
