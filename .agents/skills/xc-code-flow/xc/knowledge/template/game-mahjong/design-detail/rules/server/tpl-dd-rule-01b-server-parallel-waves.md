<!--
@xc.asset id: tpl-dd-rule-01b-server-parallel-waves
@layer: tpl
@stage: dd
@profile: game-mahjong
@purpose: 逻辑侧多 Agent 并行波次编排（从 design-detail-skill 迁出）
@consumers: design-detail-skill
-->

# game-mahjong 逻辑侧并行波次（server lane）

> 本文件是 **profile 专用编排细则**，为 **逻辑侧独占**（放在 `rules/server/`，文件名亦含 `-server`）。通用 skill 只识别 `bundle.server.yaml` 的 `lane_hooks`；波次表与人机分层以本文件 + `rules/server/tpl-dd-rule-01-server-overview.md` §15b 为准。
> 所有路径相对动态 `module_dir` = `.xflow/xc/xtemp/<module>/`（`<module>` 来自命令 `--module`）。
> 文件归属与"谁能改哪个文件"见 `rules/tpl-dd-rule-00-file-ownership.md`。

## 1. 前置工具

由 `bundle.server.yaml` → `lane_hooks.pre_tools` 触发：

```bash
py -3 .xflow/xc/tools/design-detail/tool-dd-plan-parallel-waves.py \
  --module-dir .xflow/xc/xtemp/<module> --lane server [--max-parallel 8]
# 退化旧串行：加 --serial
```

`--lane server` 决定通用 launcher 去 `scripts/server/tpl-dd-script-plan-parallel-waves.py` 找脚本（找不到才退回扁平 `scripts/`，见 `rules/tpl-dd-rule-00-file-ownership.md` §1.1）。

产出：

- `runtime/design/parallel_waves.yaml`（权威 plan；即 `lane_hooks.wave_plan`）
- `runtime/design/parallel_waves.md`（人读摘要）

无 plan 时先跑上述工具；脚本失败 → 按 `--serial` 退化并在报告中声明原因。

W0 内还应执行（可由 W0 unit 或 pre_tools 覆盖，以 plan 为准）：

- `tool-dd-ensure-design-dirs.py --module-dir …`
- `tool-dd-scaffold-l0-from-hld.py --module-dir …`
  → `runtime/scaffold/l0_from_hld.md` + `design/server/M-*` 空壳

## 2. 波次表

| 波 | 模式 | 内容 |
| --- | --- | --- |
| W0 | **serial** | tools 建目录/scaffold → `design_server.md` L0 → `M-flow` → `M-data-config` |
| W1.* | **parallel** | `M-context` / `M-algorithm` / `M-fantype` / 各 `M-step-*`（按 max-parallel 切子波） |
| W2 | parallel | `M-settle` + `code_tree` |
| W3 | serial | README 对齐 + `check_design_md`（主 Agent） |

**硬规则**：

1. 同波：每个 unit 各派 1 个 `general` Agent；**互不改对方 outputs**
2. 波间串行：上一波全返回后再开下一波；**跨波也不得改他波已宣告的 outputs**（`M-flow` 只属 W0；W3 只写 README + 跑闸门）
3. **禁止**无视波次对全部 `M-*` 同时开写或单 Agent 串写全部模块（除非用户显式 `--serial`）
4. 闸门失败 → **主 Agent 仲裁**（重跑 W0 或零件保持 ①），禁止 W3 回写 `M-flow` 交差
5. 每个 agent unit 的 `domain_cards` ≤2；prompt **禁止**粘贴 `rules`/`shared_rules`/`hld` 全文，只给路径 + focus + 收尾硬卡 + plan `closing_card` 原文。`must_read`（含 focus 点名的 `hld.md` 章节）**必须 Read**。
6. ②/③ FN 每条 ≥5 行编号实现步骤，否则 W3 `check_design_md` FAIL。SPEC 已声明的动作限制必须 ② Judge FN，① 内联 Judge 不算覆盖。
7. `closing_card`：`knowledge/frameworks/server/game-mahjong/base/mahs/fw-mah-dd-closing-short.md`（5～15 行、SPEC 已声明→② Judge；贴 prompt 最后）

## 3. 人机分层（与 §15b 一致）

每个 `design/server/M-*.md` 标题字面必须是：

- `## 0. 人读摘要` → `## 1. 清单` → `## 2. 函数蓝图`（有 FN 时）
- ①不开 FN；禁止第二份人读详设
- `design_server.md` = **纯模块索引**；scaffold 只读；任务排期不写本阶段文件

切片：人审优先各模块 §0 + 通则指定的关键图/示例；写码只加载目标 §1/§2 FN。
