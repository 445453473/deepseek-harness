# 原子需求运行时校对策略

accept-build 的只读审计层：把 `AT-ST-*` 原子需求对到本轮真实运行证据。

不做的事：不改 `brief` / `contract` / `blueprint` / `land-source` 产物，不改业务代码，不写 phase，不替代 full gate。

## 位置

```text
server runtime + client runtime + server selftest
        |
        v
atom-runtime-audit（本策略）
        |
        v
repair-record → report → render → phase gate
```

必须放在现有 compile / docker / browserlogs 报错修复之后。审计处理的是「没有明确报错，但业务断言未被验证或失败」的剩余问题。

## 输入

| 输入 | 路径 | 说明 |
| --- | --- | --- |
| 原子账本 | `brief/runtime/spec_items.json` | AT ID 唯一来源 |
| 原子绑定 | `blueprint/runtime/bindings.yaml` | `atoms.<id>.units` / `no_code` |
| 场景卡 | `blueprint/runtime/atom_runtime_cards.yaml` | 本策略的判定依据；缺失时整轮 skip |
| 执行计划 | `accept-build/runtime/verify_plan.json` | effective lanes、client 根、server 根 |
| 服务端日志 | `runtime/gates/server/verify/docker-logs-*.log` | 本轮时间窗内 |
| 服务端分析 | `runtime/gates/server/verify/docker-analysis-*.json` | 可选 |
| 客户端日志 | `<client>/.cocoscli/logs/browserlogs/browserlogs-*.json` | 用 `run_browserlogs.py` 产出 |
| 自测结果 | `runtime/gates/server/verify/server-selftest-result.json` | `phases[].hit` |
| 结果文件 | server-compile / server-runtime / server-selftest / client / client-runtime | `result_step` / `json_field` 证据 |
| UI 探针 | `runtime/gates/atom-runtime/ui-probe.json` | 可选，缺失时 `ui_probe` 证据记为不可得 |

## 场景卡格式

```yaml
version: 1
atoms:
  AT-ST-xxx-yyy:
    mode: runtime            # runtime | ui | config | manual | no_code
    lane: server             # server | client
    owner_unit: UNIT-S-CHIP  # 必须属于 bindings.atoms.<id>.units
    scenario: opening dice high
    prerequisites:
      all:
        - kind: selftest_phase
          phase: 开局
          hit: true
    expected:
      all:
        - kind: docker_regex
          pattern: 'plus one'
    negative:
      any:
        - kind: docker_regex
          pattern: 'plus two'
    repair_targets: []       # 必须位于 server/client 根目录内；空表示不允许自动修
```

规则：

- `mode=runtime|ui` 必须同时有 `scenario` 与 `expected.all`。
- `AT` 必须在 `spec_items.json`；`owner_unit` 必须在 bindings 的 units 里；任一不符即配置错误，整轮 `status=error`，不猜。
- `repair_targets` 越界即配置错误。
- `config` / `manual` 模式本轮不判定，统一 `not_observable`。
- `no_code`（或 bindings 有 `no_code`）统一 `not_applicable`。

## 证据类型

| kind | 字段 | 命中条件 |
| --- | --- | --- |
| `docker_regex` | `pattern`，可选 `flags: i` | 本轮 docker 日志正则命中 |
| `browser_regex` | `pattern`，可选 `flags: i` | 本轮 browserlogs 正则命中 |
| `selftest_phase` | `phase`，`hit`（默认 true） | selftest 该阶段 hit 值相符 |
| `result_step` | `file`，`step`，`status`（默认 pass） | 对应 result JSON 的 steps 里存在该步骤与状态 |
| `json_field` | `file`，`path`，`equals`（默认 true） | 对应 result JSON 的点路径取值相等 |
| `ui_probe` | `selector` | `ui-probe.json` 的 `probes.<selector>` 为真值 |

`file` 取值：`server-compile` / `server-runtime` / `server-selftest` / `client` / `client-runtime`。

## 状态判定

```text
无场景卡                                     -> skip（整轮）
卡片配置错误                                  -> error（整轮，exit 2）
mode=no_code 或 bindings.no_code              -> not_applicable
mode=config|manual                            -> not_observable
prerequisites.all 未满足                      -> not_covered
prerequisites.all 不可得（缺文件/探针）        -> inconclusive
negative.any 命中                             -> failed
expected.all 全部命中                         -> passed
expected.all 有未命中                         -> failed
expected.all 全部不可得                        -> inconclusive
```

约束：

- `not_covered` 不计失败，不得写成「需求缺失」。
- `inconclusive` / `not_observable` 一律不计通过。
- 只有 `failed` 才进入根因分类。

## 根因分类（分类 Agent 只处理 failed / inconclusive）

| 分类 | 判据 | 去向 |
| --- | --- | --- |
| `implementation_defect` | 场景已覆盖，日志/结果明确指向 server 业务源码 | 可修候选（阶段三起） |
| `client_render_defect` | server 证据正常，客户端日志/探针指向 View/Controller | 可修候选（阶段三起） |
| `assertion_or_observability_gap` | 行为可能正确，但缺唯一观测点 | 补场景卡/埋点，不改业务 |
| `test_scenario_gap` | 前置未发生，本轮无法判定 | 补可控场景 |
| `spec_or_design_ambiguity` | 需求/设计/协议口径冲突 | 回 brief / contract / blueprint |
| `config_or_environment` | env / so.yaml / stack / 端口 / 资源 | 走现有 hard block |
| `framework_or_third_party` | 根因在框架层或外部依赖 | 不自动修，升级 |
| `cross_atom_or_architecture` | 需改协议、公共层、状态机 | 回 blueprint / land-source |

## 自动修复准入（阶段三，本阶段默认关闭）

只有同时满足 7 条才允许自动修，且必须逐条写进 `auto_repair_checklist`：

| 规则 | 含义 |
| --- | --- |
| `reproducible` | 同一场景可复现，不是一次性环境抖动 |
| `scenario_covered` | 前置已满足，`not_covered` 不得当 `failed` |
| `root_cause_single` | 有唯一根因指向 |
| `all_targets_allowed` | 改动文件都在场景卡 `repair_targets` 内 |
| `frozen_contract_unchanged` | 不改 proto / HLD / 公共框架 / 配置语义 |
| `rerun_available` | 能重跑同一场景并重收证据 |
| `no_cross_atom_conflict` | 不影响其它已通过 AT |

限制：**最多 1 轮**；只修一个根因簇；修后必须完整重打并重跑审计；仍 failed 则记 `unresolved_after_rerun` 并停止。

## 产物

| 产物 | 路径 | 写入者 |
| --- | --- | --- |
| 审计结果 | `runtime/gates/atom-runtime/atom-runtime-result.json` | 审计脚本 |
| 证据清单 | `runtime/gates/atom-runtime/atom-evidence.jsonl` | 审计脚本 |
| 场景覆盖 | `runtime/gates/atom-runtime/scenario-coverage.json` | 审计脚本 |
| 校对报告 | `atom-runtime-repair-report.md` | 审计脚本 |
| 根因分类 | `runtime/gates/atom-runtime/atom-runtime-classification.md` | 分类 Agent（仅 failed/inconclusive） |

## 与 full gate 的关系

- 节点在 `verify.yaml` 标 `optional: true`：缺产物不阻断 gate。
- 阶段一、二：审计结论不参与 full gate。
- 阶段四（需人工批准）：仅「场景已覆盖 + 重验仍 failed」的关键 AT 可计入 full gate。
- `not_covered` / `not_observable` / `inconclusive` 永不参与 full gate。

## 禁止

- 禁止从 `server_duty` 自然语言临场生成正则。
- 禁止把 `not_covered` 写成失败或通过。
- 禁止在 `repair_targets` 外改文件。
- 禁止修改 `spec_items.json` / `bindings.yaml` / dd / proto / `run/change.yaml`。
- 禁止用一次随机牌局宣称「全部原子需求已验收」。
