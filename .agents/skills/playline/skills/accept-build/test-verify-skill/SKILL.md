---
name: test-verify-skill
description: >
  校验服务端逻辑服与客户端 Cocos 工程：双端编译、预览、运行时日志，
  汇总报告并写 phase=build_accepted。用于 accept-build、逻辑服回归校验、客户端 cocoscli 验证。
  触发：test-verify / 验收 Gate / 重跑 Gate。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# Test Verify Skill

## Overview

对 **land-source-implement** 的产出做验收验证。执行顺序、lane、路径全部来自两处配置：

服务端节点失败只阻断依赖该节点的后续动作；其它前置齐全的服务端独立检查继续，缺前置项标阻塞，最后汇总全部卡点。全阶段闸门未通过不得标记成功。

- `references/yaml/verify.yaml`：节点、依赖、所属端、能力要求、结果文件（唯一编排事实源）
- `profile.yaml` 的 `verify` 分组：local dev / server / client 路径与能力开关

主 Agent 先跑 `build_verify_plan.py` 生成 `accept-build/runtime/verify_plan.json`，再按计划派发子 Agent；
汇总标准结果后调报告脚本产出 `test_verify_report.md` / `.html`，最后**只由阶段聚合闸门**写 `phase=build_accepted`。

| lane | 子 Agent | 校验对象 | 改码约束 |
|------|----------|----------|----------|
| **server** | localdev-sync-matcher/applier/verifier（协议适配，编译前）→ server-compile-checker → server-startup → server-runtime-verifier → server-selftest-verifier | server C++ 编译 + 服务启动 + docker 运行 + local-dev 协议适配 + 业务自测 | 子 Agent 最小改（修复循环内） |
| **client** | client-compile-checker → client-preview → client-runtime-verifier | client Cocos 工程编译 + 预览 + 运行时日志 | 子 Agent 最小改（修复循环内） |

> 两个 lane 均不依赖 6 产出，phase 闸门软检查，可独立测试。**默认 `--lane auto`：按 profile.common.lanes 解析，client 关闭时只跑 server；直接跑，不询问。**
>
> `auto` 解析规则：`client:false` → `server`；否则 → `both`。显式 `server|client|both` 只能收窄，profile 关闭的 lane 直接报错。
> 解析结果以 `verify_plan.json` 的 `lane` 为准；`full_gate` 用同一份计划计算。

> **不读旧记录**：只用 `--module` 指定的目录（默认 `test-verify-run`），不扫描其他 module 目录。

## When to Use

- `/accept-build`（默认 auto，按 profile 解析）—— 编译检查（并行）+ docker 日志 + client cocoscli 验证
- `/accept-build --lane server` —— 仅编译检查 + docker 日志
- `/accept-build --lane client` —— 仅客户端 cocoscli 验证（`--scene` 缺省 `loading-quick`）
- **不要用**：profile 未启用 `verify.capabilities.cocos_preview` 时用 `--lane client`

## Input / Output

### server lane

| 输入 | 来源 |
|------|------|
| xc_spce_info.json | `req/xc_spce_info.json` |
| server 源码 | `profile.yaml` 的 `verify.server_code_root`（不得写死目录） |
| local-dev | `profile.yaml` 的 `verify.local_dev_root` |

| 输出 | 路径 |
|------|------|
| 标准结果 | `runtime/gates/server/verify/server-compile-result.json` + `server-runtime-result.json` |
| 编译日志 | `runtime/gates/server/verify/compile-log-*.json` + `compile-raw-*.log` |
| docker 日志 | `runtime/gates/server/verify/docker-logs-*.log` + `docker-analysis-*.json` |
| 协议适配 | `runtime/gates/localdev/sync/sync-result.json` + `sync-adapt-report.md` |
| 业务自测 | `runtime/gates/server/verify/server-selftest-result.json` |
| 报告 | `report_meta.json` → `test_verify_report.md` / `.html` |
| 执行计划 | `accept-build/runtime/verify_plan.json` |
| 阶段结果 | `runtime/stage_runs/accept-build.json` + `runtime/step_timings.md` + `runtime/phase_gate/accept-build.md` |
| phase | `build_accepted`（仅阶段聚合闸门全绿时） |

### client lane

| 输入 | 路径 |
|------|------|
| Cocos 工程根 | `profile.yaml` 的 `verify.client_project_root`（`--dir` 仅诊断覆盖） |
| 详细流程 | [`references/policies/cocoscli-verify-flow.md`](references/policies/cocoscli-verify-flow.md) |

| 输出 | 路径 |
|------|------|
| 标准结果 | `runtime/gates/client/verify/client-result.json` |
| cocoscli log | `<client_code_root>/.cocoscli/logs/{compile,browserlogs}/*.json` |
| 整理日志 | `runtime/gates/client/verify/` |

## Workflow

```text
test-verify-skill [--module <m>] --lane auto|server|client|both [--profile <p>]
                  [--cards <id,...>] [--scene <scene>] [--dir <dir>] [--no-phase] [--auto-script run]
                  [--sync-mock] [--selftest] [--selftest-timeout <sec>]
```

> `--module` 缺省 `test-verify-run`。
> `--auto-script run` 使用配置驱动打牌脚本(需先跑 `poco-script-gen-skill` 生成)，缺省 `default` 用写死脚本。
> `--sync-mock`（默认开）协议适配；`--selftest`（默认开）+ `--selftest-timeout`（默认 180 秒）server 侧自测。两者仅对 server / both lane 生效。

### Step 1 — Context（主 Agent）

- 记录 `start_ts`（北京时间 ISO8601，供 docker 日志 `--since` 用）
- **清理旧 verify 产物**：删 `<module>/runtime/gates/` 下旧文件 + 旧报告
- phase 闸门**软检查**（`run/change.yaml` 不存在或 `phase != source_landed` → 警告不阻断）
- **不写 phase**：`verifying/verified/verify_failed` 一律不在本步骤写

### Step 1.1 — 生成执行计划（主 Agent，强制）

```bash
py -3 <技能包根>/scripts/test-verify/build_verify_plan.py --lane auto --write --json
```

- 读 `run/change.yaml` + `profile.yaml` + `references/yaml/verify.yaml`，解析 effective lanes、profile 路径、拓扑分层。
- 写 `<module>/accept-build/runtime/verify_plan.json`；后续所有步骤只读该文件里的路径，不再自己拼目录。
- 计划里的节点 id 必须与本阶段执行顺序一致，否则直接判失败（防三处各写一套）。
- profile 未声明 `verify` 分组或缺占位符 → 立即停，禁止回退到任何硬编码目录。

### Step 1.2 — 阶段运行记录开始（主 Agent，强制）

```bash
py -3 <技能包根>/scripts/common/tool-common-run-manifest.py create --module-dir run/<module> --stage accept-build
py -3 <技能包根>/scripts/common/tool-common-stage-run.py start --stage accept-build --lane <lane> --module-dir run/<module>
py -3 <技能包根>/scripts/common/tool-common-pipeline-timer.py start --module <module> --stage 6
```

子 Agent 不创建 stage run / run manifest；只有主 Agent 收口。

### Step 1.5 — 同步交付代码（主 Agent）

主 Agent 从 `TestConfig.json`（缺省 `profile.yaml` 的 `verify.delivery_config`）读取 `InputDir` 与 `CodeDeliver` 字段，
按 lane 将交付快照反向回填到 profile 声明的工程路径（与 02 提交产物方向相反）：

- `CodeDeliver.server.dirs` / `CodeDeliver.server.files`：逐项 Copy-Item 到 server 工程路径
- `CodeDeliver.client.dirs` / `CodeDeliver.client.files`：逐项 Copy-Item 到 client 工程路径
- 源不存在时明确报错并停止，不静默跳过

### Step 1.6 — Client 预览前置（client / both lane）

0. 先跑 `py -3 <技能包根>/scripts/client/tool-client-compile-ready.py --module-dir run/<module> --strict`；非 0 停，先修 `compile.config` / bundle meta / protobuf type shim / tsconfig / splash。
1. `settings/v2/packages/builder.json` 的 `splash-setting.url` 不能为空，且指向存在的相对路径（如 `assets/loading/res/texture/splash/*.jpg`）。为空或路径不存在 → `splash_config_missing`，先修再预览；重启编辑器使配置生效。
2. 自动对局 URL 必须跳过登录页：`quick=1`（或 `autotest=1`）。`run_preview_and_auto.py` 已默认补 `quick=1`；手工传 `--query-extra` 时不要覆盖掉。
3. 先启动 auto_play 服务（5004），再加载/刷新预览页。旧预览页先 `cdp-cli close`，避免 `cocoscli previewscene` 复用旧页面导致脚本未更新。
   `cocoscli previewscene` 可能选中 `about:blank` / `file://` 页；拿到「预览地址」后，用 `cdp-cli new <预览地址>` 新建页面，再 `cdp-cli go <id> reload`，确保加载的是当前构建。
4. 预览页加载后检查 `window.autoTest` 与 `window.pocoMahjong`：缺失 → `poco_not_started`，检查 `scripts/autoTest/AutoTest.install` 是否调用 `startPocoService`。
5. `run_preview_and_auto.py` 退出码 2 = auto_play 超时，必须计 full gate 失败；禁止把超时当 0。

### Step 2 — 派发子 Agent（双端编译并行 + 后续串行）

> **双端编译并行**：server compile 与 client compile 无依赖，并行执行。编译通过后 server 启动 → client 预览 → server 运行时 → client 运行时（串行）。

> **新增阶段**：phase 1.7 协议适配（server / both，编译前，三步 matcher → applier → verifier，见 [`references/policies/localdev-sync-flow.md`](references/policies/localdev-sync-flow.md)）；phase 4.5 server 自测（server / both，server_runtime 之后，见 [`references/policies/server-selftest-flow.md`](references/policies/server-selftest-flow.md)）；phase 6.5 原子需求运行时校对（双端，自测之后、修复记录汇总之前，见 [`references/policies/atom-runtime-audit-policy.md`](references/policies/atom-runtime-audit-policy.md)）。
>
> **原子校对是只读可选层**（`verify.yaml` 节点 `optional: true`）：从 `blueprint/runtime/atom_runtime_cards.yaml` 场景卡出发，把 `AT-ST-*` 对到本轮 docker/browserlogs/selftest 证据，输出 `passed / failed / not_covered / not_observable / inconclusive`。不阻断 full gate，不改业务代码；仅 `failed` 才进入失败分类。场景卡缺失时整轮 skip。

调度规则：

| `--lane` | phase 1 | phase 2 | phase 3 | phase 4 | phase 5 | phase 6 | phase 7 | phase 8 |
|----------|---------|---------|---------|---------|---------|---------|---------|---------|
| `both` | 同步交付代码 | 双端编译检查（server∥client） | server启动 | client预览 | server运行时 | client运行时 | 修复记录汇总 | 归档fix-report |
| `server` | 同步交付代码 | server编译 | server启动 | — | server运行时 | — | 修复记录汇总 | 归档fix-report |
| `client` | 同步交付代码 | client编译 | — | client预览 | — | client运行时 | 修复记录汇总 | 归档fix-report |

**派发方式**：主 Agent 填 [`references/agents/*.md`](references/agents/) 标准模板（注入路径、轮次、时间边界），agent 读取模板中的收尾硬卡执行，逐个派发 `Task`。

| 子 Agent | 模板 | 职责 |
|----------|------|------|
| localdev-sync-matcher | [`agents/localdev-sync-matcher.md`](references/agents/localdev-sync-matcher.md) | 只读比对当轮服务端协议与 local-dev 三端，输出 gap 清单（禁止写死替换表） |
| localdev-sync-applier | [`agents/localdev-sync-applier.md`](references/agents/localdev-sync-applier.md) | 按清单最小改 + `npm run build` 验证（无人工确认） |
| localdev-sync-verifier | [`agents/localdev-sync-verifier.md`](references/agents/localdev-sync-verifier.md) | 适配自检（逐条落地 + 快照一致性 + 编译证据 + 越界检查）+ 生成适配报告 |
| server-compile-checker | [`agents/server-verifier.md`](references/agents/server-verifier.md) | stack 登记 + 编译检查 + 编译修复（≤20 轮），**不含服务启动** |
| server-startup | （主 Agent 内联） | 从 stack-registration.json 取 stack → restart_services → 健康检查 + 端口可达 |
| client-compile-checker | [`agents/client-verifier.md`](references/agents/client-verifier.md) | Step 0 编译配置检查 + doctor + open + compile 修复（≤3 轮），**不含预览** |
| client-preview | （主 Agent 内联） | run_preview_and_auto.py（退出码 0=pass / 2=超时 hard_block / 3=卡死不阻断） |
| server-runtime-verifier | [`agents/server-runtime-verifier.md`](references/agents/server-runtime-verifier.md) | docker 日志 + error_type 分流 + 运行时修复（≤2 轮） |
| server-selftest-verifier | [`agents/server-selftest-verifier.md`](references/agents/server-selftest-verifier.md) | protocol-bot 冒烟 + 从当轮代码推导阶段断言 + 覆盖表（失败计入 full gate） |
| client-runtime-verifier | [`agents/client-runtime-verifier.md`](references/agents/client-runtime-verifier.md) | browserlogs + 运行时修复（≤2 轮）+ 牌局结束验收 |
| 修复记录汇总 | （主 Agent 内联） | 汇总 fix-report → verify-repair-record.md |
| 原子需求校对 | [`agents/atom-runtime-auditor.md`](references/agents/atom-runtime-auditor.md) | 审计脚本确定性判定 + 仅对 failed/inconclusive 做根因分类（不改代码、不写 phase） |
| 归档fix-report | （主 Agent 内联） | 复制 fix-report + meta.json → `run/<module>/accept-build/runtime/fixs/<时间戳>/` |
| report-aggregator | [`agents/report-aggregator.md`](references/agents/report-aggregator.md) | 汇总标准结果 → `report_meta.json` |

**闸门规则**：

- localdev-sync-verifier 返回 Hard Block（matcher/applier 失败、build_ok=false、gap_unresolved 或 out_of_scope 非空）→ 停止后续 server Agent（编译 / 启动 / 运行时 / 自测），直接进 修复记录汇总 → Report
- server-selftest-verifier 返回 status=fail → **计入 full gate**（phase 落 `verify_failed`），但不停后续步骤，进 修复记录汇总 → Report
- server-compile-checker 返回 Hard Block → 停止后续 Agent（server启动 / client / client-runtime / docker / selftest），直接进 修复记录汇总 → Report
- client-compile-checker 返回 Hard Block → 停止后续 client Agent，server lane 不受影响
- client-preview 退出码 2（超时）→ hard_block=true，停止整个流程
- client-preview 退出码 3（卡死）→ hard_block=false，继续后续运行时诊断
- client-preview 必须等 server-startup 完成且非 Hard Block（preview/auto_play 需连接运行中的 server）
- client-runtime-verifier 必须等 client-preview 完成（browserlogs 依赖 preview 页面存在）
- server-runtime-verifier 在 client-runtime-verifier 之前执行（docker 日志覆盖全程，server 修复优先）
- Hard Block 不跳过 修复记录汇总 / 归档 / Report / Phase / profiler finalize
- 子 Agent 按 [`publish/verify-result.md`](references/publish/verify-result.md) 模板写标准结果 JSON
- 每个编译/运行时 Agent 每轮修复后更新对应 fix-report.md（repair_log_path）
- 修复记录汇总读取 4 份 fix-report + 4 份 result JSON，合并为 verify-repair-record.md
- 归档fix-report 复制 4 份 fix-report + meta.json 到工作区 `run/<module>/accept-build/runtime/fixs/<时间戳>/`，供后续执行历史修复参考

### Step 2.5 — 修复记录汇总（主 Agent）

主 Agent 派发修复记录汇总 Agent，读取各阶段 fix-report.md + result JSON（编译 / 运行时 / 协议适配），合并为
`<module>/verify-repair-record.md`。格式见 [`references/policies/repair-policy.md`](references/policies/repair-policy.md)。

### Step 2.6 — 归档 fix-report（主 Agent）

主 Agent 派发归档 Agent，复制 fix-report + `meta.json`（含 module/lane/checks 摘要）
到工作区 `run/<module>/accept-build/runtime/fixs/<时间戳>/`。归档失败不阻断主流程。

后续执行的编译/运行时 Agent 可扫描工作区 `run/<module>/accept-build/runtime/fixs/*/meta.json`，以及技能包遗留的 `references/fixs/*/meta.json`，匹配历史问题，
读对应 fix-report.md 提取历史修复方案优先尝试。

### Step 2.7 — 原子需求运行时校对（主 Agent，只读可选）

在 server 自测之后、修复记录汇总之前执行：

```bash
py -3 <技能包根>/scripts/test-verify/tool-verify-atom-runtime-audit.py \
  --module-dir run/<module> --since "<start_ts>"
```

- 输入：`blueprint/runtime/atom_runtime_cards.yaml` 场景卡 + `spec_items.json` + `bindings.yaml` + 本轮 docker/browserlogs/selftest/result。
- 输出：`runtime/gates/atom-runtime/`（`atom-runtime-result.json`、`atom-evidence.jsonl`、`scenario-coverage.json`）+ `<module>/atom-runtime-repair-report.md`。
- 退出码：`0` 完成（含 skip）；`2` 场景卡配置错误；`1` 门禁 fail。
- 仅当结果里有 `failed` / `inconclusive` 且开启 `--atom-classify`（默认开）时，才派 `atom-runtime-auditor` 写 `atom-runtime-classification.md`。
- **不参与 full gate**；结论计入 `verify-repair-record.md` 的「原子需求运行时校对」一节。

### Step 3 — Report（主 Agent）

主 Agent 调 report-aggregator 写 `report_meta.json`，再依次调脚本渲染：

```bash
py -3 <技能包根>/scripts/test-verify/generate_report_md.py --module-dir run/<module>
py -3 <技能包根>/scripts/test-verify/generate_report_html.py --module-dir run/<module>
```

字段表 + artifacts + 模板说明见 [`references/policies/report-policy.md`](references/policies/report-policy.md)。
`report_meta.json` 字段以 [`references/publish/report-meta.md`](references/publish/report-meta.md) 为准。

### Step 4 — 阶段收口（主 Agent，强制）

**Phase Policy 永远高于 Error Policy。** 任何结果都先经 Report，再由阶段聚合闸门判定 phase：

```
full_gate = (plan.lane == "both") and (not --cards) and (not --no-phase) and (not --dir)

full gate:     PASS → verified | FAIL → verify_failed | Hard Block → verify_failed
非 full gate:  所有结果 → phase 不变
```

> 参与 full gate 的失败源含协议适配（localdev-sync）与 server 自测（server-selftest）。

固定收尾顺序（无论 PASS/FAIL/Hard Block 都执行）：

1. 节点耗时补记：`pipeline-timer.py import --stage 6 --steps-json <node_timings.json>`
2. `stage-run mark --stage accept-build --lane <lane>`
3. `tool-common-utf8-bom.py` + `tool-common-check-md-encoding.py`
4. `tool-common-rework-report.py --stage 6`
5. phase：PASS 分支 `phase-gate --stage accept-build --lane <lane> --set-phase --clear-stale`；FAIL 分支先跑只读 gate，再 `tool-common-change-phase.py --set verify_failed`
6. `run-manifest summary --stage accept-build`
7. `pipeline-timer end --stage 6`

Gate 清单：`scripts/common/phase_gates/accept-build.yaml`（step-timings / verify-plan / client-runtime-acceptance + 必需产物）。

Hard Block 只负责 `hard_block=true` + 停后续验证 + 进 Report，**不直接写 phase**。Hard Block **永远不跳 Report / 收口 / profiler finalize**。

**最后一步（必须）**：跑 `py -3 <技能包根>/scripts/profiler-usage/trace_mark.py --step command.complete` finalize profiler trace。

## Runner 执行（强制）

- 严格按 `verify_plan.json` 的节点顺序执行。`runner: main` 由当前会话跑脚本。`runner: agent` 由当前会话派 `subagent`，prompt 用该节点角色卡；`provider` 和 `model` 都不传。同一依赖层的节点一起派，派出后结束本轮，等子 Agent 完成通知。由当前会话派叶子，禁止 sleep、poll、`send_message`。
- 子 Agent 不可用时停止并报告，禁止当前会话代跑编译、启动或预览。

## Notes / Constraints

1. phase 闸门**软检查**（不阻断）；两个 lane 均不依赖 6 产出。
2. 子 Agent 最小改（只动报错处，不顺手重构，不加防御性代码）；修复轮数兜底（server 编译 20 轮、client 编译 3 轮、docker/browserlogs 2 轮）。详见 [`references/policies/repair-policy.md`](references/policies/repair-policy.md)。
3. client lane 由 `profile.verify.capabilities.cocos_preview` 控制（不再用 `profile == game-mahjong` 判断）；`--scene` 缺省 `loading-quick`，客户端工程根缺省 `verify.client_project_root`。
4. client lane 禁止直接跑 `cocoscli verify`（套娃冲突）；只用验证管线子命令。
5. 不回写 `spec_*` / `hld` / `task_*` / `design_*` / `implement_report.md`。
6. docker 日志覆盖整个 accept-build 时间段（从 `start_ts` 到结束）。
7. server lane 硬阻断（退出码 3）：只跳后续验证步骤，**永远不跳 Report / Phase / profiler finalize**。
8. 主 Agent 不直接修改 server C++ 或 client 脚本；改码由子 Agent 在修复循环内完成。
9. **phase 只由 `tool-common-phase-gate.py --stage accept-build --set-phase` 写**；`tool-common-change-phase.py --set verify_failed` 仅用于 full gate 失败分支。`mark_phase.py` 已不在正式链路。
10. 路径只能来自 `verify_plan.json`。新增 profile 只需补 `verify` 分组，不改节点顺序。
11. server 编译默认带 `--reuse-if-fresh`：镜像不比 proto / logic-host 旧、且存在比源码新的可用 `.so` 时跳过 `docker build`；`--up` 不复用。复用命中仍必须写完整 result JSON 与 compile 日志（证据链不能缺），并在 `steps[compile]` 标 `reused`。

## 资源

| 路径 | 用途 |
| --- | --- |
| `references/yaml/verify.yaml` | 节点图：id / runner / lanes / depends_on / requires / result（唯一编排事实源） |
| `scripts/test-verify/build_verify_plan.py` | 生成/校验 `verify_plan.json`（lanes + profile 路径 + 拓扑分层） |
| `scripts/common/phase_gates/accept-build.yaml` | 阶段聚合闸门清单 |
| `references/agents/server-verifier.md` | server 编译验证子 Agent Prompt 模板（支持 compile-only 模式） |
| `references/agents/client-verifier.md` | client 编译验证子 Agent Prompt 模板（支持 compile-only 模式 + Step 0） |
| `references/agents/client-runtime-verifier.md` | client 运行时验证子 Agent Prompt 模板 |
| `references/agents/server-runtime-verifier.md` | server docker 运行验证子 Agent Prompt 模板 |
| `references/agents/localdev-sync-matcher.md` | 协议差异分析子 Agent Prompt 模板（只读） |
| `references/agents/localdev-sync-applier.md` | 协议适配应用子 Agent Prompt 模板 |
| `references/agents/localdev-sync-verifier.md` | 协议适配自检 + 适配报告子 Agent Prompt 模板 |
| `references/agents/server-selftest-verifier.md` | server 自测（bot 冒烟 + 阶段断言）子 Agent Prompt 模板 |
| `references/agents/report-aggregator.md` | 报告汇总子 Agent Prompt 模板 |
| `references/publish/verify-result.md` | 验证 Agent 统一结果 JSON 模板 |
| `references/publish/report-meta.md` | report_meta.json 字段模板 |
| `references/policies/server-verify-flow.md` | server lane 详细流程（Step 2a.0a/2a.0/2a.0b/2a.0c/2a.1/2c） |
| `references/policies/localdev-sync-flow.md` | 协议适配流程（matcher → applier → verifier，自动自检 + 报告） |
| `references/policies/server-selftest-flow.md` | server 自测流程（冒烟 + 阶段断言口径 + 计入 gate） |
| `references/policies/cocoscli-verify-flow.md` | client lane 验证管线详细流程 |
| `references/policies/repair-policy.md` | 修复循环策略（轮数 + before_ts + error_type 分类 + Hard Block 语义） |
| `references/policies/atom-runtime-audit-policy.md` | 原子需求运行时校对（场景卡 + 证据类型 + 状态机 + 自动修复准入） |
| `scripts/test-verify/tool-verify-atom-runtime-audit.py` | 原子校对确定性审计器（只读） |
| `references/agents/atom-runtime-auditor.md` | 失败 AT 根因分类子 Agent 模板 |
| `references/policies/report-policy.md` | 报告策略（report_meta.json 字段 + artifacts + 模板） |
| `scripts/test-verify/check_proto_consistency.py` | 协议一致性检查（server .proto vs client .ts，独立工具，不在验收节点内） |
| `run/<module>/accept-build/runtime/fixs/` | fix-report 历史归档目录（各时间戳子文件夹 + meta.json）；技能包 `references/fixs/` 只保留迁移前旧档 |
| `scripts/test-verify/ensure_localdev_stack.py` | stack 登记（六步事务） |
| `scripts/test-verify/ensure_cmake_games_dir.py` | CMake 预检 UNIFIED_GAMES_DIR |
| `scripts/test-verify/sync_logic_host_protocol.py` | logic-host 协议命名同步（旧命名自动替换） |
| `scripts/test-verify/compile_server.py` | server 编译检查 + version 兜底 + 启动服务 |
| `scripts/test-verify/collect_docker_logs.py` | docker 日志收集 + error_type 分类 |
| `scripts/test-verify/mark_phase.py` | 已废弃：第五阶段不再调用，phase 统一由 phase-gate 写 |
| `scripts/test-verify/install_cocoscli.py` | cocoscli 幂等安装 |
| `scripts/test-verify/run_preview_and_auto.py` | client 预览+自动对局封装 |
| `scripts/test-verify/run_browserlogs.py` | client browserlogs 安全包装 |
| `scripts/test-verify/check_bundle_meta.py` | client_res_id .meta isBundle 检查+修复 |
| `scripts/test-verify/generate_report_md.py` | md 报告生成 |
| `scripts/test-verify/generate_report_html.py` | HTML 报告生成 |
| `scripts/poco/gen_poco_script.py` | Poco 脚本生成器(分析 UI 代码生成配置驱动脚本) |
| `../poco-script-gen-skill/SKILL.md` | Poco 脚本生成 skill 定义 |
| `verify.local_dev_root` 下的 `scripts/_common.py` | STACKS + GAME_NAME_STACK |
| `verify.local_dev_root` 下的 `scripts/compile_game.py` | 按 gameid 编译 Logic .so + 构建镜像 + 启动服务 |
