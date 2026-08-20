> DSH 适配：本文件是阶段入口，不是独立 skill。禁止再 `skill` 加载 OpenCode 旧名。
> 确认参数后 `read` 对应 `skills/<name>-skill/SKILL.md` 按编排执行。
> 所有 `pwsh` / `py -3` 的 cwd 必须是本技能的 `resourceBase.path`（`SKILL.md` 所在目录）。
> 脚本用 `xc/tools/...`。`xc/xtemp` / `xc/xcodeDev` / `xc/doc` / `xc/xref` 是逻辑名，实目录相对 `xc/workspace.root` 计算，技能里没有这些文件夹。先 `py -3 xc/tools/print_workspace.py` 看实路径。禁止用 Write 在技能目录下建 `doc` / `xtemp` / `xcodeDev` / `xref`。
> 派发子代理用 DSH 的 `subagent` / `subagent_fork`，prompt 注入 `agents/xc_tasker.md`。
> **禁止**注入 `agents/xc_architect.md`（那是 3-design-arch，不是拆任务角色）。

# 5-task

> 编排：`skills/task-skill/SKILL.md`
> 产物：`task_server.md` / `task_client.md` / `integration.md`（按 lane）

## 角色

消费 `4-design-detail` 的单端详细设计与 `hld`，拆解为**按端独立**的可执行任务，供 `6-code-implement --lane` 并行或单端写码。

## 输入参数

```text
5-task --module <module> [--profile <profile>] [--lane server|client|both] [--docs <doc_id,...>]
```

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `--module` | 是 | `xc/xtemp/<module>/` |
| `--profile` | 否 | 默认 `change.yaml.project_profile` |
| `--lane` | 否 | `server` / `client` / `both`（默认 **both**） |
| `--docs` | 否 | 覆盖 bundle 子集；缺省按 `bundle.lanes.<lane>.docs` |

## 执行

1. **闸门**：`py -3 xc/tools/tool-common-check-phase.py detailed`（非 0 退出）。
   随后过期 WARN（**不阻断、不回退 phase**）：
   `py -3 xc/tools/common/tool-common-check-artifact-freshness.py --module <module>`
2. 确认 module / profile / **lane**。
3. 确认 `skills/task-skill/SKILL.md` + `task/bundle.yaml` 存在。
4. 校验本 lane 输入：
   - server：`design_server.md` + `hld.md`（有 `design/server/M-*.md` 更佳）
   - client：`design_client.md` + `hld.md`
   - both：两端 design + hld
5. **按 `skills/task-skill/SKILL.md` 执行**（透传 `--lane`）：每个 shard 派 `xc_tasker`，prompt 注入 `agents/xc_tasker.md`（**禁止** `architect.md`）。**禁止**把 `rules`/`hld`/`design` 全文贴进子任务，只给路径 + `domain_cards`（≤2）+ 收尾硬卡 + `closing_card` 原文。`must_read` **必须 Read**；design 已标 ② 的 FN 禁止压成 ① 空卡。具体前置工具（骨架/并行波次等）与派发方式由该 lane 的
   `bundle.<lane>.yaml`（若声明 `lane_hooks`）决定——同 `4-design-detail`
   一套约定，细节见 `skills/task-skill/SKILL.md` §4.1 / §5.2 与该 profile `task/rules/`。
   - `both` → 各 lane 按自己的 `lane_hooks`（有则按波，无则按 `execution_plan`）独立生成，互不阻塞；主 Agent 再写 `integration.md`
   - 单端 → 只产对应清单；integration 可写「联调延后」
6. **内容闸门**：
   `py -3 xc/tools/task/tool-tk-check-task-md.py --module-dir xc/xtemp/<module> --lane <lane>`
   （引擎在 tools；profile 规则在 `template/<profile>/task/scripts/` + `rules/`）
   非 0 ⇒ **禁止手改交差**，按报错重拆清单再跑本步。
   关键硬拦：FN 全覆盖、弱模型 P1 下限、Step→Context depends、焊装环等。
7. **lane 状态 + 索引壳（必做）**：
   `py -3 xc/tools/task/tool-tk-mark-lane-status.py --module-dir … --lane <lane> --status tasked --write-index`
   **禁止** `--status completed`（非法；5-task 只能 `tasked`）。
8. **交付闸门**：
   `py -3 xc/tools/task/tool-tk-check-task-md.py --module-dir … --lane <lane> --require-delivery`
   非 0 ⇒ 缺 `task.md` / `lane_status≠tasked`，不得进下一步。
9. **原则校验（本阶段 P0 硬拦）**：写 phase **之前**跑
   `py -3 xc/tools/common/tool-common-principle-run.py --module <module> --mode all --block-on-p0 --expect-phase tasked`
   非 0 ⇒ 编号并集未 100% 或缺任务清单等 P0，**禁止** mark_phase。
10. **写 phase**：
   `py -3 xc/tools/task/tool-tk-mark-phase.py --path xc/xtemp/change.yaml --module <module> [--lane <lane>]`
   （默认内置再跑 `--require-delivery`；失败不写 `tasked`）
11. **重生成清理**（需要重跑 5-task 时）：
    `py -3 xc/tools/task/tool-tk-clean-task-artifacts.py --module-dir … --lane <lane> --reset-phase detailed`
    连同清 6 导出卡时加 `--purge-export`。

## 输出

- `task_server.md` / `task_client.md` / `integration.md`（按 lane）— **排期唯一权威**
- `task.md`：兼容索引壳（指向分端清单）
- `runtime/tasks/server/parallel_waves.*` + `shards/`（过程物）
- `runtime/lane_status.yaml`
- `phase = tasked`

## 约束

- 单端清单禁止跨端 `@` depends；联调只进 `integration.md` 的 `I*`。
- both 写码可并行；本节点只负责拆任务。
- 不回写 design / hld / spec。
- **弱模型默认**：Step 契约须 `depends`→Context；密集域 P1≥max(3, dense//8)；同 `.cpp` 勿拆爆；`design/server` 每个 FN 须挂任务卡（见 `task/rules/01` §0.1b / `02`）。
