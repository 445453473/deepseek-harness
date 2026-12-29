# Harness 修复经验方法（按失败类轮换）

成功率核心：在**已有失败用例**上按 `failure_class` 选不同方法尝试；单阶计次修复上限 `FIX_LIMIT=10`，达限 → `pending_human` 入报告队列并**跳过续跑**，不挡整轮其它阶。

用法：6-test-fixed 的子 Agent 读本文件；按 `attempt`（0-based，与 `fix_attempt` 对齐）取下一方法。
机读副本：**`core/pipeline/repair.py`** 的 `METHODS` / `METHOD_ACTIONS`（选招唯一 home。改序须双改 + `test_harness_pressure`）。
选招/执行经 `repair.plan_attempt` → `execute_attempt`。机械 method 由 `execute_attempt` 调 `apply_method`。需要改场景的方法由本步子 Agent 改完再复核。成功后追加本模块 `runtime/.../harness/experience.md`。

## 共用硬约束

- 不计次类（`inherit_conflict` / `server_defect` / `unsupported`）不烧 `fix_attempt`；换方法但不计入上限。
- 禁止改期望让回放变绿；禁止伪造 `live_run`。
- 回写由子 Agent 按名和功能项定种后再 `--apply`。说不清则为 `pending`，不写盘。
- **exact / 本库卡改牌（C2）**：改的是 KB `*/data` 正文时，必须同步本游戏库卡 + `data --render`（须重出时先删 scenario/`build_accepted` 再 `--draft`）刷新 `data.lock`；只改 `3-data` 不 render → `data_ready` 会卡。verified 脏稿缺 settlement 时删 verified 后重 draft。

## `case_defect`（计次）

| attempt | 方法 | 动作摘要 |
| --- | --- | --- |
| 0 | `limits-align` | 对照 KB data Index段 核对验什么/限制；补 limits |
| 1 | `scenario-delta` | 按设计面「改什么」重对差分；exact 查是否误改 |
| 2 | `encode-budget` | encode 超张 → 减 BCD / 垫牌占用（见 FAN 快查） |
| 3 | `safe-pad` | `815`/中途窗 → 换安全垫；十三幺只用 2–8；固定财神旁家禁持癞子本张×3/×4（改非癞子刻或补 power）；连杠补全中段 `play` |
| 4 | `settlement-row` | fixtures/期望表缺胡法行 → 补行；空表先删 scenario/settlement/`build_accepted` 再 `data --draft`，然后 render |
| 5 | `hu-prereq` | 摸胡仅 `power=4` → 固定财神 + `shou_ti_shi_san`；牌面开关已齐仍 `TestHu=0` → handoff_program；永久禁 → blocked |
| 6 | `assert-skip` | 成胡但对拍番分 → 断言跳过表字段；勿改 SO |
| 7 | `kb-ref-resync` | 删 scenario/settlement/`build_accepted` 后 `--draft`，从 kb_ref 重出骨架再叠差分 |
| 8 | `based-on-chain` | 数据闸原文写入 agent-tasks（登记名 diverge_cross_stage）。这一步不改 Action步骤；子 Agent 分析后再继续 |
| 9 | `narrow-scope` | 缩小本案验点；残留进报告队列注明未解差分 |

## `implementation_defect`（本管线不改 SO · 移交 fixcode）

`action=handoff_program` → `program-defects.json`；继续跑完其它用例。
下列方法供 **`skills/playline/fixcode`** 消费证据时参考，本管线不改业务码。

| 轮换 | 方法 | 动作摘要 |
| --- | --- | --- |
| A | `localize-diff` | replay raw 定位协议/牌面差分 |
| B | `rerun-same` | 同 fixture 确认非 flake |
| C | `so-formal` | 正式 SO + `live_run=true` |
| D | `seat-window` / `config-key` / `gang-draw` / `multi-hu` | 按证据细分根因 |
| E | `handoff_program` | 写入缺陷清单；保留用例供复验 |

## `inherit_conflict`（不计次）

| 轮换 | 方法 | 动作摘要 |
| --- | --- | --- |
| A | `base-exclude` | `base-cases.md` excluded |
| B | `base-rehang` | 基座行按名功能重挂 exact 或改 new |
| C | `derived-fix` | 改 `derived-cases.md` 派生行 |
| D | `queue-report` | 说不清 → 报告队列 |

## `server_defect`（不计次）

| 轮换 | 方法 | 动作摘要 |
| --- | --- | --- |
| A | `defect-id` | 必须带 `defect_id`；不改期望 |
| B | `evidence-pack` | 打包 replay + 协议差分进报告 |
| C | `skip-continue` | 跳过续跑下游无关阶 |

## `unsupported`（不计次）

| 轮换 | 方法 | 动作摘要 |
| --- | --- | --- |
| A | `mark-blocked` | `expect.unsupported` → blocked |
| B | `waive-design` | 若属设计裁切 → 回流设计面 waived（不在验证面抬 in） |
| C | `queue-report` | 边界不清 → 报告队列 |

## 成功回写

每案首次绿且方法非空时，向本模块 `harness/experience.md` 追加一行：

```text
- {case_id} class={failure_class} method={method} attempt={n} → passed
```

后续同 class 优先尝试已验证方法（先读本模块 experience.md，再读本 playbook）。

## FAN / OP 写卡快查（42355 本轮实锤）

权威细则：`_common/fan/rules/case-authoring.md` §3/§6/§8；`_common/operation/rules/data-schema.md` 垫牌禁止 + 生成禁止清单。此处只留修卡选招要点：

| 症状 | 优先方法 | 禁止 / 检查 |
| --- | --- | --- |
| JIGUIWEI / WUJI 类 `815`，旁家持一条×4 | `safe-pad` | 旁家废刻改 `1筒×4` 等非癞子面；禁癞子本张×3/×4 当垫 |
| 连明杠 / MING-2 中段 `815` 或 `no settlement` | `safe-pad` / `scenario-delta` | Action 每段触发弃牌齐；改完 KB 后必须重生 fixtures 再 rerun |
| 十三幺摸张无胡权且牌面/开关已齐 | `hu-prereq` → handoff | 勿改期望；属 SO 自摸胡张未并入 |
| draft 后 `settlement.md` 空 | `settlement-row` + C2 | 删脏 verified（及 scenario/settlement）后重 draft；勿空表进 fixtures |
| TailFlip 多段声明回放错牌 | handoff_program | 生成侧禁假定永远 `cards[0]`；服务端须从当前手牌选仍在 `mahs` 的声明张 |
