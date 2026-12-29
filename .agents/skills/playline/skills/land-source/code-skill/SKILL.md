---
name: code-skill
description: 串联 code 两端：并行子 Agent 拉起 server 与 client。用于 land-source、逻辑写码、客户端写码。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# code-skill

读 `references/yaml/flow-server.yaml` / `flow-client.yaml` 的 `phases[]`（profile 只提供 `lanes` 与路径）：按 `mode` 串行或并行。`runner`：`main` 主 Agent 执行该 Skill；`agent` 派子 Agent。服务端失败后按端内编排卡汇总独立检查；客户端失败即停。

`phases[].mode` 只约束 skill 排队。进入子 skill 后按该 SKILL.md 派 `modules[]`，禁止把本 flow 的 `mode` 套到叶子。

两端各有一条流程：`flow-server.yaml` / `flow-client.yaml`，端内按各项 `mode` 和 `runner` 执行。`flow.yaml` 把 `server` 与 `client` 交给当前阶段会话，`runner: main`。禁止再派端编排子会话。

## 反定制前置（强制）

客户端 lane 开跑前执行：
`py -3 <技能包根>/scripts/client/tool-client-skill-generic-check.py --module-dir run/<module> --fail-on P0 --out run/<module>/land-source/runtime/skill_generic_check.md --json-out run/<module>/land-source/runtime/skill_generic_check.json`
非 0 即停（2=配置错误，3=扫描覆盖不完整）。游戏专属 ID / 名称 / 业务符号只能写到 `packs/<profile>/frameworks/client/<game_id>/client-delta.md`，禁止写回 `skills/write-blueprint/**/client` 与 `skills/land-source/**/client`。

同一位置再跑配置一致性校验：
`py -3 <技能包根>/scripts/client/tool-client-skill-config.py check`
非 0 即停：bundle.yaml 与 SKILL.md / flow-client.yaml 不一致（孤儿配置、模板缺失、skill 顺序漂移）时不许开跑；先修配置，不要靠改脚本绕过。

## 变更集前置（强制）

client lane 开跑前：

1. 知识库只向写码 Agent 注入**编码规则卡**：各 skill `bundle.yaml` 的 `input_files` 经 `tool-client-skill-config.py resolve` 按层展开编码规则卡（coding / eslint / naming + 本步规则卡）；功能说明/流程卡在 `lookup_paths`，按题检索，不整份注入。各步用卡清单见 `skills/playline/kb-sync-client/references/knowledge-usage-client.md`。代码事实（符号归属、基线清单）以 `blueprint/runtime/client_baseline_index.json` 为准。
2. `blueprint/runtime/client_change_set.yaml` 必须存在且 `changes` 非空；缺失回 blueprint 7-check。
3. land-source 0 输入校验必须通过；`action=no-change` 的文件禁止写，`edit` 只改 `target`，`create` 只建 `target`，`delete` 只删 `target`。
4. 写码完成后先跑 `6-code-client-req-regression-skill`（只对照原始需求，不对照详细设计）。有 `gap` 时写入回归报告，`status` 保持 `fail`，仍进入收口校验。禁止把 `gap` 改成 `pass`。然后跑 `scripts/client/tool-client-verify.py --stage code`；非 0 即停（一次进程跑完 dup/import/rule/view/ESLint，并强制跑 land-source phase-gate）。禁止修改 `scripts`、phase gate 清单和校验脚本来让闸门通过。

## 归属前置（服务端，强制）

server lane 开工先跑
`py -3 <技能包根>/scripts/common/tool-common-code-ownership.py --module-dir run/<module> --stage land-source`。
写码只认 `land-source/runtime/code_ownership.yaml`：`readonly`（系列/框架）禁止改，写 `compile_escalation.md` + `status=upstream_blocked`；`writable` 改已有文件前必须写 `code_auth_allow.yaml`。每个 code implementer 写/改前跑 `tool-ci-check-existing-code.py --check-file <target> --action modify`；非 0 即停。不授权、不询问、不卡住。

## 调用

```text
code-skill [--lane auto|server|client|both] [--phase <skill>]
```

--module 只读 run/change.yaml.game_info.game_id。`--lane` 缺省 `auto`：按 `profile.common.lanes` 解析，显式仅可收窄。

开工先跑 `py -3 <技能包根>/scripts/common/tool-common-flow-phase.py check --flow <技能包根>/skills/land-source/code-skill/references/yaml/flow.yaml`，非 0 即停。当前会话读取所选端的 `flow-<lane>.yaml` 和 `references/agents/lane-orchestrator.md`，按端内 phases 执行。多端时当前会话同时推进所选端；互不依赖的叶子按剩余容量切波派出。禁止再派端编排子会话。叶子由当前阶段会话直接派。派出后结束本轮，等子 Agent 完成通知。`--phase` 只用于单 skill 重跑（须在该端 `phases[]` 里）。禁止启动 `run_code.py`，由当前会话执行。

`runner: main`：开跑前 `py -3 <技能包根>/scripts/common/tool-common-pipeline-timer.py start --module <module> --stage 4`；结束（成功/失败）必须 `end --stage 4`，`end` 会打印本阶段耗时 + 全流程总耗时（2→3→4）。每个 phase 前后另跑 `start|end --stage 4 --step <子 skill 名>`，步骤耗时落 `runtime/step_timings.md`。同名步骤已结束再 start 只留最新一次，可在端内 `--scope` 重跑时覆盖同名行；还在计时再 start 保留第一次开始。

收尾统一 BOM（PowerShell 5.1 读 .md 不乱码）：
`py -3 <技能包根>/scripts/common/tool-common-utf8-bom.py --root run/<module>
py -3 <技能包根>/scripts/common/tool-common-check-md-encoding.py --root run/<module>`

收尾返工报告（必须把结论贴给用户）：
`py -3 <技能包根>/scripts/common/tool-common-rework-report.py --module <module> --stage 4`


## 需求驱动（强制）

模块 / 消息 / 字段只按 blueprint 的 dd_*.md 生成；brief / contract 只作为冻结契约，不在 land-source 重新推导。`data.yaml`、`core.yaml`、`logic.yaml`、`step.yaml` 的 `modules[]` 与各类枚举/词表只是闭集，不是全量清单。上游没有的项一律跳过，禁止补默认、禁止生成文件、禁止向用户提问。

## 端内串联

| `--lane` | yaml |
| --- | --- |
| `server` | `references/yaml/flow-server.yaml` |
| `client` | `references/yaml/flow-client.yaml` |

`<profile>` 取 `run/change.yaml.project_profile`。阶段 YAML 的 `<...>` 路径变量从 `packs/<profile>/profile.yaml` 的 `code_root` / `layout` / `files` / `ai` 展开。

## 路径变量（强制）

1. 读 `packs/<profile>/profile.yaml` 的 `code_root` / `layout` / `files`。
2. 先展开 `<game>` / `<series>`，再展开 `layout` / `files` 里的 `{...}` 引用。
3. 阶段 YAML 里所有 `<...>` 路径变量都用展开值替换；未定义的变量即停。
4. 展开后的路径必须存在；缺失即停，禁止猜路径。

## Runner 执行（强制）

- 严格按 flow 配置的 `runner` 执行：`main` 由本端主 Agent 执行 Skill，内部并行任务直接并发派子 Agent。`agent` 的 phase 由当前会话派 `subagent`。单独调用编号 Skill 时按 `main` 执行。
- phase 的 `mode` 只约束 phase 排队，不限制 Skill 内互不依赖任务的并行；并行不可用时停止并报告，不得串行代跑。

## 禁止

调度器不读 publish / rules / input 正文。
禁止 `mark_phase`。
禁止把 `flow-*.yaml` 的 `mode` 套到子 skill 的 `modules[]`。
不改 `land-source/` 下任何子 skill 正文。
禁止跨 skill 共用 agent 文件——各子 skill 有自己的 agent 文件。
