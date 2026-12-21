---
name: review-svr
description: >
  服务端复盘统一入口，三种模式：analyze 调流程内检查、compare 对本轮产物与上一轮备份做差异、fix 不改盘。
  默认只分析不改盘。触发：review-svr、analyze-svr、compare-svr、服务端分析、服务端比对、
  分析服务端概要 / 详设 / 代码、对照详设看服务端代码、服务端对照上一轮、review/analyze_svr、review/compare_svr。
  不用于客户端。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# review-svr

服务端横切，**不进 1～5 阶段链**。三种模式，默认 `analyze`。

| 模式 | 做什么 | 数据源 |
| --- | --- | --- |
| `analyze` | 按 lane 调流程内既有检查 | 本轮 `xtemp/<module>/` |
| `compare` | 与上一轮备份做差异 | 仓库外 `archive.root` |
| `fix` | 不在本技能改代码。对话修 bug 走 `fixcode` 这一个入口 | 不在这里改盘 |

## 调用

```text
review-svr analyze --lane arch|design|code [--module <module>]
review-svr compare [--stage <stage>] [--module <module>]
review-svr fix --lane arch|design|code [--module <module>]
```

`--module` / `profile` / `code_root` 缺省读 `xc_spce_info.json`，禁止反问已能量。

## analyze

按 lane 映射到流程内已存在的 skill，结果以对方报告为准，**不重写判据**：

| lane | 点名 | 调用 |
| --- | --- | --- |
| arch | 概要 / hld / 2-arch / 架构 | `2-arch/5-design-arch-gate-skill`（真值索引与语义分析） |
| design | 详设 / dd / 3-design | `3-design/server/6-design-detail-check-skill`（结构 + 交卷闸门） |
| code | 代码 / 写码 / 4-code / 编译 | `4-code/server/6-code-analyze-compile-skill` + `7-code-coverage-skill` |

未点名：磁盘已有的档各跑一遍；缺档跳过。汇总每 lane 一段「结论 / 不合格项 / 怎么改」，对用户只打中文。

## compare

对照上一轮 `clean --backup` 备份，只报差异：缺文件、结构变、内容变。

- `archive_root` 优先读 `profiles/<profile>/profile.yaml`（按游戏分目录），兜底 `clean-artifact-skill/references/yaml/stages.yaml`；禁止读当前仓库。
- 备份路径：`<archive_root>/<module>/<stage>[/<type 或 lane>]/<YYYYMMDD-HHMMSS>/`，缺省取该 stage 最新 stamp。
- 口径：[`references/compare-rules.md`](references/compare-rules.md)。

```text
py -3 <技能包根>/skills/xc-flow/review-svr/scripts/tool-ac-svr-compare-artifacts.py --module <module>
```

完成后给出备份路径。禁止把备份当生成 input / 冻结源。

## fix

用户在对话里要修 bug 时，本技能不改盘。对话修 bug 走 `fixcode`。xc-flow 第 1～4 阶段和第 5 步**波次环内部**不调用 `fixcode`。第 5 步**外环**（内环 handoff 同轮硬接）程序缺陷必修走 `fixcode`。

完成后打印 `✅ review-svr <模式> 已完成`。

## 禁止

- `analyze` 禁读 `archive.root`、禁做备份差；`compare` 禁读当前仓库当备份。
- 禁止自带/复制检查规则；判据只在被调用的 skill、知识库与 `compare-rules.md`。
- 禁止改需求原文 / 框架层 / 他系列。
- 用户未主动要求 → 禁止改任何产物。
