---
name: structure-spec
user-invocable: true
description: "把需求原文整理成第一步可用的结构化需求卡。"
---

> DSH：本技能可单独调用。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把工作区联接目录、`.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。

# structure-spec

这是需求澄清，接在 `/lock-brief` 前面。`/playline` 从第 1 阶段开始时，没有编号卡就会先执行本技能。身份只读 `req/xc_spce_info.json`。基线库在工作区内容包 `packs/<project_profile>/specs/`；库内 `index.md` 仍用 `knowledge/<库名>/` 声明父基线，脚本解析到 `packs/<project_profile>/specs/<库名>/`。

## 输入

- 原文：`req/source/requirement.md` 或 `source/requirement.md`（也可 `.txt`）
- 身份：`game_id`、`game_name`、`spec_info.spec_path`
- 工作目录：`run/<game_id>/spec-structure/`
- 正式产物：发布到 `spec_path`

先运行：

```bash
py -3 <技能包根>/scripts/brief/tool-sc-structure-status.py
```

- 退出码 0：`spec_path` 已有 `ST-*.md`，本步结束，不覆盖已有卡。
- 退出码 4：没有结构化卡，但有原文，继续转换。
- 退出码 2：原文和结构化卡都没有，停下来让用户补原文。

## 执行

玩法差异走 `skills/structure-spec/structure-diff/SKILL.md`。整理全文基座走 `skills/structure-spec/structure-full/SKILL.md`。检查基线自身走 `skills/structure-spec/baseline-update/SKILL.md`。默认做玩法差异。

差异流程按该技能的 5 步执行。第 1 步推荐基线后必须用 `ask_user_question` 确认，未确认不得进入第 2 步。第 5 步的待确认问题也用 `ask_user_question`，禁止打开画布或外部页面。确认后运行：

```bash
node <技能包根>/scripts/spec-structure/baseline-chain-tool/build-effective-baseline.mjs <game_name>
```

检查脚本：

```bash
node <技能包根>/skills/structure-spec/structure-diff/scripts/check-cards.js <game_name>
```

第 4 步通过后发布：

```bash
py -3 <技能包根>/scripts/brief/tool-sc-publish-structure.py --keep-existing
```

已有卡保持原样。本步不生成 `run/change.yaml`。

## 禁止

不读取 `tool-web` 设置。不写 `xtemp/`。不改内容包 `packs/<project_profile>/specs/` 里的基线正文，除非用户明确要求整理基座。
