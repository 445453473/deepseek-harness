<!--
@xc.asset id: tpl-tk-rule-01b-server-parallel-waves
@layer: tpl
@stage: tk
@profile: game-mahjong
@purpose: 逻辑侧多 Agent 并行填卡波次编排（从 task-skill 迁出，对齐 design-detail 同款约定）
@consumers: task-skill
-->

# game-mahjong 逻辑侧并行填卡波次（server lane）

> 通用 `task-skill` 只识别 `bundle.server.yaml` 的 `lane_hooks`；波次表、固定骨架卡号、焊装/FN 覆盖细则以本文件 + `tpl-tk-rule-01-server-hard-constraints.md` + `tpl-tk-rule-01c-server-proto.md` + `tpl-tk-rule-01d-server-acceptance.md` 为准。
> 所有路径相对动态 `module_dir` = `.xflow/xc/xtemp/<module>/`（`<module>` 来自命令 `--module`）。
> 文件归属与"谁能改哪个文件"见 `rules/tpl-tk-rule-00-file-ownership.md`。

## 1. 前置工具

由 `bundle.server.yaml` → `lane_hooks.pre_tools` 依次触发（W0 骨架先行，再算波次）：

```bash
py -3 .xflow/xc/tools/task/tool-tk-scaffold-task-server.py \
  --module-dir .xflow/xc/xtemp/<module> --apply
py -3 .xflow/xc/tools/task/tool-tk-plan-parallel-waves.py \
  --module-dir .xflow/xc/xtemp/<module> --lane server [--max-parallel 8]
# 退化旧串行：加 --serial
```

产出：

- `task_server.md` 固定阶段骨架（`scaffold_task_server --apply`）：**禁止**改 `T000–T002` / `T010–T012` / `T020` 的 `depends` 方向，Agent 只填 `AGENT` 区块
- `runtime/tasks/server/parallel_waves.yaml`（权威 plan；即 `lane_hooks.wave_plan`）
- `runtime/tasks/server/parallel_waves.md`（人读摘要）

无 plan 时先跑上述工具；脚本失败 → 按 `--serial` 退化并在报告中声明原因。

## 2. 波次表

| 波 | 模式 | 内容 |
| --- | --- | --- |
| W0 | serial | `scaffold_task_server --apply` 落固定骨架 |
| W1.* | **parallel** | 有 `design/server/M-*.md` 时按 **M-模块** 分片（`shards/M-context.md`…）；否则退回 `P0-b`…阶段分片（按 `max-parallel` 切子波） |
| W2 | serial | `merge_task_shards.py --ensure-markers` 焊入 FILL → 主 Agent 补焊装/收尾 → 确认 **design FN 全覆盖** → 闸门（超长拆卡，禁止删 shard 标识凑 180） |

```bash
# W1：子 Agent 只写 runtime/tasks/server/shards/<shard>.md（禁止并行直改 task_server.md）
# W2 合并（骨架须含 BEGIN/END FILL；旧清单可加 --ensure-markers）
py -3 .xflow/xc/tools/task/tool-tk-merge-task-shards.py \
  --module-dir .xflow/xc/xtemp/<module> --ensure-markers [--check]
```

**硬规则**：

1. 同波：每个 shard/unit 各派 1 个 `general` Agent；**互不改对方 outputs**
2. 波间串行：上一波全返回后再开下一波
3. 并行 Agent **禁止**直接改 `task_server.md`（防冲突）；合并走 `merge_task_shards.py`，禁止手糊整文件
4. 每个 shard 的 `design_anchors` 内 **全部 `FN-*` 须挂到本 shard 产出卡**（闸门 `check_fn_coverage`）
5. **禁止**无视波次对全部零件同时开写或单 Agent 串写全部 Step（除非用户显式 `--serial`）
6. **W2 保真（闸门硬拦）**：合并后同 tid（或同 path 兄弟卡）必须保留 shard 完成标准中的 `Msg*`/`Send*`/`Set*`/`k*` 标识。超 180 **拆卡**带走标识；**禁止**删字段凑过闸（`check_shard_acceptance_tokens` / rules/02 §1）
7. 每个 shard 的 `domain_cards` ≤2；prompt **禁止**粘贴 `rules`/`hld`/`design` 全文，只给路径 + focus + 收尾硬卡 + plan `closing_card` 原文。`must_read` / design 锚点 **必须 Read**。
8. 胡分片完成标准必须含 **TestHu 发权**（落地才是 CheckHu）。design 已标 ② 的 FN 禁止压成 ① 空卡。
9. `closing_card`：`knowledge/frameworks/server/game-mahjong/base/mahs/fw-mah-tk-closing-short.md`（≤5/≤180、Msg*/Send*、T020、② 不得压 ①）

## 3. lane=both 时与 client 的并行关系

`--lane both` 时，client 端清单生成可与本 lane 的 **W1** 同轮并行（另派 1 Agent → `task_client.md`）；跨端整合固定由主 Agent 收尾 `integration.md`（见 `bundle.both.yaml` 的 `integration` doc，`depends_on: [task-server, task-client]`）。**禁止**单端清单 `depends` 带另一端 `@tag`。

## 4. 生成期降 Token

```text
✅ 先跑 scaffold_task_server（固定阶段+depends）再填 AGENT 区块
✅ 本端 design 按 shard：只读本 M-*.md + spec_index + 1～2 份 spec
✅ 本 shard `domain_cards` ≤2（路径注入，禁止全文粘贴 rules）
✅ hld 只抽协议/错误码/字段表
❌ 整本对端 design / 全手册反复进上下文
❌ 让模型从零重打 T000–T020 固定卡
❌ 单 Agent 串写全部 Step（须按 parallel_waves 分片）
```
