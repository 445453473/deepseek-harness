> DSH：本技能可单独调用。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。

﻿---
name: 6-design-detail-check-skill
description: >
  服务端详设只做结构化校验和基础内容。不做分片检验，不逐张建认领账。
  原卡已写而详设没写的，补详设。失败只修详设缺口，最多 5 波。不改概要，不改需求。
  触发：dd 交卷 / 蓝图校验。
---

# design-detail-check-skill

**本步必须当场 Read 本文件再执行，禁止用对话里旧的 check 口径。**
禁止再说或再派「整份重写 / 禁止打补丁 / 不针对缺口打补丁」。那是已废口径。

先验再补。失败先**列出失败点**，再按失败 type **只修缺口**，最多补跑 5 波，每波后再验。未满 5 波时继续修，不因单波失败停掉其它独立检查。
任一检查失败只阻断依赖它的动作；其它前置已满足的独立检查继续，缺前置的记为阻塞。阶段结束汇总全部卡点，闸门未过不进写码。
未点名不收口、不写认领账。编号 skill `--file` 只验结构。
已有正文禁止整份推倒。不改 1-spec 账本。禁止 `mark_phase.py`；本端收口只走文末 `phase-gate --lane server --set-phase`。

闸门只认脚本报告。格子拦什么、`--file` 扫哪一层，以脚本为准，本文件不复述。
缺口只认报告文件，禁止认控制台，禁止搜索代替 Read。整包读 `3-design/runtime/blueprint_gaps.md`；`--file` 读 `3-design/runtime/blueprint_gaps_<stem>.md`（stem = 该份 `dd_*.md` 去后缀）。编号 skill `--file` 同一口径：退出码 0 或报告正文「无」= 该 type 结构完成，禁止再派、禁止并进未点名；非 0 只 Read 该分文件再补结构缺口。`--file` 不把差集写入 REDISPATCH。
`type=unrouted` **禁止进 REDISPATCH**、禁止派 type 主写、禁止按词头拆进各篇、禁止另开格。并进只走下面「整包收口一次」。
禁止读脚本源码后按内部判定编缺口。Task 符号必须逐字抄自该条报告，报告没有的禁止补进 prompt。禁止把闸门怎么验反推成待写清单。禁止因「两篇要对齐」绑派其它 type。

## 调用

```text
design-detail-check-skill --module <module>
```

--module 缺省读 change.yaml.game_info.game_id。参数未传入直接用默认项。禁止反问！

## 执行

> 检查清单唯一源：`references/yaml/gate.yaml`；下文单跑命令只用于排障，正式收口以 group + 聚合闸门为准。

> 结构检查统一入口（不做分片分析，单查仍可用 `--check <name>`）：
>
> ```bash
> py -3 <技能包根>/xc/tools/common/tool-common-stage-gate.py \
>   --manifest skills/3-design-detail/6-design-detail-check-skill/references/yaml/gate.yaml --group design_structure --module-dir xtemp/<module>
> ```
>
> 接口定义→引用校验（step/logic 引用的接口必须落到 dd 定义 / baseline / 协议；默认只报不阻断）：
> `py -3 <技能包根>/skills/3-design-detail/6-design-detail-check-skill/scripts/tool-dd-check-symbols.py --module-dir xtemp/<module> --cross`
> 未解析引用写入 `3-design/runtime/interface_registry.md`，只作结构缺口，不拿去对原卡。
>
0. **不做分片、不逐张对需求**：
   禁止跑 `tool-common-analysis.py`（prepare / check-shards / merge / targeted / `check --stage 3-design`）。不派分析分片，不要求 `analysis/findings.json`，不把原卡逐张对进详设。
   本步只确认结构组合法、基础内容对得上：必填 `dd_init.md` / `dd_logic.md` / `dd_ai.md` 非空；焊装、步骤、符号、字段、归属在详设内部和已冻结协议里对得上。这些对不上就改详设，按报告补缺口。原卡已经写明而详设没写上的，同样补详设；服务端职责空着但原卡正文写了这件事，按正文补，不把空槽当成没有需求。原卡正文和基座编号卡都没有的事实不在详设里编造，登记 `3-design/runtime/blockers.md`。概要正文缺失同样只登记，不改 1-spec / 2-arch，不改代码。

1. 跑脚本（禁止读脚本源码）：

```bash
py -3 <技能包根>/skills/3-design-detail/6-design-detail-check-skill/scripts/tool-dd-check-blueprint.py \
    --module-dir xtemp/<module>
```

2. 退出码 0：
   - 退出码 0 → 打印 `✅ dd-check 已完成`。`unrouted` 不挡退出码，不为此写 `claim_once.md` 或 `id_claim_once.done`。
   - 报告正文「无」同样算完成。文末 `REDISPATCH` 为空且无需并进 → 完成，禁止再派。
3. 非 0：看 stdout 的 `READ report=`，Read 该 UTF-8 文件。**先把失败点打出来**（只打 `REDISPATCH` 里的 type / 符号 / reason），不要藏在补跑 prompt 里。报告正文「无」或 `REDISPATCH` 为空 = 不派补跑，禁止用 hint / 控制台发明缺口。
   失败 type 的 `output` 缺 / 空 → **禁止补跑**，回到该 type 编号 skill 按 yaml 首写。禁止先删已有正文再当缺文件首写。整阶段清过同样回编号 skill，禁止对着空目录只修缺口。
   `type=unrouted`：未点名不进 REDISPATCH，**禁止当行为还缺去补跑**，禁止派 Task 去首写任意一篇。
   正文非空才按文末 `REDISPATCH: skill:type,...` **只修失败 type 的缺口**。`type` 必须是展开 type。报告或磁盘把 `take` / `kong` 当 type：拆成该模块下的展开 type 去首写，禁止派 `take` / `kong`，禁止写 `dd_step_take.md` / `dd_step_kong.md`。同号同入口只认报告里的失败 type（只会是互抢同一入口的 step）；禁止派 init/logic 去降级焊装或整场出口。禁止先全量再验来刷新登记而把本波首写拖住。
   只借用子 skill 的 agent 模板填路径，**禁止执行子 skill 的「整份 Write」**（那是首写，不是补跑）。
   Task 标题必须写「只修缺口」，禁止写「整份重写」，禁止写「二次」。
   报告 `reason` 是闸门说明，禁止把 reason 当产物检索词去 Grep。
   只贴该 type 节里的 `- 缺` / `- 须补符号` / `- 原文`。禁止贴 hint / 补法 / `kGftid*` 通配。
   补跑禁止套首写「knowledge 必读且全读」；只 Read 报告点名的 output 锚点附近，缺出处才读本条 how 那一张。
   prompt 末追加（此段覆盖模板里所有「立刻 Write 整份」和「knowledge 必读且全读」）：

```
【补跑】仅当 {output} 非空：只改下面失败点，禁止整份覆盖、禁止改无关段落。
正文缺失：禁止本段，回该 type 编号 skill 按 yaml 首写。
禁止走首写路径。禁止整份 Write。禁止认领 unrouted / 整包差集编号。
禁止全读 knowledge。只 Read 下面原文锚点附近；缺出处才读本条 input_files 里对应 how 那一张。
先 Read 要改的锚点附近，按磁盘原文改，禁止凭记忆整表对。落盘只用 LF。
禁止把报告 reason 当产物检索词。
禁止按闸门实现反推符号。prompt 符号只许报告本节已有的。
只修报告本节；有 keep/drop 才按该入口改成只 Get。禁止把另一入口一起删掉，禁止按词头清号，禁止只改清单。报告没点名的入口不是缺口。
禁止贴补法 / hint。
{该条报告文件里本 type 节的 - 缺 / - 须补符号 / - 原文，禁止贴其它行}
```

   同波可并发。别改其它 type。每波必须改脚本扫的那一层（同号同入口闸=§2 步骤）。
4. 每波复检前记账：`py -3 <技能包根>/xc/tools/common/tool-common-rework-event.py --module <module> --stage 3 --kind gate --name <失败 type> --owner <type 与根因> --run-id <runtime/stage_runs/3-design.server.start.json 或 3-design.start.json 的 run_id> --status fail --detail <轮次与依据>`。命令失败即停，不复检。然后对修改文件运行第 1 步命令并加 `--file <文件名>`；只按新分文件报告重修仍红的 type，最多 5 波。跨篇影响由主 Agent 确定，同步复检受影响文件。分文件通过后才整包验一次，处理整包发现的跨篇缺口。
5. 仍失败：禁止再派该缺口；读取最终报告，记录未解决 type / 符号 / reason 和已完成项。继续本阶段不依赖该闸门的检查与诊断，缺前置的检查记录为阻塞；最后汇总全部卡点并报告失败。结构未通过不得执行要求结构通过的收口，不进写码。结构已过关才允许并进一次。
5.9 **真实符号（强制）**：详设点名的类 / 方法 / 字段必须在本轮源码或框架里存在。写前 Grep 验证，禁止用常量/宏/AutoProperty getter 冒充 method，禁止为过闸门新增硬编码符号；不存在即上游闸门缺口：登记阻塞，禁止下游回改 2-arch。不为此另写 `rule_ledger.yaml`。
6. 口径检查（阻断；有前置依赖的按序，互不依赖的继续执行并汇总）。不生成断言账本，不派 rule-ledger-writer。

   6.0 符号存在性预检（阻断）：dd 点名的类 / 方法 / 字段必须在本轮源码或框架里存在。

```bash
py -3 <技能包根>/skills/3-design-detail/6-design-detail-check-skill/scripts/tool-dd-check-symbols.py \
  --module-dir xtemp/<module> --declared-only
```

   非 0 → Read `3-design/runtime/dd_symbol_check.md`，只改 dd 符号名或补详设立项；禁止改代码迁就。

   6-a 阶段口径表：`settle_matrix.yaml` / `zhuang_fsm.yaml` / `window_matrix.yaml` 放 `3-design/runtime/`。

```bash
py -3 <技能包根>/skills/3-design-detail/6-design-detail-check-skill/scripts/tool-dd-check-runtime-rules.py \
  --module-dir xtemp/<module>
```

   脚本默认只报告（加 `--gate` 才 exit 1）。有 issues → Read `runtime_rules_check.md`，本阶段能补的当场补（缺骨架先跑同目录 `tool-dd-seed-runtime-rules.py`）；口径以 spec / hld / 知识库为准。

   6-c 引用回溯：详设里出现的 `MSG-*` 必须是本轮 2-arch 冻结核准的 id。不另写 `assertions.yaml`。

```bash
py -3 <技能包根>/skills/3-design-detail/6-design-detail-check-skill/scripts/tool-dd-check-truth-index.py \
  --module-dir xtemp/<module>
```

   非 0 → Read `3-design/runtime/truth_index_check.md`，只改详设里的错名，禁止改概要。

   6-e 设计裁定表：冲突逐条给出 authority / decision / landing / evidence。

```bash
py -3 <技能包根>/skills/3-design-detail/6-design-detail-check-skill/scripts/tool-dd-check-decisions.py \
  --module-dir xtemp/<module> --stage 3-design
```

   本阶段自校验（脚本默认只报告，`--gate` 才阻断）：只查 `landing=3-design` 的条目——`status=open` 必须当场裁定；`evidence` 的 `文件#符号` 必须可核对；`affected_files` 里非权威篇必须写「归属：<id>」。`landing` 是其它阶段的条目不在这里判，各阶段自己查。

6.1 **字段契约核对（与本步同批，动态脚本 + 阻断）**：先跑脚本（秒级，全量 dd 约 1 秒，不猜不改）：

```bash
py -3 <技能包根>/skills/3-design-detail/6-design-detail-check-skill/scripts/tool-dd-check-field-contract.py \
    --module-dir xtemp/<module>
```

脚本判两件机械事实，判据不绑玩法：
- **字段存在性**：dd 中 `set_/add_/mutable_<字段>` 的字段名必须在冻结协议里；
- **字段来源**：同一蓝图小节里，填充字段的语句附近必须出现取值口（`GetSvrData()->` / `GetSvrCfg()->` / `GetAlgorithm()->` / `Fill*/Send*/Set*` 调用）或可识别常量（`k*` / `INVALID_*` / `MV_*`）。

非 0 → 只按 `3-design/runtime/field_contract_check.md` 的「阻断」条，按 type 派回对应 detail skill **只补该字段**（语义或来源），补齐后重跑本步；`提醒` 段（协议注释过弱）只记账不阻断。语义是否写得对仍由主 Agent 判读，脚本只保证"有字段、有来源"。

## 焊装闭合（structure 组 wiring）

`dd_init.md` 的焊装表、直接跳转表、首末步骤与可达性由 structure 组 `wiring` 校验；失败按 `3-design/runtime/wiring_check.md` 修详设。脚本只核对已声明结构，不在本步逐张对照需求。

## Step 命名（唯一入口）

正式收口复用 structure 组的 `step-naming` 结果。

覆盖类去 `Step`、自建类保留 `Step`、玩法类不得用 `CommonGame` 前缀、文件名不得 `*_step`；本命令是命名规则的唯一实现。

## 本端收口

结构和基础内容通过之后、打印完成之前跑。禁止 `mark_phase.py`。

```bash
py -3 <技能包根>/xc/tools/common/tool-common-stage-run.py mark --stage 3-design --lane server --module-dir xtemp/<module> --skip-analysis
py -3 <技能包根>/xc/tools/common/tool-common-phase-gate.py --module <module> --stage 3-design --lane server --set-phase --clear-stale --skip-check-ids structure,truth-index
```

服务端这条运行记录不写 `analysis_passed` / `analysis_skipped`。分片栏只留在需求和概要；客户端记录仍用 `analysis_skipped`。本次开始记录只有服务端时，这条闸门写全局 `detailed`。客户端也已开始时，只写 `runtime/lane_done/3-design.server.json`，不写全局 phase。缺这份记录不得打印完成。结构和引用本技能已经跑过，闸门复用报告；状态机和阶段公共检查仍由这条闸门跑。不做分片分析，不写断言账本。

## 输出

- 结构报告只留 `blueprint_gaps.md`、符号 / 字段 / 焊装检查结果
- 不写 `claim_once.md`、`id_claim_once.done`、`rule_ledger.yaml`、`assertions.yaml`、`reference_parity.md`
- 不产出分片分析

## 禁止

- **本阶段只改本阶段产物**：发现上游（1-spec / 2-arch / 已冻结 hld）问题时只登记承接（design_decisions.yaml 的 deferred + 原因）或写报告，禁止回改上游
- 禁止改 1-spec、代码与 frame
