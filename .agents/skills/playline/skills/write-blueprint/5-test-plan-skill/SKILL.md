---
name: 5-test-plan-skill
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 5-test-plan-skill

runner: `main`（编排主 Agent 直接跑 CLI；无子 Agent 角色卡）

规则索引：`../test-design-skill/references/rules.md`。并行线标准：模块 `5-plan/parallel-lane-design.md`（A′）；公共算法在 `ladder_list.derive_lanes`。

## 解决的问题

递进顺序被临场编排，主链与并列支被串成单线，跨类型依赖写在多处。

## 功能

```bash
py -3 <技能包根>/scripts/xc-test/cli.py check --module <module>
```

- 批次在前：`KB-*` 按类型注册序，批次内分组序由 CLI 定；批次无依赖。
- 再派生阶：集合 = 派生用例所在阶，按阶梯依赖拓扑排序；闭包内无派生用例的阶只作说明行；执行序外的必需依赖视为基座已覆盖，不阻挡（`order.yaml` 记 `covered_requires`，只 warn）。
- **并行线**：CLI 对执行序内非批次阶跑 `derive_lanes` → 写入 `lanes.yaml`；`lane_problems` 红则 `plan_ready` 失败。
- 顺序 / 依赖 / 并列组取 `ladder.yaml`；用例取 `4-case` 合并视图（`base-cases.md` + `derived-cases.md` → runtime index）；设计态取设计面 `check.json`；执行态取验证面 `state.json`。
- 禁用套在表尾，设计态 / 执行态写 `deferred`，不建阶段目录。
- **`order.md` 只给人读/展示**；验证面调度只认 `lanes.yaml` + 硬 `requires` → `check.schedule.wave_pool`，不按 order 序号串行扫表。
- **人读标准（`check` 渲染）**：标题 `# 执行序（… · 共 N 阶 / M 用例）`；**只列要跑的阶**（有用例或批次，且设计态不是「不做」「暂不排」）；大类/态用中文。机读全量仍在 `order.yaml`。

| 顺序 | 批次/阶段 | 类型 | 大类 | 小类 | 用例数 | 用例 | 锚点 | 依赖阶段 | 并列组 | 设计态 | 执行态 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |

## 产物

| 路径 | 写者 |
| --- | --- |
| `blueprint/test/5-plan/order.md` | CLI 渲染（只读 · 展示 · 可执行阶） |
| `blueprint/runtime/test/5-plan/order.yaml` | CLI（全量机读） |
| `blueprint/runtime/test/5-plan/lanes.yaml` | CLI（`derive_lanes`；禁手改） |
| `blueprint/runtime/test/5-plan/check.json` | CLI（`plan_ready`） |

## 禁止

- 禁止手写或手改 `order.md` / `lanes.yaml`；要改顺序或拆线只能改需求 / 用例或知识库阶梯清单（硬 `requires` / taxonomy）。
- 禁止把禁用阶写入执行序。
- 禁止在技能正文粘贴阶梯总表。
- 禁止把 `order.md` 序号当成验证面执行序。
