---
name: blueprint-client-check-skill
description: >
  客户端交卷校验：一条 client-verify --stage design 跑完详设产物的结构校验（完整性/已写入结构/交互步骤/归属/变更集/编译就绪），不与原需求对账。
  按缺口 type 只派对应 skill 修，最多 5 轮；全绿后强制跑 blueprint phase-gate。
  用于 blueprint 客户端收口校验。触发：客户端交卷 / client 交卷检查。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# blueprint-client-check-skill
**本步必须当场 Read 本文件再执行，禁止用对话里旧的 check 口径。**

先验再补。闸门只认脚本报告，缺口只认报告文件（禁止认控制台、禁止用检索代替 Read）。
已有正文禁止整份推倒。不改 `brief/` 与 `contract/`。

本步只做详设产物的结构校验，不与原需求对账。原卡槽位有没有抄进原子需求、brief 的 FGUI交付清单有没有按顺序写进交互、原子是否覆盖需求，都不在本步。这些对账留在 0-stage 生成时的 `check`，不在收口重做。

检查口径与缺口判定以脚本报告为准；本文件只写执行顺序与补跑映射。

## 调用

```text
py -3 <技能包根>/scripts/client/tool-client-verify.py \
    --module-dir run/<module> --stage design
```

`--module-dir` 必填，禁止反问。

- 一次进程跑完 `design-check`（`tool-client-check.py`，本目录 `scripts/`）与 `runtime-acceptance-design`；全绿后先跑不写收口的 `tool-common-phase-gate.py --stage blueprint --lane client --clear-stale --strict`，把交卷证据写入 `client_verify_design.json`。证据落下后必须再 `stage-run mark --lane client`，然后同一条闸门加 `--set-phase`。这一步才写 `runtime/lane_done/blueprint.client.json`。`warn` 也算不过。gate 用 `--skip-check-ids` 复用本轮 `client_check_gaps.md`，不重复跑 design-check。双端需要时不写全局 phase。
- 轮次默认 5，状态在 `blueprint/runtime/client_verify_state.json`；超限 `ROUND_LIMIT` 退出 1，只有 `--reset` 能重开。全绿收口后轮次自动清零。未满 5 轮时继续按报告修缺口，不因单轮失败停掉整段。
- 产出 `blueprint/runtime/client_verify_design.json`：每步状态 + `next_actions[]` + `phase_gate`。
- 排障可以单跑底层脚本（退出码/报告口径完全一致）：

```text
py -3 <技能包根>/skills/write-blueprint/7-blueprint-client-check-skill/scripts/tool-client-check.py \
    --module-dir run/<module>
```

报告落 `blueprint/runtime/client_check_gaps.md`，缺口只从报告里抄，禁止从控制台推理。
报告末的「非阻断提示」不进 REDISPATCH、不影响退出码，也不拿来按原需求回改详设。
7-check 同时生成 `blueprint/runtime/client_change_set.yaml`、`M-client-change-set.md`、`M-client-scope.md`、`client_runtime_acceptance.yaml`；它们是派生报告，不是手写文件，不写进 `blueprint/client/`。stage 正文没有阻断缺口时，脚本先写变更集、再打 BOM、最后 `accept`，`.stage-done` 盖住这两次写入。父级收尾再跑 BOM 只跳过已有 BOM 的文件，不要在那之后再 accept。验收清单不再从概要不变量表取 P0。source hash 过期或 assertion 引用不存在会报 `client-runtime-acceptance` 缺口。

## 检查口径（脚本负责，此处只列范围）

1. 完整性：`blueprint/client/M-client-define.md`、`M-client-game-data.md`、`M-client-protocol.md`、`M-client-cmd.md`、`M-client-interaction.md` 存在、非空、无真实占位。
2. 数量覆盖：`M-client-protocol.md` §4.1 局内 Cmd 清单每条都要有同名 `cmd/{MsgName}.md`（消息名，不是 Cmd 类名）；`cmd/` 不得有多余文件。命令稿 §2 的 `dispatch` 不是 `` `this.dispatch(...)` ``、也不是明确的「无」时，脚本按 `run/change.yaml` 的 `play_key` 加上去掉 `Msg` 的消息名补事件：`M-client-define.md` §4 加一行，该命令稿 §2 写成 `this.dispatch({PlayKey}GameEvent.{PlayKey}{语义}, data)`，并改 `M-client-cmd.md` 与交互里提到这条消息的缺口。客户端上抛没有命令稿，不补。已有 `this.dispatch` 的不改。补完继续检查，不另派模型猜事件名。
3. 0-stage 结构：stage 文件能解析；已写入的原子有七行需求表、实现方式、断言与依赖、链路六列；`分类` / `归属` 取值合法；`新增` 行有类方法；`blocked_by` 不引用不存在的原子、不成环；`.stage-done` 与 `by_module` 过滤未过期。不因原卡正文缺一句、或 brief 里有原子而详设没写，判本步失败。
4. 交互结构：已有步骤卡的步骤连续 `1..N`，至少有一个 `类型=解除|继续|退出`；`事件` 是真实事件名或 `本端`。不按 brief 的 FGUI交付清单核对张数和顺序。无变更文档跳过。
5. overlay：`play_mode_id` 存在且不同于 `game_id` 时，已有产物须含 `baseline_label` 与 `game_name`。非 overlay 跳过。
6. 归属：change set 的 `归属键` 必须用真实值（`基座(<play_key>/<client_res_id>)`、`新玩法(<game_key>/<game_id>)`、`基座+新玩法`、`缺口`、`纯服务端`）；`基座` 符号必须命中 `client_baseline_index.json`，`新玩法` 符号不得命中。
7. 变更集：从 stage 原子链路生成；`action` 只由脚本按 `client_baseline_index.json` 判定，不采用 stage 正文手写的 create/edit。同一 `file#symbol` 只保留一种动作，冲突即失败。每个有 `归属=新增` 的原子至少一条 change 行；目标代码/动作/变更类型/怎么做/证据必须齐全；无孤立行；值域：
   - `当前状态` ∈ `absent/baseline/extension/conflict`；
   - `变更类型` ∈ `add/modify/delete/no-change-baseline/no-change-extension/override-baseline`；
   - `代码动作` 与 `变更类型` 对应（`add→create/edit/regenerate`、`modify→edit`、`delete→delete`、`no-change-*→no-change`、`override-baseline→edit`）；
   - `no-change-*` 必须有 `证据`；`add/modify/delete/override-baseline` 必须有 `目标代码`；
   - 每条 change 带 `stage/fp/atom`，`共享`/`缺口` 行单独标记。
8. 动作计划：变更集非空时，先看 `client_code_root/node_modules/typescript`。目录不在就在客户端根执行一次 `npm install --prefix <client_code_root>`，装完再跑与 land-source 输入校验相同的 `build_plan_v2(strict_facts=True)`。阻断 `symbol_action_conflict`、`symbol_already_exists`、`symbol_action_missing`、`symbol_how_missing`、`symbol_merge_*`、`symbol_rename_invalid`。`create` / `edit` 按写码开始前文件在不在自动改正，不因动作标签不一致阻断。`facts_unavailable` 只在这一次安装后目录仍不在时阻断。本步不拍写前快照，不查 `lane_done`；这两件仍留在 land-source 第 0 步。
9. 编译就绪：跑 `tool-client-compile-ready.py --module-dir ... --out blueprint/runtime/client_compile_ready.json`，阻断：
   - `compile.config.json` 的 `includePath` 不含 `assets/<client_res_id>`；
   - `assets/<client_res_id>.meta` 不是 `isBundle`；
   - 生成协议依赖 `protobuf` 但缺 `dts/protobuf-global.d.ts` type shim；
   - 生成协议写了运行时 `protobuf` import；
   - `tsconfig.json` 未包含 `dts/*.d.ts`；
   - splash 配置为空 / `db://` / 文件不存在（预览阻断）。

> 本步不维护、不校验知识库。符号归属一律以 `client_baseline_index.json` 为准。
>
> 客户端不检查断言表，也不生成 `client_assertions.yaml`。`#### 断言与依赖` 只保留合并策略、监听事件、blocked_by、依赖符号。

## 执行

1. 跑 runner（`--stage design`），**先把缺口逐条打出来**（type + kind + detail），不要藏在补跑 prompt 里。
2. 退出码 0 且 `phase_gate.status == pass`，并且 `runtime/lane_done/blueprint.client.json` 已写入 → 打印 `[完成] 客户端交卷无缺口`，停手。只有 7/7 报告、没有这份收口记录，不算完成。
3. 退出码 1 → 按报告文末 `REDISPATCH: skill:type,...` 派**对应编号 skill** 只修缺口：

   | type | 补跑 skill |
   | --- | --- |
   | client-define | `1-blueprint-client-define-skill` |
   | client-game-data | `2-blueprint-client-game-data-skill` |
   | client-protocol | `write-blueprint-client-protocol-skill` |
   | client-cmd | `5-blueprint-client-cmd-skill` |
   | client-interaction | `6-blueprint-client-interaction-skill` |
   | client-scope | 回 stage 原子链路补对应原子的 `归属=新增` 行与 `行为/本次改动`（按缺口原子定位） |
   | client-skill | 停手，先修 `skills/write-blueprint` 与 `skills/land-source` 客户端技能里的游戏定制，移入 `packs/<profile>/frameworks/client/<baseline_game_id>/client-delta.md` |
   | client-change-set | 回 stage 原子链路补对应原子的 `归属=新增` 行与 `行为/本次改动`；不改 7-check 脚本 |
   | client-stage | 回 `0-blueprint-client-stage-skill`；只补缺失 stage 文件、FP/AT、原子需求/实现方式/链路或 `.stage-done`，不改 brief |
   | client-compile | 停手，先修 `compile.config.json` / `assets/<client_res_id>.meta` / `tsconfig.json` / `dts/protobuf-global.d.ts` / splash 配置；不改详设正文 |
   | client-toolchain | 交卷已自动 `npm install` 一次仍没有 `node_modules/typescript`。停手看安装输出；不改详设，不派 stage |

   - `missing_file` / `empty_file` / `cmd_dir_missing` → **禁止对空文件打补丁**，回该编号 skill 按 yaml 首写该文件。
   - 以报告实际 `type/kind` 前缀回对应 skill：`stage_*`→0-stage；`change_*`/`scope_*`→stage 原子链路；`symbol_action_conflict` / `symbol_already_exists` / `symbol_action_missing` / `symbol_how_missing` / `symbol_merge_*` / `symbol_rename_invalid`→stage 原子链路，把同一符号的代码动作改成一致；`facts_unavailable`→停手修 typescript，不改详设；`bad_*`/`missing_*`/`empty_*`/`duplicate_*`/`order_*`→对应模块 skill；`compile_*`/`splash_*`/`bundle_*`/`protobuf_*`→修编译就绪项，不改详设正文；`client-skill`→修对应 SKILL。报告没点名的禁止补。
   - `stages_missing` → 停手，不派 fgui / interaction skill，不改 `brief/`。
   - `catalog_missing` → 停手，不派 interaction skill，不改详设。方法闭集文件缺失时禁止现编方法名。
   - `overlay_label_missing` → 只补该文件两列标签。
   - `overlay_atom_missing` → 回 `6-blueprint-client-interaction-skill` 只补漏的原子号。
   - `extra_cmd_file` → 先 Read 该文件与 §4.1 确认确属多余才删，禁止按词头清号。
   - `protocol_4_1_unparsed` → 回 `write-blueprint-client-protocol-skill` 修正 §4.1 清单，禁止绕过。
   - 报告没点名的禁止补进 prompt。同波可并发，别改其它 type 的文件。
   - 只借用子 skill 的 agent 模板填路径，**禁止执行子 skill 的「整份 Write」**（那是首写，不是补跑）。
   - Task 标题必须写「只修缺口」，禁止写「整份重写」。
   - prompt 末追加（此段覆盖模板里所有「立刻 Write 整份」）：

   ```
   【补跑】只补下面缺口，禁止整份覆盖、禁止改无关段落、禁止改其它文件。
   先 Read 要改的锚点附近，按磁盘原文改，禁止凭记忆整表对。落盘只用 LF。
   文件缺失或为空：禁止本段，回该编号 skill 按 yaml 首写。
   禁止按闸门实现反推要写的内容。prompt 里的缺口项只许报告本节已有的。
   {该 type 在报告里的缺口原文}
   ```

4. 复跑前记账：`py -3 <技能包根>/scripts/common/tool-common-rework-event.py --module <module> --stage 3 --kind gate --name <缺口 type> --owner <type 与根因> --run-id <runtime/stage_runs/blueprint.client.start.json 的 run_id> --status fail --detail <轮次与依据>`。命令失败即停，不复跑。然后**必须复跑第 1 步**验收（runner 会自动累计轮次）。退出码 0 → 完成。
5. `ROUND_LIMIT`：把仍缺的 type / 文件 / 行号打出来，停手并失败，不进 land-source；禁止 `--reset` 刷轮次。

## 禁止

- 不改 `contract/`、`brief/`、`M-client-*.md` 之外的产物。
- 不拿「文件存在」当通过，必须等到 runner 退出码 0 且 `phase_gate.status == pass`。
- 不跳过复跑验收，不用控制台输出代替报告。
- 不改 `tool-client-check.py` / phase gate 清单来放宽判定。
