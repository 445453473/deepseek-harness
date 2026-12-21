---
name: code-skill
description: 串联 code 两端：并行 cmd 拉起 server 与 client。用于 4-code、逻辑写码、客户端写码。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# code-skill

读 `references/yaml/flow-server.yaml` / `flow-client.yaml` 的 `phases[]`（profile 只提供 `lanes` 与路径）：按 `mode` 串行或并行。`runner`：`main` 主 Agent 执行该 Skill；`agent` 派子 Agent；`opencode` 后台运行 CLI；`cmd` 为每个叶子任务打开并保留独立可视化终端，Windows 使用 CMD，macOS 使用 Terminal.app。缺省 `cmd`。服务端失败后按端内编排卡汇总独立检查；客户端失败即停。

`phases[].mode` 只约束 skill 排队。进入子 skill 后按该 SKILL.md 派 `modules[]`，禁止把本 flow 的 `mode` 套到叶子。

两端各有一条流程：`flow-server.yaml` / `flow-client.yaml`，端内按各项 `mode` 和 `runner` 执行。`flow.yaml` 把 `server` 与 `client` 做成 `mode: parallel` + `runner: cmd`，各开一个独立会话根。

## 反定制前置（强制）

客户端 lane 开跑前执行：
`py -3 <技能包根>/xc/tools/client/tool-client-skill-generic-check.py --module-dir xtemp/<module> --fail-on P0 --out xtemp/<module>/4-code/runtime/skill_generic_check.md --json-out xtemp/<module>/4-code/runtime/skill_generic_check.json`
非 0 即停（2=配置错误，3=扫描覆盖不完整）。游戏专属 ID / 名称 / 业务符号只能写到 `xc/knowledge/frameworks/client/<profile>/<game_id>/client-delta.md`，禁止写回 `skills/3-design-detail/**/client` 与 `skills/4-code/**/client`。

同一位置再跑配置一致性校验：
`py -3 <技能包根>/xc/tools/client/tool-client-skill-config.py check`
非 0 即停：bundle.yaml 与 SKILL.md / flow-client.yaml 不一致（孤儿配置、模板缺失、skill 顺序漂移）时不许开跑；先修配置，不要靠改脚本绕过。

## 变更集前置（强制）

client lane 开跑前：

1. 知识库只向写码 Agent 注入**编码规则卡**：各 skill `bundle.yaml` 的 `input_files` 经 `tool-client-skill-config.py resolve` 按层展开编码规则卡（coding / eslint / naming + 本步规则卡）；功能说明/流程卡在 `lookup_paths`，按题检索，不整份注入。各步用卡清单见 `skills/xc-flow/kb-sync-client/references/knowledge-usage-client.md`。代码事实（符号归属、基线清单）以 `3-design/runtime/client_baseline_index.json` 为准。
2. `3-design/runtime/client_change_set.yaml` 必须存在且 `changes` 非空；缺失回 3-design 7-check。
3. 4-code 0 输入校验必须通过；`action=no-change` 的文件禁止写，`edit` 只改 `target`，`create` 只建 `target`，`delete` 只删 `target`。
4. 写码完成后先跑 `6-code-client-req-regression-skill`（只对照原始需求，不对照详细设计）。有 `gap` 时写入回归报告，`status` 保持 `fail`，仍进入收口校验。禁止把 `gap` 改成 `pass`。然后跑 `xc/tools/client/tool-client-verify.py --stage code`；非 0 即停（一次进程跑完 dup/import/rule/view/ESLint，并强制跑 4-code phase-gate）。禁止修改 `xc/tools`、phase gate 清单和校验脚本来让闸门通过。

## 归属前置（服务端，强制）

server lane 开工先跑
`py -3 <技能包根>/xc/tools/common/tool-common-code-ownership.py --module-dir xtemp/<module> --stage 4-code`。
写码只认 `4-code/runtime/code_ownership.yaml`：`readonly`（系列/框架）禁止改，写 `compile_escalation.md` + `status=upstream_blocked`；`writable` 改已有文件前必须写 `code_auth_allow.yaml`。每个 code implementer 写/改前跑 `tool-ci-check-existing-code.py --check-file <target> --action modify`；非 0 即停。不授权、不询问、不卡住。

## 调用

```text
code-skill [--lane auto|server|client|both] [--phase <skill>] [--opencode-bin <path>] [--dry-run]
```

--module 只读 change.yaml.game_info.game_id。`--lane` 缺省 `auto`：按 `profile.common.lanes` 解析，显式仅可收窄。

`opencode` / `cmd`：不带 `--phase` 按 yaml 启动所选端；`--phase` 只用于单 skill 重跑（须在该端 `phases[]` 里）。端内校验通过后写 `lane-{server|client}.done`（内容 `0`）；编排器等全部所选端的 `.done`，无需等用户关终端。`--lane both` 且在 Windows 时，脚本加 `--detach`，启动成功后主会话只执行一次同脚本 `--wait <编排目录>`，不循环读 `result.json`、`.done` 或 PID；这次等待被打断时先结束等待，再 `--stop <编排目录>`。单端不加 `--detach`，这一次调用自己阻塞到结束。可视化终端启动失败即失败停止，**禁止**降级为后台 `opencode run`。重派或续跑已开过可视化终端的某一端时，禁止主会话执行 `opencode run` / `opencode.CMD run`（含 `-s`、`--session`、`--format json`，以及把输出收进当前工具）。只能在该端原来的 CMD 里续跑，或再开一个可视化 CMD；开不出来就停并报告。

`runner: main`：开跑前 `py -3 <技能包根>/xc/tools/common/tool-common-pipeline-timer.py start --module <module> --stage 4`；结束（成功/失败）必须 `end --stage 4`，`end` 会打印本阶段耗时 + 全流程总耗时（2→3→4）。每个 phase 前后另跑 `start|end --stage 4 --step <子 skill 名>`，步骤耗时落 `runtime/step_timings.md`。同名步骤已结束再 start 只留最新一次，可在端内 `--scope` 重跑时覆盖同名行；还在计时再 start 保留第一次开始。

收尾统一 BOM（PowerShell 5.1 读 .md 不乱码）：
`py -3 <技能包根>/xc/tools/common/tool-common-utf8-bom.py --root xtemp/<module>
py -3 <技能包根>/xc/tools/common/tool-common-check-md-encoding.py --root xtemp/<module>`

收尾返工报告（必须把结论贴给用户）：
`py -3 <技能包根>/xc/tools/common/tool-common-rework-report.py --module <module> --stage 4`

```bash
python3 <技能包根>/skills/4-code/code-skill/scripts/run_code.py \
  [--lane server|client|both] \
  [--phase <skill>] \
  [--opencode-bin "$OPENCODE_BIN"] \
  [--dry-run]
```

CLI 默认 `cmd`；未在 PATH 时用 `--opencode-bin` / `OPENCODE_BIN`。日志：`xtemp/<module>/4-code/.orchestration/<run-id>/`

## 需求驱动（强制）

模块 / 消息 / 字段只按 3-design 的 dd_*.md 生成；1-spec / 2-arch 只作为冻结契约，不在 4-code 重新推导。`data.yaml`、`core.yaml`、`logic.yaml`、`step.yaml` 的 `modules[]` 与各类枚举/词表只是闭集，不是全量清单。上游没有的项一律跳过，禁止补默认、禁止生成文件、禁止向用户提问。

## 端内串联

| `--lane` | yaml |
| --- | --- |
| `server` | `references/yaml/flow-server.yaml` |
| `client` | `references/yaml/flow-client.yaml` |

`<profile>` 取 `change.yaml.project_profile`。阶段 YAML 的 `<...>` 路径变量从 `xc/profiles/<profile>/profile.yaml` 的 `code_root` / `layout` / `files` / `ai` 展开。

## 路径变量（强制）

1. 读 `xc/profiles/<profile>/profile.yaml` 的 `code_root` / `layout` / `files`。
2. 先展开 `<game>` / `<series>`，再展开 `layout` / `files` 里的 `{...}` 引用。
3. 阶段 YAML 里所有 `<...>` 路径变量都用展开值替换；未定义的变量即停。
4. 展开后的路径必须存在；缺失即停，禁止猜路径。

## Runner 执行（强制）

- 严格按 flow 配置的 `runner` 执行：`main` 由本端主 Agent 执行 Skill，内部并行任务直接并发派子 Agent，禁止调用 workflow；`workflow` 的 phase 走端内编排卡的 `flow_manager.js`，由子会话执行 Skill，内部池化按该 Skill 执行。单独调用编号 Skill 时按 `main` 执行。
- phase 的 `mode` 只约束 phase 排队，不限制 Skill 内互不依赖任务的并行；并行不可用时停止并报告，不得串行代跑。`cmd`/`opencode` 不得静默改为主 Agent 串行。

## 禁止

调度器不读 publish / rules / input 正文。
禁止 `mark_phase`。
禁止把 `flow-*.yaml` 的 `mode` 套到子 skill 的 `modules[]`。
不改 `4-code/` 下任何子 skill 正文。
禁止跨 skill 共用 agent 文件——各子 skill 有自己的 agent 文件。
