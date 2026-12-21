---
name: 5-design-detail-ai-skill
description: >
  读 references/yaml/<profile>/ai.yaml，派 ai-designer 生成 AI 回放 / 场景详设 dd_ai.md。
  在交卷校验之前执行，触发：dd_ai / AI 模块 / 回放 / 场景。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# 5-design-detail-ai-skill

读 `references/yaml/<profile>/ai.yaml` 的 `modules[]`（`type: ai`），派 1 个 `ai-designer` 写 `dd_ai.md`，再跑闸门。失败即停。

## 调用

```text
5-design-detail-ai-skill --module <module> [--profile <profile>]
```

`--module` 缺省读 `change.yaml.game_info.game_id`；`--profile` 缺省读 `change.yaml.project_profile`；`series` / `game` 读 `change.yaml.game_info`。参数未传入直接用默认项，禁止反问。

> `<profile>` 取 `doc/xc_spce_info.json` 的 `project_profile`；须与 `xtemp/change.yaml` 的 `project_profile` 一致，缺失或不一致即停。读取 `references/yaml/<profile>/ai.yaml`。

## 执行

1. 读 `references/yaml/<profile>/ai.yaml`，展开路径（替换 `<module>` / `<series>` / `<game>` / `<profile>`；`<...>` 路径变量从 `xc/profiles/<profile>/profile.yaml` 的 `code_root` / `layout` / `files` / `ai` 取；`knowledge/` → `xc/knowledge/`）。`input_files` 必读，其中协议只用来覆盖冻结表。`lookup_paths` 只检索：原卡按 ID，基线按符号，禁止整份读取。
2. 缺对应 input：停手并注明，禁止编造。
3. 派 1 个 `ai-designer`：prompt 填 `references/agents/ai-designer.md` 的标准模板，分别注入全部展开的 `input_files` 和 `lookup_paths`，末贴收尾硬卡；只写 `3-design/server/dd_ai.md`。
4. 校验 `dd_ai.md` 存在、非空、无 TBD / 占位。
5. 闸门：

```bash
py -3 <技能包根>/skills/3-design-detail/5-design-detail-ai-skill/scripts/tool-dd-check-ai.py \
  --module-dir xtemp/<module>
```

非 0 只按 `3-design/runtime/ai_check.md` 修 `dd_ai.md`，重派 1 次；第二次仍红停手。

完成后打印：`✅ dd-ai 已完成`。

## 输出

- `3-design/server/dd_ai.md`
- `3-design/runtime/ai_check.md`

## 禁止

- 不改 1-spec / 2-arch / proto；不写代码。
- 不写 `interface/` / `external_interface.h` 的方法；不把回放逻辑写进 Step / Context。
- 不新起名册之外的协议名、阶段名、类名。
- 本 skill 无编排脚本；闸门脚本只校验详设结构。
