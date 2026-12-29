---
name: 7-code-client-check-fix-skill
description: 客户端写码后运行收口校验，按缺口修复并复验。触发：client-check-fix、客户端校验修复。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。

# 7-code-client-check-fix-skill

**不手搓命令，只跑 runner。** 闸门只认 runner 退出码与 `client_verify_code.json`；修复只认 `next_actions`。

lane 按 flow 顺序执行时，本步在 `6-code-client-req-regression-skill` 之后。上一拍的 `gap` 留在回归报告里，不阻止进入本步。本步不把这些 `gap` 改成通过。

跟需求的验收只在上一拍：对照原始需求卡。本步不对照详细设计。本步只查代码自身：重复符号、导入、编码规则、监听空方法、新增 ESLint error。

## 调用

```text
py -3 <技能包根>/scripts/client/tool-client-verify.py \
    --module-dir run/<module> --stage code
```

- 一次进程跑完全部 checker，产出：
  - `land-source/runtime/client_verify_code.json`：每步状态 + `next_actions[]` + `phase_gate`
  - 各 checker 自己的报告（`client_dup_symbol_check.json`、`client_eslint_check.json` …）
- 轮次：默认 5 轮，状态在 `land-source/runtime/client_verify_state.json`。超限直接 `ROUND_LIMIT` 退出 1；只有显式 `--reset` 才能重开。全绿收口后轮次自动清零，下一轮新工作重新计数。未满 5 轮时继续按报告修，不因单轮失败停掉整段。
- 全绿后自动跑 `tool-common-phase-gate.py --stage land-source --lane client --clear-stale --strict`，再 `stage-run mark --lane client`，然后同一条闸门加 `--set-phase`。这一步才写 `runtime/lane_done/land-source.client.json`。`warn` 也算不过，闸门不过 = 本步失败。profile 还启用服务端时不写全局 phase；只启用客户端时写 `source_landed`。
  runner 刚跑过的项用 `--skip-check-ids` 复用报告（只校验报告存在），闸门只重跑 input/compile/stage/skill-config/timings 等专属项，避免同一轮双跑。
- 只查单步排障：`--step dup --step eslint`；只看不记轮次：`--dry-run`。

## 修复清单（verify 失败后）

```text
py -3 <技能包根>/scripts/client/tool-client-remediation.py \
    --module-dir run/<module>
```

产出 `land-source/runtime/client_remediation.md` / `.json`：

- 按文件聚合 `DUP_*` / `eslint` / `RU_*` / `NULL_01` / `VL_*`；
- 每条给建议动作；能在 change set 命中的带 `atom` / `stage` / `change_action`；
- **先修文件项最多的前几个**（AniView / 2DView 这类），不要按报告顺序逐条扫。

## 出口判定

1. 退出码 0，且 `client_verify_code.json` 的 `phase_gate.status == pass`。
2. 退出码 1：按 `next_actions` 修，然后重跑；**不要只看前几条**。
3. 退出码 2：工具/配置问题（facts 不可用、eslint 执行失败），先修环境，不算业务缺口。
4. `ROUND_LIMIT`：把仍失败的步骤与 kind 打出来，停手并失败，禁止 `--reset` 刷轮次掩盖问题。

## next_actions → 回写 skill

机器口径在 `scripts/client/client_findings.yaml` 的 `dispatch:`（runner 与报告共用同一份）。

| kind 前缀 | 回写 skill |
| --- | --- |
| `stage_*` | `0-blueprint-client-stage-skill` |
| `DUP_*` / `baseline_*` / `undeclared_*` / `change_*` / `prewrite_missing` / `NULL_01` | 按 `next_actions[].file` 落点：`script/config/`→2-define、`script/data/`→3-game-data、`script/protocol/gameCmd|recoverCmd/`→4-cmd、`script/protocol/`→1-protocol、`script/control/`→4-cmd、`script/layer/`→5-interaction |

- `file` 为空才回默认 skill。
- `config_errors` / `tool_error` 不算业务缺口：先修工具链。
- 修复只改本玩法代码里报告点名的文件。不回 blueprint 补详设，也不按详设扩写码范围。

## 各步在查什么

| 步骤 | 脚本 | 阻断条件 |
| --- | --- | --- |
| dup | `tool-dup-symbol-check.py --from-plan --gate` | `DUP_01/02/03/04`。重复实现按代码自身判，不把详设当验收 |
| import | `tool-import-check.py` | 相对 import 目标 `.ts` 不存在 |
| rule | `tool-check-fix.py --from-plan --auto-fix --gate` | `RU_01` flatMap、`RU_02` 不安全 cast、`NULL_01` 可空容器逐字段写入 |
| view | `tool-view-listen-check.py --gate` | `VL_01` 空方法体、`VL_02` 只剩 `void x;`、`VL_03` 「由…负责」甩锅注释 |
| eslint | `tool-eslint-check.py --from-plan --baseline <runtime>/client_eslint_baseline.json --gate --no-fix` | 只阻断**新增** ESLint error；baseline 记录存量（`--fix` 由 rule 步之外的修复轮完成） |

### ESLint baseline（存量债）

首次或基线变更时，把当前存量 error 记入 baseline：

```text
py -3 <技能包根>/skills/land-source/7-code-client-check-fix-skill/scripts/tool-eslint-check.py \
  --game-id <module> --client-res-id <client_res_id> --code-root <client_code_root> \
  --from-plan <module>/land-source/runtime/client_action_plan.json \
  --baseline <module>/land-source/runtime/client_eslint_baseline.json --write-baseline --no-fix
```

之后 `verify` / phase gate 自动只阻断新增 error；存量在 `client_eslint_check.json` 的 `baseline_matched` / `baseline_total` 中可见。

### 修复依据（编码规则）

`NULL_01` / `RU_02` / `DUP_02_*` 的人工修法见知识库 `rules/fw-rules-coding.md` 对应章节（`NULL_01` → §3.2 可空容器；`RU_02` → §五 语言特性；`DUP_*` → §四 同名函数）。按 finding code 查对应章节，不整卡读；`RU_01` 由 `--auto-fix` 处理。

### 已知编译/预览修复

- `TS2304 Cannot find name 'protobuf'` / `TS2686`：检查 `dts/protobuf-global.d.ts`（`import type` + `declare global`）；**禁止**给 `*_protocol.ts` 加 `import * as protobuf from ".../protobufjs"`，Cocos 运行时会报「不支持目录导入」。

## 禁止

- 禁止绕过 runner 用「文件存在」或控制台输出当通过。
- 禁止整份推倒重写、禁止跳过修复步骤、禁止忽略 ESLint error 级问题。
- `change-set` / `ownership` / `tsc` 已停用。其余 checker 与 phase gate 项禁止再放宽。校验失败只改本玩法产物。
