# failure-classification（fix 侧 · **唯一真源**）

用例验证管线失败分类与分流以**本文为准**；`rules.md` / 各步 SKILL 只指针到此，禁止另写「改 SO / 改业务码」口径。

## 规则
- 五类唯一：`implementation_defect | case_defect | inherit_conflict | server_defect | unsupported`。
- 每条必须带 `case_id/class/evidence/action`；证据指向 `run-result.json` 或 `replay/` 的 raw。
- **`implementation_defect` 与 `server_defect` 都必须带 `defect_id`**（写入 diagnosis / record 的唯一缺陷号；禁止报告另起一个号）。
- 归因里的类名/符号必须与源码一致（完整符号，如 `CommonGameZhuangStep`），禁止截短。
- **分流（有问题必修；分类只分流不豁免）**：
  - 优先：日志 + replay → 先判是否 scenario/回放本身问题，再判程序/服务。
  - `case_defect` / `inherit_conflict` → **本管线自修**（改 scenario / 基座映射等）后重跑。
  - `implementation_defect` / `server_defect` → **波次环内不改源（≠不修）**；汇总 `program-defects.json` + 报告，阶标 `handed_off`。**同轮外环硬接必修**：主 Agent 立刻派 **`fixcode`**（对话修 bug，不在 wave_pool 内改 SO）→ `env` → `so-prep --rebuild` 覆盖 `2-so/` → 复用 fixtures 复验 → 再分类。禁止停在「已移交」。外环可多轮至全绿或残留清单收口。
  - `unsupported` → blocked / 队列；不改期望冒充绿。
  - **结算 skip（C7）**：已有胡且差异仅 `fan_ids`/`fan_points`/`point`/`score` → 本阶段 skip，不挡收敛；`no settlement` / 流程未完成 → 不 skip。
- `case_defect`：改 `3-data/.../scenario.md`[+`settlement.md`] 与阶 index（若登记错）。
- `inherit_conflict`：先按名和功能项重挂。本游戏库已有这句功能 → `kb_ref` 改指那张，`exact`。还没有 → `new`（可 `based_on`；只认 exact|new），通用基座卡不动，全绿后 promote `add`。功能本游不存在才 `excluded`。改 `base-cases.md` 或 `derived-cases.md`。
- 计 `fix_attempt`（用例自修）：仅 `case_defect`（`inherit_conflict` 不计次）。程序类**不计**本管线 fix 上限。
- 冲突以需求为准：实测与需求不符且用例符合需求 → `server_defect`，不是 `case_defect`。

## 违规处理
- 分类缺失或证据不足：不进入 rerun，`record --diagnosis` 拒收。
- 以 `implementation_defect` 之名改期望 / 改 fixture：回退并重分类，该轮结果作废。

## 例外
- 平台或环境崩溃：结果记 `blocked` 并写 `reason`，不分类、不计次。

## FAN 快查（case_defect / blocked）

- 业务改牌/开关：`_common/fan/rules/case-authoring.md` §7
- 重生编排 / blocked：`fan-regen-skill`
- 完整方法轮换（attempt 0–9）：`xc/tools/xc-test/scripts/test-harness/experience-playbook.md`

| log / 闸 | 优先动作 |
| --- | --- |
| encode 超张 | 减 BCD / 垫牌占用 |
| `815 rejected` 中途peng/win窗 | 换安全垫牌；样例类型名只用 2–8 数牌 |
| 摸win张仅 `power=4` | 固定wildcard神 + `手提开关键=2/4`；永久禁 → blocked |
| fixtures 缺win法行 | 补 settlement 对应win法行 |
| 成win但对拍类型分 | 断言跳过表字段；勿改 SO |

## 修复选招

选招与执行统一走 `core.pipeline.repair`（`plan_attempt` → `execute_attempt`；`METHODS` home 同文件）：

- 用例自修：playbook × `fix_attempt`；上限 **10** → `case_fix_cap`。
- 程序类：`handoff_program` + `suggested_methods`（本步不改源≠不修；移交外环 `fixcode` 同轮必修；修完后 `so-prep --rebuild` → `env` → 复用 fixtures 复验，报告引用）。
- 机械 method 由 `repair.execute_attempt` 调 `apply_method`。需要改场景的方法由本步子 Agent 改完再复核。`queue` 仍入报告队列。
- 经验优先：本模块 `harness/experience.md`。
