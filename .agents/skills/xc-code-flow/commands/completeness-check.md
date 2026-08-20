> DSH 适配：本文件是阶段入口，不是独立 skill。禁止再 `skill` 加载 OpenCode 旧名。
> 确认参数后 `read` 对应 `skills/<name>-skill/SKILL.md` 按编排执行。
> 所有 `pwsh` / `py -3` 的 cwd 必须是本技能的 `resourceBase.path`（`SKILL.md` 所在目录）。
> 脚本用 `xc/tools/...`。`xc/xtemp` / `xc/xcodeDev` / `xc/doc` / `xc/xref` 是逻辑名，实目录相对 `xc/workspace.root` 计算，技能里没有这些文件夹。先 `py -3 xc/tools/print_workspace.py` 看实路径。禁止用 Write 在技能目录下建 `doc` / `xtemp` / `xcodeDev` / `xref`。
> 派发子代理用 DSH 的 `subagent` / `subagent_fork`，把 `agents/<role>.md` 全文写入任务。

# completeness-check

> 横切能力，放在 **`common/`** 下，**不是**第 7/8 步。
> 麻将通用：`series`/`game` 运行时解析，不绑死某一玩法。无线上对照。
> 编排：`skills/completeness-check-skill/SKILL.md`
> 一类规则：`xc/knowledge/template/<profile>/common/completeness-check/rules/`
> 探针：同目录 `scripts/tpl-cc-script-run.py`（经 `tools/common/tool-common-completeness-run.py` 转发）

## 角色

检查「设计落点在不在」和「实现深不深」。与闸门、原则校验并行。**落点覆盖 100% 不等于实现完成。**

**不做**：不改 `gate-g*.py`、不写 `runtime/gates/`、不改正在写码的 `task_server.md` / 源码、不对线上仓库做 diff、不调用玩法专用对照脚本、不建 7/8 节点。

## 输入参数

```text
completeness-check --module <module> [--series <series>] [--game <game>] [--code-root <path>] [--no-ai-report]
```

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `--module` | 是 | `xc/xtemp/<module>/` |
| `--profile` | 否 | 缺省读 `change.yaml.project_profile` |
| `--series` / `--game` | 否 | 缺省从模块 `protocol/*_protocol.proto` 推断 |
| `--code-root` | 否 | 缺省读 bundle `scan.code_root` |
| `--no-ai-report` | 否 | 不写 `report_ai.md` |

## 执行

1. 读 `template/<profile>/common/completeness-check/bundle.yaml` 与 `rules/`（一类规范，禁止只跑脚本不读 rule）。
2. 跑
   `py -3 xc/tools/common/tool-common-completeness-run.py --module <module>`
3. 只把报告写到 `runtime/completeness_check/report.md`（人读）与 `report_ai.md`（AI 精简，只列未齐套）。
4. 把**落点覆盖**、**实现深度**、设计缺口条数与未齐套条数返回给用户。不要只报一个综合分。

## 输出

- `xc/xtemp/<module>/runtime/completeness_check/report.md`
- `xc/xtemp/<module>/runtime/completeness_check/report_ai.md`
- `xc/xtemp/<module>/runtime/completeness_check/score.yaml`
