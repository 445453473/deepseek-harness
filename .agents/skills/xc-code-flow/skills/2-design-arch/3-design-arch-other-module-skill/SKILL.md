---
name: 3-design-arch-other-module-skill
description: >
  读 references/yaml/<profile>/other.yaml，派 Agent 生成各模块概要，
  生成 hld 配置、流程、番型与双端 define 约定。用于 design-arch 第 3 步、单类重跑 --type。
  触发：hld_config / hld_flow / hld_fan / hld_define。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# design-arch-other-module-skill

读 `references/yaml/<profile>/other.yaml` 的 `modules[]`，各派 1 个 Agent，按 `wave` 分批。

## 调用

```text
design-arch-other-module-skill --module <module> [--profile <profile>] [--type <类>]
```

--module 缺省读 `change.yaml.game_info.game_id`；--profile 缺省读 `change.yaml.project_profile`；
--type 取 config / flow / fan / define；缺省用 `other.yaml` 全部 type。参数未传入直接使用默认项，禁止反问。

> `<profile>` 取 `doc/xc_spce_info.json` 的 `project_profile`；须与 `xtemp/change.yaml` 的 `project_profile` 一致，缺失或不一致即停。读取 `references/yaml/<profile>/other.yaml`。

## 执行

1. 读 `references/yaml/<profile>/other.yaml`；有 `--type` 则按 `--type` 过滤。
2. 每条展开路径（替换 `<module>` / `<profile>`（YAML 里的 `<...>` 代码路径变量从 `xc/profiles/<profile>/profile.yaml` 的 `code_root` / `layout` / `files` / `ai` 取）；`knowledge/` → `xc/knowledge/`；客户端卡片 `<template_id>` 取 `xtemp/change.yaml` 的 `project_info.baseline_game_id`（缺失/空 → `10001`；模板目录不存在即停，禁止回落 `10001`），首个非空行是 `<!-- @template-ref: <parent> -->` 时改读 `frameworks/client/<profile>/<parent>/<同一相对路径>`，最多 5 层、读到真实内容即停、断链即停）；缺该条已列输入则停手并注明。
2.1 按 `other.yaml` 的 `wave` 分批；同波可并行，上一波全部落盘后再派下一波。每批（含 step 3 的 config）派发前单独运行一条 `wave-start`，记下打印的波次 ID；该批完成后单独运行一条 `wave-end`。身份取本阶段 `runtime/stage_runs/2-arch.start.json` 的 `pipeline_id`、`run_id`，以及当前任务和会话。缺身份报错只记未采集，不阻断本批，不猜 ID。参数写在同一条 `py` 上：

```bash
py -3 <技能包根>/xc/tools/common/tool-common-flow-log.py wave-start --module-dir xtemp/<module> --pipeline-id <pipeline_id> --stage-run-id <run_id> --task-id <task_id> --session-id <session_id> --stage 2-arch --lane shared --name 概要-<wave>
py -3 <技能包根>/xc/tools/common/tool-common-flow-log.py wave-end --module-dir xtemp/<module> --pipeline-id <pipeline_id> --stage-run-id <run_id> --task-id <task_id> --session-id <session_id> --wave-id <波次ID>
```
3. `type: config` 按 `input_files` 派 config-architect 写 `hld_config.md`，校验：

```bash
py -3 <技能包根>/skills/2-design-arch/4-design-arch-proto-skill/scripts/tool-da-check-config-spec.py \
  --module-dir xtemp/<module>/2-arch

```

key 优先级：代码已有（`SetXxx`）> 知识库已点名 > 拼音兜底（去数字、取前 4 音节、冲突加序号、≤24 字符）。

4. 其余条目按 `other.yaml` 的角色、输入和输出派 Agent，按 `wave` 升序分批（波次记账见 2.1）；末贴对应收尾硬卡。
5. 校验各 `output` 存在、非空、无占位；config / fan 须含冻结表；flow 禁空表。再跑闸门（非 0 即本步未完成，只按报告修）：

```bash
py -3 <技能包根>/skills/2-design-arch/4-design-arch-proto-skill/scripts/tool-da-check-fan-freeze.py \
  --module-dir xtemp/<module>/2-arch

py -3 <技能包根>/skills/2-design-arch/3-design-arch-other-module-skill/scripts/tool-da-check-hld-define.py \
  --module-dir xtemp/<module> --gate
```

> 闸门非 0 时按 self_heal 表只回派对应子 Agent 补缺口（最多 1 次），禁止主 Agent 代写：

| 闸门 | 回派 type |
| --- | --- |
| `tool-da-check-config-spec.py` | config |
| `tool-da-check-fan-freeze.py` | fan |
| `tool-da-check-hld-define.py` | define |
| `tool-da-check-step-chain.py` | flow |

5.1 `flow` 落盘后追加两道闸门（非 0 即本步未完成，回派 flow 子 Agent 只修缺口 1 次，禁止代写）：

```bash
py -3 <技能包根>/skills/2-design-arch/4-design-arch-proto-skill/scripts/tool-da-check-step-chain.py \
  --module-dir xtemp/<module>/2-arch
```

`config` 与 `flow` 落盘后，基础概要即协议输入；不再生成槽位/名册，Relink 与协议检查在协议阶段按 `hld_flow` / `hld_proto` 执行。

完成后在 `/xc-flow` 中调用 `flow_step_receipt`：`stage=2-arch`、`lane=shared`、`skill=3-design-arch-other-module-skill`，填写结论与逐项证据路径；再打印：`✅ <type> 已完成`。

## 禁止

- 主 Agent 只读 `other.yaml`；禁止探目录；禁止读 publish / rules / input 正文。
- config 由 config-architect 对照需求和基线设计；脚本只校验。
- 决策层不脚本化：阶段/消息/字段/继承关系仍由 Agent 判断。
