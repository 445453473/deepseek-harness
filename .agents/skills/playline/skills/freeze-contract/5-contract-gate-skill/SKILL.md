---
name: 5-contract-gate-skill
description: 概要收口：真值索引、语义分析与阶段闸门。失败汇总卡点，不进详设。用于 contract 最后一步，触发：概要交卷 / arch 闸门。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 5-contract-gate-skill

本步只做概要收口：真值索引、语义分析和阶段闸门。失败先记录；继续输入齐全且不依赖失败结果的检查，缺前置项标阻塞，最后汇总全部卡点；闸门未过不进详设。不读、不修名册或绑定。不生成 `contract.yaml`。

## 调用

```text
5-contract-gate-skill [--module <module>]
```

`--module` 缺省读 `run/change.yaml.game_info.game_id`。参数未传入直接用默认项，禁止反问。

## 执行

0. 从已冻结产物生成真值索引（只转写，不做语义判断）：

```bash
py -3 <技能包根>/skills/freeze-contract/5-contract-gate-skill/scripts/tool-arch-truth-index.py --module-dir run/<module>
```

- `truth_index.yaml` + `truth_index_check.md`：本轮冻结的消息 / 字段 / 配置 key / 阶段登记成唯一来源，并做跨文件闭合（②/③ 消息必须在 proto 存在且 XYID 一致、配置 key 必须在配置袋字段里）。① 框架复用消息不参与 proto 存在性判定。

真值索引默认只报告（加 `--gate` 才 exit 1）。有 issues 只按报告修本轮 contract 产物（不读历史产物、不改 brief）；下游阶段发现的问题禁止回改 contract，由下游登记承接。

0.5 **高风险语义分析（只读，先于契约）**：
   - Read `contract/runtime/code_ownership.yaml` 的 `limits.recheck_rounds`（概要开工生成；缺失或非非负整数即停）；同一分片同一根因以此为修复复检上限，首次分析不计轮。
   - **顺序硬卡**：先跑完第 1 步与 proto 组闸门、定稿全部 contract 产物，再跑本步；本步后禁止再改 hld_* / registry / proto（改了必须重跑命中分片并重 `merge`，禁止只改不动）。
   - 分析配置键：`context` 为全阶段共享注入，缺了停；`lookup_paths` 只按符号检索，禁止整份注入或整份读取，缺了停。
- **truth_index 时点**：首轮 `prepare` 前生成；修复改变其源产物时，在本轮全部修复结束后重生一次，再 `prepare`。输入未变禁止为复检重复生成。
   - 跑 `py -3 <技能包根>/scripts/common/tool-common-analysis.py prepare --stage contract --module-dir run/<module>`；Read `contract/runtime/analysis/units.yaml`。
   - **只派 `units.yaml.stale` 里的分片**；按批派发。每批前单独运行一条 `wave-start`，记下打印的波次 ID；该批完成后单独运行一条 `wave-end`。身份取 `runtime/stage_runs/contract.start.json` 的 `pipeline_id`、`run_id`，以及当前任务和会话。缺身份报错只记未采集，不阻断本批，不猜 ID。参数写在同一条 `py` 上：`wave-start --module-dir run/<module> --pipeline-id <pipeline_id> --stage-run-id <run_id> --task-id <task_id> --session-id <session_id> --stage contract --lane shared --name 概要分析-<批次>`，结束后 `wave-end` 再加 `--wave-id <波次ID>`。首次分析（`previous_output` 为空）用标准 Prompt。`previous_output` 非空的分片禁止再派标准 Prompt，只走定点复核；`check-shards` 和 `merge` 会拒绝没有 `targeted_receipt` 的整篇重写。`kept` 复用上轮结论；主 Agent 确认受影响时先用 `select-targeted` 登记。必需输入缺失即停。
    - 每个 Agent 只读本片 inputs，写 `analysis/shards/<id>.json`。严重程度、可修归属与放行裁定分别记录。未解决的上游或跨端问题不计 contract P0。分片 unknown 可以记 `needs_input`；主 Agent 收口时未决必须写 `blocked`，禁止写成 `accepted`。`check --gate` 见到未决口径、依据行仍留「原文未写」或「缺口」、或 `fix_plan` 要求删除的字还在该行，就不放行，不进详设。
   - 派出后结束本轮，等子 Agent 完成通知。禁止 `send_message` 续聊，禁止 `Get-ChildItem` 轮询 `shards/`。累计 20 分钟该分片 json 仍不存在时，`interrupt_agent` 后按同一标准 Prompt 新派 1 次。json 已存在但该子 Agent 仍未返回时，`interrupt_agent`，保留已落盘 json，由主流程跑 `check-shards`。子 Agent 返回后若 json 缺失，再新派 1 次。
   - 分片返回后立刻跑 `py -3 <技能包根>/scripts/common/tool-common-analysis.py check-shards --stage contract --module-dir run/<module> --shard <id>`；失败先定位并修正原因，只新派本片，修复后复检。全部通过后才 merge。
    - 全部分片完成后 `merge --stage contract`；Read `analysis/fix_plan.md`，主 Agent 先核对并合并同一根因的全部落点，按文件集中修本轮 contract 产物，完成本轮修复后再统一复检。知识库已有确定口径的缺口直接落盘；非本阶段的冲突记 blocked，不另写开放项账，禁止回改 brief，禁止列成 contract 待确认。
    - 主 Agent 逐项对照需求、基线与产物核对影响实现的冲突和待确认项；本阶段可裁定的先修复并复检，无法裁定或需上游处理的记录阻塞，不以 P0 数量替代业务结论。不得按严重度批量接受；不得只引用受质疑的本轮设计证明其正确，涉及端侧职责须核对原卡与真实承接，声称沿用基线须核对实际基线。每项裁定写具体事实、依据和处理结果，不能用统一放行语代替核对。裁定只由 Agent 或人完成，禁止脚本按严重度批量生成业务结论。
    - 在已有 `contract/runtime/run_manifest.yaml` 写 `semantic_review`：`run_id` 取本阶段 start 记录，`findings_sha256` 为分析 findings 文件 SHA-256、`reviewer` 为核对者；`items` 对每条 finding 的 `id` 和每条 unknown 的 `unknown:<从0开始的序号>` 各写 `ref / status / decision / evidence`。`accepted` 只用于依据行已经没有「原文未写」或「缺口」、且和 `fix_plan` 是同一个动作。`decision` 里禁止再写待确认、needs_input、不得臆造、详设再复核。未决用 `blocked`，本阶段不过，不进详设。报告变化后重新核对。缺运行清单先用现有 run-manifest `create`。
   - 本轮修复全部落盘后，按源文件变化刷新 truth_index，再运行一次 `prepare`。主 Agent 根据修复回执逐个核对变更接口、消息、字段、状态、需求及调用链，确定受影响范围；不凭关键词自动排除。旧依据漂移、无法定位或跨文件不明的项须列入复核，范围或依据无法确认则记阻塞。即使 `kept`，经确认受影响仍须先运行 `py -3 <技能包根>/scripts/common/tool-common-analysis.py select-targeted --stage contract --module-dir run/<module> --shard <分片>` 再复核。
    - 每个失效且有旧结果的分片只派 `agents/arch-analyst.md` 的「定点复核 Prompt」，保留未点名 findings / unknowns；旧结果缺失时记阻塞，不以空结果交卷。禁止删除分片、归档、报告或代际记录以重置分析；禁止手改 `previous_output`、摘要或裁定绑定绕过校验。按 `generation.json` / `_generation` 核实可用旧证据；不能恢复则保留现场并阻断。`targeted` 成功后该分片离开 `stale`，禁止再派。全部返回后 `merge` 一次；复检发现新缺口才进入下一轮。
   - 每片写 `contract/runtime/analysis/recheck_<分片>.plan.json`：`scope` 为已确认接口和调用链，`symbols` 为已确认名称，`candidate_files` 为相关输入，`finding_indexes` / `unknown_indexes` / `region_indexes` / `dependency_file_indexes` 为旧结果中受影响项的零起始索引，`previous_sha256` 为旧结果 SHA-256。索引均为空时须核实受影响并写 `impact_confirmed: true`。先跑 `targeted-snapshot --stage contract --module-dir run/<module> --shard <分片> --plan <计划文件>`，派复核后跑 `targeted --stage contract --module-dir run/<module> --shard <分片> --plan <计划文件> --review <复核文件>`；均使用 `scripts/common/tool-common-analysis.py`。非 0 按报告补依据或记阻塞，不用脚本代替语义裁定。
   - **复检记账**：Read `runtime/stage_runs/contract.start.json` 的 `started_at`；主 Agent 按证据判定同一分片与同一根因。每次修复后、复检前运行 `py -3 <技能包根>/scripts/common/tool-common-rework-event.py --module <module> --stage 2 --kind gate --name <分片> --owner <分片与根因> --detail <轮次与依据>`；Read `runtime/rework_events.jsonl`，按 `ts>=started_at`、`stage=2`、`kind=gate` 和相同 `owner` 数轮。上限为 0 或达到上限仍失败则报告原因并升级处理，禁止进入下一阶段。根因无法确认时报告，不凭关键词合并或重置轮次。
   - 记账命令追加 `--run-id <start.json 的 run_id> --limit <recheck_rounds>`；命令失败或缺事件即停，不派复检。分片与根因由主 Agent 裁定，禁止工具自行分类。
   - 修复前为本链和触发事件各生成唯一 ID（`py -3 -c "import uuid; print(uuid.uuid4().hex)"`），用上述命令记录 `--kind note --status fail --phase trigger --repair-id <链ID> --event-id <触发ID> --report <原报告>`，不要传 `--limit`。修复后的 gate 记账追加 `--phase execute --repair-id <链ID> --trigger-event-id <触发ID> --round <轮次>`，对实际修改文件逐个传 `--file <路径>`；复检后以 `--kind note --phase recheck`、同一链 ID、触发 ID、轮次及实际 `--status` 和 `--report` 记账，不传 `--limit`。无明确事实的字段留空，禁止推测。
    - 跑 `check --stage contract --gate`；有 P0、未放行裁定或缺分片时记录阻塞，继续输入齐全的独立检查；阶段交卷时汇总阻塞，未通过不进详设。

1. 聚合闸门先于完成标记：

```bash
py -3 <技能包根>/scripts/common/tool-common-phase-gate.py --module <module> --stage contract --set-phase --clear-stale
```

- 退出码 0 且 `runtime/phase_gate/contract.json` 的 `status=pass` 之后，才调用 `tool-common-flow-log.py emit`（`stage=contract`、`lane=shared`、`skill=5-contract-gate-skill`），再 `pipeline-timer end --stage 2 --step 5-contract-gate-skill`，再打印 `✅ contract-gate 已完成`。
- 非 pass 不得记本步结束，不得 `stage-run mark`，不得结束阶段计时。读闸门结果里 `status` 不是 `pass` 的检查 id，只修这些 id。修完后用同一条命令加上 `--only-failed` 再跑：上次已通过、且报告不旧于输入的检查不重跑。禁止无参把整份闸门连跑多遍。
- `proto-stage-gate`、`define-gate` 失败只修各自报告点名的协议或定义，禁止 `prepare`，禁止重派分析分片。只有失败 id 含 `arch-analysis` 时，才按 `units.yaml.stale` 派失效片。

## 输出

- `contract/runtime/analysis/units.yaml` / `shards/*.json`
- `contract/runtime/analysis/report.md` / `findings.json` / `fix_plan.md`

## 禁止

- 不改 brief / blueprint / 代码 / `frame`。
- 不读脚本源码；不另写一份覆盖判定，不生成 `contract.yaml`。
- 禁止 `Get-ChildItem -Recurse` 或等价全库搜索扫仓库根、`.dsh`、`code_root`。查符号只跑 `tool-da-symbol-lookup.py`。
- 分析分片派出后只等待返回。禁止轮询 `shards/`，禁止 `send_message` 续聊。回派必须新派干净子会话。
- 禁止移动、改名或删除 `runtime/logs`。日志留在原处。

## IR 收口（通用）

`model.yaml` / `reuse_map.yaml` 缺失时，检查器从 `hld_flow` / `hld_config` / `hld_proto` 生成内存投影并严格校验；投影可重建，不落盘、不作第二权威。任选其一运行：

```bash
py -3 <技能包根>/scripts/common/server/tool-common-ir-check.py --module <module> --stage contract
```

- 有 `model.yaml` 时按其校验节点/边/消息/配置 key/结算分项；无则用 HLD 投影。
- `reuse_map.yaml` 存在时校验 `op / status`；不写不算缺口。
- 模板：`references/ir/schema.yaml` 只用于字段定义，不再要求首次复制到 `contract/ir/`。

## 上游边界
- 只读 brief 与本阶段产物；禁止读 `blueprint/**` / `land-source/**` 等下游目录（hld 阶段承接只从本阶段 `hld_flow` / `hld_define` 判定）。
