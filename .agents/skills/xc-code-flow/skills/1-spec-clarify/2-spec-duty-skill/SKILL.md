---
name: 2-spec-duty-skill
description: 按实际需求补全原卡端侧职责和协作边界。原文复制之后执行。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# 2-spec-duty-skill

按需求文件补充端侧职责和协作边界。

## 调用

```text
spec-duty-skill --module <module>
```

`--module` 缺省读 `change.yaml.game_info.game_id`；`<profile>` 取 `xc_spce_info.json.project_profile`，与 `change.yaml.project_profile` 不一致时停止。

## 执行

1. 读取 `references/yaml/duty.yaml`，展开 `{input_files}` 和各文件的 `output` 为完整路径；缺必需输入时停止。
2. 按 `stages` 中的文件派 `agents/duty-completer.md`，每个文件一名 Agent，单批不超过 `max_agents_per_stage`；每批前按 `flow-log-spec.md` 单独运行带身份参数的 `wave-start --name 端侧分责`，记下返回的波次 ID；该批完成后单独运行 `wave-end --wave-id <波次ID>`。缺身份只记未采集，不阻断本批。注入该文件和展开后的输入，末尾贴该角色卡的「收尾硬卡」。
3. 汇总子 Agent 返回的缺口供最终报告使用。运行 `py -3 skills/1-spec-clarify/1-spec-source-skill/scripts/tool-sc-cards.py check --module <module> --scope duty`。只核对原文保真、卡号顺序，以及四个分析槽已追加且非空。非 0 时记录缺口，只修相应分析槽并复验。

本 skill 无 `scripts/`。

## 禁止

禁止修改源需求和原卡槽位；不得仅凭 Agent 回包判定完成。
