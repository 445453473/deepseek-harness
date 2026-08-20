---
name: principle-check
description: >
  Cross-cutting design-principle check (pipeline + artifacts). Lives under
  template/<profile>/common/, not a 0–6 stage. Independent of G1–G10. Use for
  principle-check, 原则校验, 是否符合设计原则. Does not implement 7-test-verify
  or client codegen.
---

> DSH：本文件是编排正文，不是独立 skill。禁止再 `skill` 加载 OpenCode 旧名。由对应 `commands/*.md` 确认参数后 `read` 本文件。脚本 cwd = 本技能 `resourceBase.path`。派发用 DSH `subagent` / `subagent_fork`。

# principle-check

横切校验：对照 `template/<profile>/common/principle-check/rules/` 检查口径与产物是否符合设计原则。
**不是** 0～6 节点（放在 `common/`），**不改**现有闸门。Skill 只编排；麻将口径在 profile `rules/`。

## 1. 边界

**做**：调 `tool-common-principle-run.py`；读报告；把 P0/P1/P2 摘要给用户。

**不做**：改 G1–G10；写 `runtime/gates/`；改 `task_server.md` / `hld.md` / 源码；建 7/8；写客户端生成规则；改 `change.yaml.phase`。

## 2. 调用

```text
principle-check --module <module> [--mode pipeline|artifact|all] [--block-on-p0] [--expect-phase <phase>]
```

## 3. Workflow

1. 确认 `--module`。`--profile` 缺省读 `change.yaml.project_profile`。
2. 必读（窄读，禁止改成读整本设计 HTML）：
   - `template/<profile>/common/principle-check/rules/tpl-pc-rule-00-file-ownership.md`
   - `tpl-pc-rule-01-principles.md`
   - `tpl-pc-rule-02-isolation.md`（体积超限时再读 `tpl-pc-rule-05-hotpath-size.md`）
3. 运行：
   `py -3 xc/tools/common/tool-common-principle-run.py --module <module> [--mode …]`
4. 打开 `xtemp/<module>/runtime/principle_check/report.md`，返回计数与前几条 P0/P1。
5. 独立命令默认不阻断。`--block-on-p0` 且有 P0 时 exit ≠ 0。
6. **阶段硬挂**：`1-spec-clarify` … `6-code-implement` 在 **mark_phase 之前**跑
   `--mode all --block-on-p0 --expect-phase <即将写入的 phase>`。
   本阶段 P0 → 禁止写 phase。P1/P2 只汇报。不是第 7 步，不进 `flow.yaml`。

## 4. 规范放哪

| 层 | 路径 |
| --- | --- |
| 一类规则（人读） | `template/<profile>/common/principle-check/rules/tpl-pc-rule-*.md` |
| 探针 | `…/scripts/tpl-pc-script-run.py` |
| 通用 launcher | `xc/tools/common/tool-common-principle-run.py` |
| 入口 | `commands/principle-check.md` |

新增「何谓合理」→ 先改 `rules/`，再补探针。禁止只改脚本。
