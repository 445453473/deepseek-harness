---
name: test-design-skill
description: 编排设计面到 specified：1-source→…→7-check。不占序号。不写出稿/fixtures。硬规则见 references/rules.md。交付只依赖本包与 KB，不依赖外挂 skill。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# test-design-skill

**不进 `flow-test.yaml`。** 本卡是设计面规则 home 与步骤说明；并行执行入口是 `blueprint-skill` 的 `flow-test.yaml`（1→7 叶子）。禁止在 server/client 详设完成后再串行重跑本卡。

只编排、转发、判闸。阶段集合只读 `1-sources/ladder.yaml`。终态 **specified**（`plan_ready` + `spec_ready`）。runner=`main`。

硬规则唯一 home：`references/rules.md`（Agent↔脚本、匹配分流、质量推进、调度）。业务口径只读 KB / `features --doc`。本阶段停在 specified；造数由后续验证阶段执行。测试管线只落 `blueprint` 与验证阶段。

## 步骤与完成条件

| 步 | 技能 | runner | agent | 完成条件 |
| --- | --- | --- | --- | --- |
| — | test-design-skill（本卡） | main | — | 只调度与判闸；一轮只推进一步 |
| 1 | 1-test-source-skill | agent | `1-test-source-skill/agents/source-locker.md` | `1-sources` 已锁；ladder 非「本游已裁剪」误读 |
| 2 | 2-test-common-skill | agent | `2-test-common-skill/agents/common-builder.md` | `2-common` 三表可用 |
| 3 | 3-test-base-skill | agent | `3-test-base-skill/agents/req-classifier.md` | `req_ready`；fan-match 经 `--apply` |
| 4 | 4-test-case-skill | agent | `4-test-case-skill/agents/case-matcher.md` | `case_ready`；匹配类型正确 |
| 5 | 5-test-plan-skill | main | — | `plan_ready`；产出 `order`+`lanes.yaml`；不手改（主跑 CLI） |
| 6 | 6-test-stage-skill | agent | `6-test-stage-skill/agents/stage-specifier.md` | new 规格合格；exact 免用例业务节；只认 exact|new |
| 7 | 7-test-check-skill | main | — | 设计终态绿；主读 `next`/`schedule.wave_pool`（主跑 CLI） |

## 调度

主 Agent 填角色卡「标准 Prompt」占位后派 Task；`5-plan` / `7-check` 由主直接跑 `cli.py`。一轮只推进一个子技能。子 Agent 失败：同角色重派 1 次；仍不齐则停并报告；**未失败禁止主 Agent 代写**。禁止写死运行时 `subagent_type`。

`quality_exact_conflict` 红：本游戏库已有这句功能则改 exact 那张；还没有则 `new`。

## 分层（硬）

| 锁什么 | 谁写 |
| --- | --- |
| `1-sources/ladder.yaml` | 1-source |
| `3-req/*` | 3-base |
| `4-case/*` | 4-case |

## 匹配分流

真源 → `references/rules.md`「匹配分流」。造数执行序不在本阶段读取。

## 命令

```bash
py -3 <技能包根>/scripts/xc-test/cli.py sources --module <module>
py -3 <技能包根>/scripts/xc-test/cli.py cases scaffold --module <module> [--force]
py -3 <技能包根>/scripts/xc-test/cli.py check   --module <module>
py -3 <技能包根>/scripts/xc-test/cli.py draft   --module <module> [--stage <stage_id>]
py -3 <技能包根>/scripts/xc-test/cli.py draft   --module <module> --fill-defaults
```

节点图：`references/yaml/design.yaml`。

## 禁止

详见 `references/rules.md`「硬边界」。本编排额外：禁止设计面写 scenario/fixtures/执行结果；禁止 `git add/commit/push`；禁止打开外部方案 md 当本包规则。
