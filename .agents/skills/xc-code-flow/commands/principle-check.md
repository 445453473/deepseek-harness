> DSH 适配：本文件是阶段入口，不是独立 skill。禁止再 `skill` 加载 OpenCode 旧名。
> 确认参数后 `read` 对应 `skills/<name>-skill/SKILL.md` 按编排执行。
> 所有 `pwsh` / `py -3` 的 cwd 必须是本技能的 `resourceBase.path`（`SKILL.md` 所在目录）。
> 脚本用 `xc/tools/...`。`xc/xtemp` / `xc/xcodeDev` / `xc/doc` / `xc/xref` 是逻辑名，实目录相对 `xc/workspace.root` 计算，技能里没有这些文件夹。先 `py -3 xc/tools/print_workspace.py` 看实路径。禁止用 Write 在技能目录下建 `doc` / `xtemp` / `xcodeDev` / `xref`。
> 派发子代理用 DSH 的 `subagent` / `subagent_fork`，把 `agents/<role>.md` 全文写入任务。

# principle-check

> 横切能力，放在 **`common/`** 下，**不是**第 7/8 步。
> **1–6 写 phase 前硬拦本阶段 P0**（`--block-on-p0 --expect-phase`）。独立命令默认仍不阻断。
> 编排：`skills/principle-check-skill/SKILL.md`
> 一类规则：`xc/knowledge/template/<profile>/common/principle-check/rules/`
> 探针：同目录 `scripts/tpl-pc-script-run.py`（经 `tools/common/tool-common-principle-run.py` 转发）

## 角色

检查「是否符合设计原则」。与现有闸门并行：闸门管落点/形态，本命令管原则合规。

**不做**：不改 `gate-g*.py`、不写 `runtime/gates/`、不改正在写码的 `task_server.md` / 源码、不建 7/8 节点、不补客户端生成规则。

## 输入参数

```text
principle-check --module <module> [--mode pipeline|artifact|all] [--block-on-p0] [--expect-phase <phase>]
```

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `--module` | 是 | `xc/xtemp/<module>/` |
| `--profile` | 否 | 缺省读 `change.yaml.project_profile` |
| `--mode` | 否 | 默认 `all` |
| `--block-on-p0` | 否 | 默认关；打开时 P0 才非 0 退出。1–6 阶段挂载时打开 |
| `--expect-phase` | 否 | 按即将写入的 phase 评产物（写 phase 前硬拦必须带） |

## 执行

1. 读 `template/<profile>/common/principle-check/bundle.yaml` 与 `rules/`（一类规范，禁止只跑脚本不读 rule）。
2. 跑
   `py -3 xc/tools/common/tool-common-principle-run.py --module <module> [--mode all]`
3. 只把报告写到 `runtime/principle_check/report.md`。
4. 把 P0/P1/P2 计数返回给用户。独立命令默认放行；1–6 阶段挂载见 `tpl-pc-rule-02`。

## 输出

- `xc/xtemp/<module>/runtime/principle_check/report.md`
- `xc/xtemp/<module>/runtime/principle_check/score.yaml`
