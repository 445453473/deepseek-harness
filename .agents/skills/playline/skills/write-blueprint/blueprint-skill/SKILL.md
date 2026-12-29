---
name: blueprint-skill
description: 串联 blueprint 三端：并行子 Agent 拉起 server、client 与 test。用于 write-blueprint、详细设计。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# blueprint-skill

读 `references/yaml/flow-server.yaml` / `flow-client.yaml` / `flow-test.yaml` 的 `phases[]`（profile 只提供 `lanes` 与路径）：按 `mode` 串行或并行。`runner`：`main` 主 Agent 执行该 Skill；`agent` 派子 Agent。服务端失败后按端内编排卡汇总独立检查；客户端与测试端失败即停。

`phases[].mode` 只约束 skill 排队。进入子 skill 后按该 SKILL.md 派 `modules[]`，禁止把本 flow 的 `mode` 套到叶子。

三端各有一条流程：`flow-server.yaml` / `flow-client.yaml` / `flow-test.yaml`，端内按各项 `mode` 和 `runner` 执行。`flow.yaml` 把 `server`、`client`、`test` 交给当前阶段会话，`runner: main`。禁止再派端编排子会话。

## 调用

**开工先确认归属**：执行 `py -3 <技能包根>/scripts/common/tool-common-code-ownership.py --module-dir run/<module> --stage blueprint`，读本阶段 `runtime/code_ownership.yaml`；失败即停。

```text
blueprint-skill [--lane auto|server|client|test|both|three|server,test] [--phase <skill>]
```

--module 只读 run/change.yaml.game_info.game_id。`--lane` 缺省 `auto`：server、client、test 都启用时为 `three`；测试端关闭时为双端或唯一启用的一端。显式 `both` 只并行服务端和客户端。口述组合用逗号，例如 `server,test`。`test: false` 时不能选测试端或三端。

开工先跑 `py -3 <技能包根>/scripts/common/tool-common-flow-phase.py check --flow <技能包根>/skills/write-blueprint/blueprint-skill/references/yaml/flow.yaml`，非 0 即停。当前会话读取所选端的 `flow-<lane>.yaml` 和 `references/agents/lane-orchestrator.md`，按端内 phases 执行。多端时当前会话同时推进所选端；互不依赖的叶子按剩余容量切波派出。禁止再派端编排子会话。叶子（含 `unit-router`）由当前阶段会话直接派。派出后结束本轮，等子 Agent 完成通知。`--phase` 只用于单 skill 重跑（须在该端 `phases[]` 里）。禁止启动 `run_design_detail.py`，由当前会话执行。

叶子派出后结束本轮，等子 Agent 完成通知，禁止 `send_message`、sleep、poll。声明产物未落盘时，该步计时保持打开，禁止进入下一步。测试端 SKILL 写了 `runner: agent` 的步骤由当前阶段会话派角色卡叶子，禁止当前会话自己写完 1 到 6 的正文。`7-test-check-skill` 只在 1 到 6 完成条件满足后执行。

`runner: main`：开跑前 `py -3 <技能包根>/scripts/common/tool-common-pipeline-timer.py start --module <module> --stage 3`；结束（成功/失败）必须 `end --stage 3`，`end` 会打印本阶段耗时 + 全流程总耗时（2→3→4）。每个 phase 前后另跑 `start|end --stage 3 --step <子 skill 名>`，步骤耗时落 `runtime/step_timings.md`。同名步骤已结束再 start 只留最新一次；还在计时再 start 保留第一次开始。

收尾统一 BOM（PowerShell 5.1 读 .md 不乱码）。客户端 0-stage 与 7-check 已在各自 accept 之前打过 BOM，这里再跑一次只跳过已有 BOM 的文件，不得在这次之后再 accept：

```text
py -3 <技能包根>/scripts/common/tool-common-utf8-bom.py --root run/<module>
py -3 <技能包根>/scripts/common/tool-common-check-md-encoding.py --root run/<module>
```

收尾返工报告（必须把结论贴给用户）：
`py -3 <技能包根>/scripts/common/tool-common-rework-report.py --module <module> --stage 3`


## 需求驱动（强制）

客户端 lane：枚举、配置、消息和字段只来自已交卷的 `hld_*.md`、`protocol/*.proto` 和 brief 已交付 stage。不读取概要 `registry`、`slots`、`bindings`、`disposition`、`config_spec`、`proto_roster`、`truth_index`。

服务端 lane：单元、步骤、消息和字段只来自已有原卡 ID、`hld_config.md`、`hld_flow.md`、`hld_fan.md`、`hld_define.md`、`hld_proto.md`、`units.yaml`、`unit_inputs` 里的 ID 与消息引用、`step_roster`。原卡 ID 全局唯一，过程中不新增、不修改、不拆新编号。data / core / step / logic 不注入原卡正文；需要原文时只在该步 yaml 的 `lookup_paths` 里按 ID 定位唯一原卡。消息名、字段和角色只抄 `hld_proto.md`「协议冻结」表的短名和原词；角色只保留 `request`、`success`、`error`、`no_response`、`state`，不改写成中文回包词，也不采用「协议清单」里的全限定名。不读概要名册、槽位或 `contract/runtime/bindings.yaml`。类名、flag 和数据读写口只认 `contract/runtime/baseline_manifest.yaml`。

测试端 lane：只编排 `blueprint/test/` 设计面到 specified；节点与完成条件见 `test/test-design-skill` 与 `references/yaml/design.yaml`。不写出稿/fixtures，不占服务端/客户端详设序号。

三端都禁止依赖上一轮生成物、禁止各自 grep 定名。服务端原卡先按 `ref-design-route` 分到详设落点，步骤单元再按 `how-step-pick` 从本局焊环推导，不预制玩法单元名单。步骤开号只收本局焊环点名的步骤，`framework_steps` 只提供 StepKey。`step.yaml.modules[]` 和各类枚举表只是命名闭集，不是派发清单；出现但需求里没有的项一律自动跳过，禁止补默认、禁止生成文件、禁止向用户提问。

## 端内串联

| `--lane` | yaml |
| --- | --- |
| `server` | `references/yaml/flow-server.yaml` |
| `client` | `references/yaml/flow-client.yaml` |
| `test` | `references/yaml/flow-test.yaml` |

`<profile>` 取 `run/change.yaml.project_profile`。阶段 YAML 的 `<...>` 路径变量从 `packs/<profile>/profile.yaml` 的 `code_root` / `layout` / `files` / `ai` 展开。

## 知识库消费（client，强制）

- blueprint 各步**不注入**知识库；需要核对命名/流程/字段时，按 `skills/playline/kb-sync-client/references/knowledge-usage-client.md` 的本步清单**只读列出的卡**。
- land-source 写码步骤由各 skill 的 `input_files` 注入编码规则卡；blueprint 不替它预读，也不把编码规则抄进设计正文。
- 禁止把知识库全量、`read_order`、`manifest.json` 当本阶段输入。

## Runner 执行（强制）

- **严格按 `flow-*.yaml` 的 `runner` 执行**：`main` 由本端主 Agent 执行该 Skill，内部并行任务直接并发派子 Agent。`agent` 的 phase 由当前会话派 `subagent`。单独调用编号 Skill 时按该 Skill 自己的 runner 执行。
- **禁止混用**：phase 的 `mode` 只约束 phase 排队，不限制 Skill 内互不依赖任务的并行；并行不可用时停止并报告，不得串行代跑。

## 路径变量（强制）

1. 读 `packs/<profile>/profile.yaml` 的 `code_root` / `layout` / `files`。
2. 先展开 `<game>` / `<series>`，再展开 `layout` / `files` 里的 `{...}` 引用。
3. 阶段 YAML 里所有 `<...>` 路径变量都用展开值替换；未定义的变量即停。
4. 展开后的路径必须存在；缺失即停，禁止猜路径。

## 禁止

调度器不读 publish / rules / input 正文。
禁止 `mark_phase`。
禁止把 `flow-*.yaml` 的 `mode` 套到子 skill 的 `modules[]`。
产物只认 `run/<module>/`；同名出现在 `run/` = 写飞，不算完成。
