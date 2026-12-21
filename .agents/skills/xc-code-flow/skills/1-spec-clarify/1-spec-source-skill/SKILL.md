---
name: 1-spec-source-skill
description: 复制编号需求卡并记录文件哈希。用于需求分析输入准备。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# 1-spec-source-skill

读取 `references/yaml/source.yaml`，交付编号原卡与阶段标题，不复制无编号内容。

## 调用

```text
spec-source-skill --module <module>
```

`--module` 缺省读 `change.yaml.game_info.game_id`；需求目录读 `change.yaml.spec_info.spec_path`。

## 执行

1. 创建访问审计并冻结环境：
   ```bash
   py -3 <技能包根>/xc/tools/common/tool-common-access-audit.py --module-dir xtemp/<module> --init
   py -3 <技能包根>/xc/tools/common/tool-common-env-lock.py --module-dir xtemp/<module> --action write
   ```
2. 运行 `py -3 <技能包根>/skills/1-spec-clarify/1-spec-source-skill/scripts/tool-sc-cards.py inventory --module <module>`；按清单核对每张编号卡的完整行范围，写入 `1-spec/runtime/card_selection.json`：逐文件保留 `path` / `sha256`，填写 `stage_line` 与 `cards` 的 `id` / `start` / `end`；无编号卡的文件填空列表和空阶段行。
3. 按 `source.yaml` 的输入和输出，执行：
   ```bash
   py -3 <技能包根>/skills/1-spec-clarify/1-spec-source-skill/scripts/tool-sc-cards.py copy --module <module> --plan xtemp/<module>/1-spec/runtime/card_selection.json
   ```
   复制时把本文档没有声明的编号都换成「按照父类实现」，表示沿用基类。父库按实际编号查找，卡号和房规表编号都算。父库已有的、房规表没有的、两边都找不到的，都按这一句。不改源需求。改动清单写 `1-spec/runtime/parent_ref_rewrites.md`。
4. 检查清单和复制文件已生成；重号、范围错误或旧输出存在时停止并报告。然后运行 `py -3 <技能包根>/skills/1-spec-clarify/1-spec-source-skill/scripts/tool-sc-cards.py check --module <module> --scope source`。原槽、未知卡型、重号，或副本里还留着未声明编号时停止。已经换成「按照父类实现」的不因此失败。这一步不要求分析槽。

## 禁止

禁止读取或复制 `index.md`、从索引追溯基线、改写源需求或生成新 ID。
