---
name: 3-contract-other-module-skill
description: >
  读 packs/<profile>/stage-yaml/<本skill目录名>/other.yaml，派 Agent 生成各模块概要，
  生成 hld 配置、流程、番型与双端 define 约定。用于 contract 第 3 步、单类重跑 --type。
  触发：hld_config / hld_flow / hld_fan / hld_define。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# contract-other-module-skill

读 `packs/<profile>/stage-yaml/<本skill目录名>/other.yaml` 的 `modules[]`，各派 1 个 Agent，按 `wave` 分批。

## 调用

```text
contract-other-module-skill --module <module> [--profile <profile>] [--type <类>]
```

--module 缺省读 `run/change.yaml.game_info.game_id`；--profile 缺省读 `run/change.yaml.project_profile`；
--type 取 config / flow / fan / define；缺省用 `other.yaml` 全部 type。参数未传入直接使用默认项，禁止反问。

> `<profile>` 取 `req/xc_spce_info.json` 的 `project_profile`；须与 `run/change.yaml` 的 `project_profile` 一致，缺失或不一致即停。读取 `packs/<profile>/stage-yaml/<本skill目录名>/other.yaml`。

## 执行

1. 读 `packs/<profile>/stage-yaml/<本skill目录名>/other.yaml`；有 `--type` 则按 `--type` 过滤。
2. 每条展开路径（替换 `<module>` / `<profile>`（YAML 里的 `<...>` 代码路径变量从 `packs/<profile>/profile.yaml` 的 `code_root` / `layout` / `files` / `ai` 取）；`knowledge/` → `<工作区>/packs/<project_profile>/`；`run/` / `req/` 相对会话工作区展开成完整路径；客户端卡片 `<template_id>` 取 `run/change.yaml` 的 `project_info.baseline_game_id`（缺失/空 → `10001`；模板目录不存在即停，禁止回落 `10001`），首个非空行是 `<!-- @template-ref: <parent> -->` 时改读 `frameworks/client/<parent>/<同一相对路径>`，最多 5 层、读到真实内容即停、断链即停）；缺该条已列输入则停手并注明。`stages/**/*.md` 不得整表注入，必须先跑下面这条，只把打印出的完整路径注入本 type：

```bash
py -3 <技能包根>/skills/freeze-contract/3-contract-other-module-skill/scripts/tool-da-list-route-stages.py \
  --module-dir run/<module> --type <type>
```

脚本非 0 即停，禁止回落为全部 `ST-*.md`。注入给子 Agent 的路径一律是展开后的完整路径，禁止给相对路径，只到工作区 `packs/<project_profile>/` 查找知识库。
2.1 按 `other.yaml` 的 `wave` 分批；同波可并行，上一波全部落盘后再派下一波。每批（含 step 3 的 config）派发前单独运行一条 `wave-start`，记下打印的波次 ID；该批完成后单独运行一条 `wave-end`。身份取本阶段 `runtime/stage_runs/contract.start.json` 的 `pipeline_id`、`run_id`，以及当前任务和会话。缺身份报错只记未采集，不阻断本批，不猜 ID。参数写在同一条 `py` 上：

```bash
py -3 <技能包根>/scripts/common/tool-common-flow-log.py wave-start --module-dir run/<module> --pipeline-id <pipeline_id> --stage-run-id <run_id> --task-id <task_id> --session-id <session_id> --stage contract --lane shared --name 概要-<wave>
py -3 <技能包根>/scripts/common/tool-common-flow-log.py wave-end --module-dir run/<module> --pipeline-id <pipeline_id> --stage-run-id <run_id> --task-id <task_id> --session-id <session_id> --wave-id <波次ID>
```
2.2 每条读取 `other.yaml` 的 `agent` 角色文件。缺 `agent` 时：`config` 用 `references/agents/config-architect.md`，其余用 `references/agents/module-architect.md`。
2.3 每条派 1 个 Agent。prompt 只填该角色文件「标准 Prompt 模板」代码块，路径全部换成已展开完整路径，末尾原文贴该角色「收尾硬卡」。禁止自写 prompt，禁止改写成「必须先完整阅读」，禁止另加 publish 模板外的产物要求。漏贴模板或收尾硬卡 = 该条未派成功，禁止当完成。
3. 同波条目按 2.3 一次派完。`type: config` 返回并写出 `hld_config.md` 后，由主 Agent 校验：

```bash
py -3 <技能包根>/skills/freeze-contract/4-contract-proto-skill/scripts/tool-da-check-config-spec.py \
  --module-dir run/<module>/contract

```

key 优先级：代码已有（`SetXxx`）> 知识库已点名 > 拼音兜底（去数字、取前 4 音节、冲突加序号、≤24 字符）。

4. 按 `wave` 升序分批（波次记账见 2.1）。同波派出后结束本轮，等子 Agent 完成通知。禁止 `send_message` 续聊、催促或改输入后再通知重读。累计等待满 20 分钟时，只核对该条 `output` 的完整路径：仍不存在则 `interrupt_agent` 该子 Agent，再按同一套模板和收尾硬卡**新派** 1 次；已存在但该子 Agent 仍未返回，则 `interrupt_agent`，保留已落盘文件，由主流程验文件并跑闸门。禁止 `Get-ChildItem` 轮询目录。子 Agent 返回后再验文件、再跑闸门。
5. 校验各 `output` 存在、非空、无占位；config / fan 须含冻结表；flow 禁空表。再跑闸门（非 0 即本步未完成，只按报告修）。闸门只由主 Agent 跑，子 Agent 禁止跑校验脚本：

```bash
py -3 <技能包根>/skills/freeze-contract/4-contract-proto-skill/scripts/tool-da-check-fan-freeze.py \
  --module-dir run/<module>/contract

py -3 <技能包根>/skills/freeze-contract/3-contract-other-module-skill/scripts/tool-da-check-hld-define.py \
  --module-dir run/<module> --gate
```

> 闸门非 0 或脚本崩溃时按 self_heal 表只回派对应子 Agent 补缺口（最多 1 次）。回派必须新派一只干净子会话，只注入路径、收尾硬卡和该闸门报告路径；禁止对旧会话 `send_message` 续聊。禁止主 Agent 代写，禁止主 Agent 读或改技能包校验脚本：

| 闸门 | 回派 type |
| --- | --- |
| `tool-da-check-config-spec.py` | config |
| `tool-da-check-fan-freeze.py` | fan |
| `tool-da-check-hld-define.py` | define |
| `tool-da-check-step-chain.py` | flow |

5.1 `flow` 落盘后追加两道闸门（非 0 即本步未完成，新派 flow 子 Agent 只修缺口 1 次，禁止对旧会话续聊，禁止代写）：

```bash
py -3 <技能包根>/skills/freeze-contract/4-contract-proto-skill/scripts/tool-da-check-step-chain.py \
  --module-dir run/<module>/contract
```

`config` 与 `flow` 落盘后，基础概要即协议输入；不再生成槽位/名册，Relink 与协议检查在协议阶段按 `hld_flow` / `hld_proto` 执行。

完成后在 `/playline` 中调用 `tool-common-flow-log.py emit`：`stage=contract`、`lane=shared`、`skill=3-contract-other-module-skill`，填写结论与逐项证据路径；再打印：`✅ <type> 已完成`。

## 禁止

- 主 Agent 只读 `other.yaml` 与本条 `agent` 角色文件；禁止探目录；禁止读 publish / rules / input 正文。
- 派发 prompt 必须原文粘贴角色文件的标准模板和收尾硬卡。
- config 由 config-architect 对照需求和基线设计；脚本只校验。
- 决策层不脚本化：阶段/消息/字段/继承关系仍由 Agent 判断。
- 闸门脚本失败或崩溃：只按报告新派对应子 Agent，禁止对旧会话 `send_message` 续聊，禁止主 Agent 打开、调试或修改技能包脚本。
- 子 Agent 先读 `routes.yaml`，只打开本 type 命中的 stage 文件；同一文件最多 Read 2 次；读完本切片立刻落盘。
- 同波派出后主 Agent 结束本轮，等完成通知。累计 20 分钟产物仍不存在时，只核对该 `output` 路径，中断并新派 1 次。产物已存在但子 Agent 仍未返回时，中断并保留已落盘文件，由主流程跑闸门。禁止 `Get-ChildItem` 轮询，禁止 `send_message` 续聊，禁止子 Agent 自己跑闸门。
