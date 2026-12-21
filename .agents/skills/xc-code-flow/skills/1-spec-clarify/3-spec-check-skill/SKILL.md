---
name: 3-spec-check-skill
description: 核对分责写入和四个职责槽，并收口需求分析。触发：覆盖检查 / spec-check。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# 3-spec-check-skill

核对这次分责写入和四个职责槽，汇总第一步收口结果。原卡格式已在复制入口查过。

## 调用

```text
spec-check-skill --module <module>
```

`--module` 缺省读 `change.yaml.game_info.game_id`。

## 执行

1. 读取 `references/yaml/check.yaml` 并展开输入与输出；运行：
   ```bash
   py -3 skills/1-spec-clarify/1-spec-source-skill/scripts/tool-sc-cards.py check --module <module> --scope duty
   ```
   只记录原文未保真、卡号或顺序变化、分析槽缺失、顺序错误或为空。
2. 运行 `py -3 xc/tools/common/tool-common-analysis.py prepare --stage 1-spec --module-dir xtemp/<module>`；按生成的 `units.yaml` 分片派 `agents/spec-analyst.md`，注入输入、输出、指纹、检查项和基线需求目录，末尾贴该角色卡的「收尾硬卡」。检查项只覆盖四个职责槽。

基线需求目录读 `xc/profiles/<profile>/games/<game_id>.yaml` 的 `project_info.baseline_specs`。`<profile>` 取 `change.yaml.project_profile`，`<game_id>` 取 `change.yaml.game_info.game_id`。列表按书写顺序从近到远。本次差异原卡没写的事实，从第一项的编号原卡查起，写了就停，没有再查下一项。更近的一项已经写了，不用更远的一项覆盖。整份列表都没写，才记待确认。index 的功能点表和「不写」清单不是事实。目录不存在的一项跳过。列表为空或不存在时不沿用。
3. 全部分片完成后运行：
   ```bash
   py -3 xc/tools/common/tool-common-analysis.py merge --stage 1-spec --module-dir xtemp/<module>
   py -3 xc/tools/common/tool-common-analysis.py check --stage 1-spec --module-dir xtemp/<module> --gate
   ```
   只修分析扩展，复审受影响分片。待确认写入报告，不在本步改卡片，交给 `4-spec-resolve-skill`。原文未保真或分析槽错误写入报告；有待确认时不停止。没有待确认时本步失败。
4. 按展开的 `publish` 和 `output` 汇总分责写入和职责槽结果，以及前面步骤和分片的待确认项；阶段状态由编排入口的聚合闸门写入。

本 skill 无 `scripts/`。

## 禁止

禁止修改源需求，或以分责写入检查代替四个职责槽的语义复核。
