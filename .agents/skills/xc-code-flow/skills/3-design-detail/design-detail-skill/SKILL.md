---
name: design-detail-skill
description: 串联 design-detail 三端：并行 cmd 拉起 server、client 与 test。用于 3-design-detail、详细设计。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# design-detail-skill

读 `references/yaml/flow-server.yaml` / `flow-client.yaml` / `flow-test.yaml` 的 `phases[]`（profile 只提供 `lanes` 与路径）：按 `mode` 串行或并行。`runner`：`main` 主 Agent 执行该 Skill；`agent` 派子 Agent；`opencode` 后台运行 CLI；`cmd` 为每个叶子任务打开并保留独立可视化终端，Windows 使用 CMD，macOS 使用 Terminal.app。缺省 `cmd`。服务端失败后按端内编排卡汇总独立检查；客户端与测试端失败即停。

`phases[].mode` 只约束 skill 排队。进入子 skill 后按该 SKILL.md 派 `modules[]`，禁止把本 flow 的 `mode` 套到叶子。

三端各有一条流程：`flow-server.yaml` / `flow-client.yaml` / `flow-test.yaml`，端内按各项 `mode` 和 `runner` 执行。`flow.yaml` 把 `server`、`client`、`test` 做成 `mode: parallel` + `runner: cmd`，各开一个独立会话根。

## 调用

**开工先确认归属**：执行 `py -3 <技能包根>/xc/tools/common/tool-common-code-ownership.py --module-dir xtemp/<module> --stage 3-design`，读本阶段 `runtime/code_ownership.yaml`；失败即停。

```text
design-detail-skill [--lane auto|server|client|test|both|three|server,test] [--phase <skill>] [--opencode-bin <path>] [--dry-run]
```

--module 只读 change.yaml.game_info.game_id。`--lane` 缺省 `auto`：server、client、test 都启用时为 `three`；测试端关闭时为双端或唯一启用的一端。显式 `both` 只并行服务端和客户端。口述组合用逗号，例如 `server,test`。`test: false` 时不能选测试端或三端。

`opencode` / `cmd`：不带 `--phase` 按 yaml 启动所选端；`--phase` 只用于单 skill 重跑（须在该端 `phases[]` 里）。端内校验通过后写 `lane-{server|client|test}.done`（内容 `0`）；编排器等全部所选端的 `.done`，无需等用户关终端。`--lane both`、`three` 或逗号组合且在 Windows 时，脚本加 `--detach`，启动成功后主会话只执行一次同脚本 `--wait <编排目录>`，不循环读 `result.json`、`.done` 或 PID；这次等待被打断时先结束等待，再 `--stop <编排目录>`。单端不加 `--detach`，这一次调用自己阻塞到结束。可视化终端启动失败即失败停止，**禁止**降级为后台 `opencode run`；须在有交互控制台的会话重跑。重派或续跑已开过可视化终端的某一端时，禁止主会话执行 `opencode run` / `opencode.CMD run`（含 `-s`、`--session`、`--format json`，以及把输出收进当前工具）。只能在该端原来的 CMD 里续跑，或再开一个可视化 CMD；开不出来就停并报告。

`runner: main`：开跑前 `py -3 <技能包根>/xc/tools/common/tool-common-pipeline-timer.py start --module <module> --stage 3`；结束（成功/失败）必须 `end --stage 3`，`end` 会打印本阶段耗时 + 全流程总耗时（2→3→4）。每个 phase 前后另跑 `start|end --stage 3 --step <子 skill 名>`，步骤耗时落 `runtime/step_timings.md`。同名步骤已结束再 start 只留最新一次；还在计时再 start 保留第一次开始。

收尾统一 BOM（PowerShell 5.1 读 .md 不乱码）。客户端 0-stage 与 7-check 已在各自 accept 之前打过 BOM，这里再跑一次只跳过已有 BOM 的文件，不得在这次之后再 accept：

```text
py -3 <技能包根>/xc/tools/common/tool-common-utf8-bom.py --root xtemp/<module>
py -3 <技能包根>/xc/tools/common/tool-common-check-md-encoding.py --root xtemp/<module>
```

收尾返工报告（必须把结论贴给用户）：
`py -3 <技能包根>/xc/tools/common/tool-common-rework-report.py --module <module> --stage 3`

```bash
python3 <技能包根>/skills/3-design-detail/design-detail-skill/scripts/run_design_detail.py \
  [--lane auto|server|client|test|both|three|server,test] \
  [--phase <skill>] \
  [--opencode-bin "$OPENCODE_BIN"] \
  [--dry-run]
```

CLI 默认 `cmd`；未在 PATH 时用 `--opencode-bin` / `OPENCODE_BIN`。日志：`xtemp/<module>/3-design/.orchestration/<run-id>/`

## 需求驱动（强制）

客户端 lane：枚举、配置、消息和字段只来自已交卷的 `hld_*.md`、`protocol/*.proto` 和 1-spec 已交付 stage。不读取概要 `registry`、`slots`、`bindings`、`disposition`、`config_spec`、`proto_roster`、`truth_index`。

服务端 lane：单元、步骤、消息和字段只来自已有原卡 ID、`hld_config.md`、`hld_flow.md`、`hld_fan.md`、`hld_define.md`、`hld_proto.md`、`units.yaml`、`unit_inputs` 里的 ID 与消息引用、`step_roster`。原卡 ID 全局唯一，过程中不新增、不修改、不拆新编号。data / core / step / logic 不注入原卡正文；需要原文时只在该步 yaml 的 `lookup_paths` 里按 ID 定位唯一原卡。消息名、字段和角色只抄 `hld_proto.md`「协议冻结」表的短名和原词；角色只保留 `request`、`success`、`error`、`no_response`、`state`，不改写成中文回包词，也不采用「协议清单」里的全限定名。不读概要名册、槽位或 `2-arch/runtime/bindings.yaml`。类名、flag 和数据读写口只认 `2-arch/runtime/baseline_manifest.yaml`。

测试端 lane：只编排 `3-design/test/` 设计面到 specified；节点与完成条件见 `test/test-design-skill` 与 `references/yaml/design.yaml`。不写出稿/fixtures，不占服务端/客户端详设序号。

三端都禁止依赖上一轮生成物、禁止各自 grep 定名。服务端原卡先按 `ref-design-route` 分到详设落点，步骤单元再按 `how-step-pick` 从本局焊环推导，不预制玩法单元名单。步骤开号只收本局焊环点名的步骤，`framework_steps` 只提供 StepKey。`step.yaml.modules[]` 和各类枚举表只是命名闭集，不是派发清单；出现但需求里没有的项一律自动跳过，禁止补默认、禁止生成文件、禁止向用户提问。

## 端内串联

| `--lane` | yaml |
| --- | --- |
| `server` | `references/yaml/flow-server.yaml` |
| `client` | `references/yaml/flow-client.yaml` |
| `test` | `references/yaml/flow-test.yaml` |

`<profile>` 取 `change.yaml.project_profile`。阶段 YAML 的 `<...>` 路径变量从 `xc/profiles/<profile>/profile.yaml` 的 `code_root` / `layout` / `files` / `ai` 展开。

## 知识库消费（client，强制）

- 3-design 各步**不注入**知识库；需要核对命名/流程/字段时，按 `skills/xc-flow/kb-sync-client/references/knowledge-usage-client.md` 的本步清单**只读列出的卡**。
- 4-code 写码步骤由各 skill 的 `input_files` 注入编码规则卡；3-design 不替它预读，也不把编码规则抄进设计正文。
- 禁止把知识库全量、`read_order`、`manifest.json` 当本阶段输入。

## Runner 执行（强制）

- **严格按 `flow-*.yaml` 的 `runner` 执行**：`main` 由本端主 Agent 执行该 Skill，内部并行任务直接并发派子 Agent，禁止调用 workflow；`workflow` 的 phase 走端内编排卡的 `flow_manager.js`，由子会话执行 Skill，内部池化按该 Skill 执行。单独调用编号 Skill 时按 `main` 执行。
- **禁止混用**：phase 的 `mode` 只约束 phase 排队，不限制 Skill 内互不依赖任务的并行；并行不可用时停止并报告，不得串行代跑。

## 路径变量（强制）

1. 读 `xc/profiles/<profile>/profile.yaml` 的 `code_root` / `layout` / `files`。
2. 先展开 `<game>` / `<series>`，再展开 `layout` / `files` 里的 `{...}` 引用。
3. 阶段 YAML 里所有 `<...>` 路径变量都用展开值替换；未定义的变量即停。
4. 展开后的路径必须存在；缺失即停，禁止猜路径。

## 禁止

调度器不读 publish / rules / input 正文。
禁止 `mark_phase`。
禁止把 `flow-*.yaml` 的 `mode` 套到子 skill 的 `modules[]`。
产物只认 `xtemp/<module>/`；同名出现在 `xtemp/` = 写飞，不算完成。
