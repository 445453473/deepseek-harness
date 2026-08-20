---
name: completeness-check
description: >
  Cross-cutting spec landing + implementation depth (no online ref). Lives under
  template/<profile>/common/, not a 0–6 stage. Independent of G1–G10. Use for
  completeness-check, 完整度分析, 需求完成度, 落点齐套. Mahjong-generic: does
  not hardcode a play. Does not treat landing 100% as implementation complete.
  Does not diff against production/reference code.
---

> DSH：本文件是编排正文，不是独立 skill。禁止再 `skill` 加载 OpenCode 旧名。由对应 `commands/*.md` 确认参数后 `read` 本文件。脚本 cwd = 本技能 `resourceBase.path`。派发用 DSH `subagent` / `subagent_fork`。

# completeness-check

横切分析：对照 `template/<profile>/common/completeness-check/rules/`，分开报**落点覆盖**、**实现深度**、**逻辑对齐**（本能力不做对照）。
**不是** 0～6 节点（放在 `common/`），**不改**现有闸门，**不对照线上代码**。Skill 只编排；麻将口径在 profile `rules/`。

## 1. 边界

**做**：调 `tool-common-completeness-run.py`；读报告；把落点覆盖、实现深度、设计缺口条数与未齐套 SPEC 摘要给用户。禁止把落点 100% 说成「实现完成」。

**不做**：改 G1–G10；写 `runtime/gates/`；改 `task_server.md` / `hld.md` / 源码；建 7/8；对照线上/参考仓库做函数 diff；调用玩法专用对照脚本；改 `change.yaml.phase`；把某一玩法路径写进脚本。

## 2. 调用

```text
completeness-check --module <module> [--series <series>] [--game <game>] [--code-root <path>] [--no-ai-report]
```

## 3. Workflow

1. 确认 `--module`。`--profile` 缺省读 `change.yaml.project_profile`。
2. 必读（窄读）：
   - `template/<profile>/common/completeness-check/rules/tpl-cc-rule-00-file-ownership.md`
   - `tpl-cc-rule-01-scoring.md`
   - `tpl-cc-rule-02-isolation.md`
3. 运行：
   `py -3 xc/tools/common/tool-common-completeness-run.py --module <module>`
4. 打开 `xtemp/<module>/runtime/completeness_check/report_ai.md`（设计缺口 + 落点未齐套）和 `report.md`（全量），返回**落点覆盖**、**实现深度**、缺口条数、未齐套前几条。不要只报一个综合分。
5. 独立命令默认不阻断。

## 4. 规范放哪

| 层 | 路径 |
| --- | --- |
| 一类规则（人读） | `template/<profile>/common/completeness-check/rules/tpl-cc-rule-*.md` |
| 探针 | `…/scripts/tpl-cc-script-run.py` + `tpl-cc-score.py` |
| 通用 launcher | `xc/tools/common/tool-common-completeness-run.py` |
| 入口 | `commands/completeness-check.md` |

新增「何谓齐套」→ 先改 `rules/`，再补脚本。禁止只改脚本。
