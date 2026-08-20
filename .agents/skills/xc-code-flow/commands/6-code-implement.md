> DSH 适配：本文件是阶段入口，不是独立 skill。禁止再 `skill` 加载 OpenCode 旧名。
> 确认参数后 `read` 对应 `skills/<name>-skill/SKILL.md` 按编排执行。
> 所有 `pwsh` / `py -3` 的 cwd 必须是本技能的 `resourceBase.path`（`SKILL.md` 所在目录）。
> 脚本用 `xc/tools/...`。`xc/xtemp` / `xc/xcodeDev` / `xc/doc` / `xc/xref` 是逻辑名，实目录相对 `xc/workspace.root` 计算，技能里没有这些文件夹。先 `py -3 xc/tools/print_workspace.py` 看实路径。禁止用 Write 在技能目录下建 `doc` / `xtemp` / `xcodeDev` / `xref`。
> 派发子代理用 DSH 的 `subagent` / `subagent_fork`，把 `agents/xc_implementer.md` 全文写入任务。
> **禁止**注入 `agents/xc_architect.md`。

# 6-code-implement

> 编排：`skills/code-implement-skill/SKILL.md`（**仅服务端逻辑写码 + 校验**）
> 弱模型约束见 `agents/xc_implementer.md` 与 `xc/knowledge/template/<profile>/code-implement/`。
> 短卡 / 映射：`template/<profile>/code-implement/` + bundle 声明的 frameworks cards

## 角色

消费 `task_server.md`（或兼容旧 `task.md`），在逻辑服 `code_root` 写码并跑 Gate。
准确度靠 **domain_cards（≤2）+ 卡片可选 blueprint 摘录**，不靠把框架手册贴进命令正文。

## 输入参数

```text
6-code-implement --module <module> [--profile <profile>] [--lane server|client|both]
                 [--range <task_range>] [--rewrite] [--series <series>]
```

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `--module` | 是 | `xc/xtemp/<module>/` |
| `--profile` | 否 | 默认 `change.yaml.project_profile` |
| `--lane` | 否 | 默认 **server**。`client` 阻断；`both` 只跑 server |
| `--range` | 否 | 如 `T001-T008`；弱模型分批 |
| `--rewrite` | 否 | prepare_regen + 整文件重写 |
| `--series` | 否 | 系列短名；ID/协议预检用，**无默认写死** |

## 执行

1. **闸门**：`py -3 xc/tools/tool-common-check-phase.py tasked`。
   随后过期 WARN（**不阻断、不回退 phase**）：
   `py -3 xc/tools/common/tool-common-check-artifact-freshness.py --module <module>`
2. `--lane client` → 退出；`both` → 只跑 server 并说明。
3. 读 `code-implement/bundle.yaml` → `lanes.server`；校验任务文件。
4. **可选 lane 前置 hook**：若该 lane 的 `bundle.<lane>.yaml` 声明了 `lane_hooks.pre_tools` 则执行，
   未声明则跳过（本命令不重复列出具体工具）。`game-mahjong` 当前仅 server 声明——ID / 协议预检
   （作者态在 `3-design-arch`；本步只校验，缺则退回 design-arch）；细则见
   `skills/code-implement-skill/SKILL.md` Step 2b。
5. `--rewrite` → `prepare_regen.py --lane server --range …`
6. `export_task_cards.py --lane server --require-dispatch-ready`（自动挂 domain_cards）
6b. **并行波次**：
   `py -3 xc/tools/code-implement/tool-ci-plan-parallel-waves.py --module-dir … --lane server [--range …] [--max-parallel 8]`
   → `runtime/tasks/server/parallel_waves.yaml`（同波多 Agent；相邻阶段可同波；`--serial` / `--strict-layers` 可退化）
7. **按波派发（硬）**：每波在**同一条消息**并发派 N 个 `implementer`（禁止同波串派）；prompt 注入 `agents/xc_implementer.md` + **收尾硬卡贴最后** + bundle `closing_card` 原文；禁止把 `*-full`/整本 hld/design 贴进子任务。仅当本卡策略为 ②：必须写 override；① 卡保持空 stub。返回后**并行**跑各卡 `check_gates`（含 **G10**）→ 再进下一波；逻辑侧 `I*` 仍串行。
7b. **可选 lane 后置 hook**（逻辑生成完成后，含部分 `--range`）：若 `bundle.<lane>.yaml` 声明了
    `lane_hooks.post_tools` 则按顺序执行，失败即停。`game-mahjong` server 在此动态跑
    `py -3 xc/tools/code-implement/tool-ci-gen-proto.py --code-root <code_root>`
    （解析 `{code_root}/tool/gen_proto.bat`，禁止写死路径；找不到或失败必须贴出 ⛔ 报错并阻断）。
8. PASS 才勾选；更新 `lane_status.server`。
9. **原则校验（本阶段 P0 硬拦）**：全量收尾、写 `implemented` **之前**跑
   `py -3 xc/tools/common/tool-common-principle-run.py --module <module> --mode all --block-on-p0 --expect-phase implemented`
   非 0 ⇒ **禁止** mark_phase。分批中间态不跑本步。
10. 全量非部分 range → `tool-ci-mark-phase.py`（已自动接入 **G9** 终检 + **gen_proto** + **收尾编译**；
    gen_proto 解析 `{code_root}/tool/gen_proto.bat`，找不到或失败则拒绝写 `phase=implemented`；
    编译命令在 `bundle.<lane>.yaml compile_cmd`，有命令失败则拒绝写 `phase=implemented`；
    空则降级 WARN。非每卡 G3S）。

## 报告

`runtime/implement_report.md`：`## server`；有联调则 `## integration`。

## 约束

- 弱模型每批 ≤8 卡；同波并行默认 ≤8（`plan_parallel_waves --max-parallel`）；禁整本 design/hld；禁挂 `*-full.md` / 完整蓝本 `.cpp`。
- 多 Agent 仅允许 `parallel_waves` 同波内；优先级：软阶段层 → `depends` → path/双胞胎；同波必须并发派齐。
- 胖卡 `dispatch_ready=false` → 先 split 再 export。
- 蓝本只读 `runtime/tasks/**/*.bp.md` 摘录。
- 编排壳与短卡冲突 → **短卡优先**。
- 本命令当前只落地逻辑服。
