---
name: 2-design-arch
user-invocable: true
description: "2-design-arch：生成双端公共契约。闸门：phase 必须为 checked。"
---

> DSH：本技能可单独调用。技能包根是本文件向上两级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


## 调用

```text
2-design-arch --module <module> [--profile <profile>]
```

`--module` 缺省读 `change.yaml.game_info.game_id`。
`--profile` 缺省读 `change.yaml.project_profile`。

## 执行

0. 记开始时间：`Get-Date -Format "yyyy-MM-dd HH:mm:ss"`
1. 闸门：`py -3 <技能包根>/xc/tools/common/tool-common-check-phase.py checked`（非 0 则停在 2-arch，原样报告闸门输出。禁止重跑上一阶段，禁止修改前面流程已经落下的全部产物）
   （**阻断、不回退 phase**）：
2. 运行开始：`py -3 <技能包根>/xc/tools/common/tool-common-stage-run.py start --stage 2-arch --module-dir xtemp/<module>`；再 `py -3 <技能包根>/xc/tools/common/tool-common-code-ownership.py --module-dir xtemp/<module> --stage 2-arch`（生成动态代码归属/修复上限）；再 `py -3 <技能包根>/xc/tools/common/tool-common-run-manifest.py create --module-dir xtemp/<module> --stage 2-arch`；再读取 `skills/2-design-arch/design-arch-skill/SKILL.md` 并执行，透传参数。子技能都在本目录下，按文件路径读取。严格按 skill 步骤调用执行，直到成功
3. 收口：先跑 `py -3 <技能包根>/xc/tools/common/tool-common-phase-gate.py --module <module> --stage 2-arch --set-phase --clear-stale`。非 pass 不得 `stage-run mark`，不得结束阶段计时；只修 `runtime/phase_gate/2-arch.json` 里未通过的检查。`proto-stage-gate` 与 `define-gate` 只修对应报告，不重开分析分片。pass 之后才写运行记录 `py -3 <技能包根>/xc/tools/common/tool-common-stage-run.py mark --stage 2-arch --module-dir xtemp/<module>`，并打印一行 `⏱ 总耗时 <起 → 止>`。`summary` 前对 `2-arch/runtime/routes.yaml`、`2-arch/runtime/truth_index.yaml`、`2-arch/runtime/analysis/findings.json`、`2-arch/protocol/*.proto`、`hld_*.md` 逐项 `py -3 <技能包根>/xc/tools/common/tool-common-run-manifest.py link --module-dir xtemp/<module> --stage 2-arch --artifact <相对路径>`；最后 `py -3 <技能包根>/xc/tools/common/tool-common-run-manifest.py summary --module-dir xtemp/<module> --stage 2-arch`

## 约束

- 不改 1-spec 已落下的任何产物，包括阶段稿、runtime、json 和 md。不写单端业务实现（profile 明确允许的骨架/协议路径除外）
- 不硬编码 profile 章节；**禁止**把「从零写 `.proto` / 手搓空工程」留给 后续阶段
- 输入边界：各步只读本步 `references/yaml/*.yaml` 的 `input_files` + 本模块产物；不读客户端知识、兄弟玩法、历史产物
- 第 1 步只按该 skill 写出的命令执行。不要盘点技能目录，不要根据旧的失败记录判断缺文件
- 冲突登记：需求矛盾 / 跨端不一致记在本阶段分析结论里，状态用 blocked。不计 2-arch P0，但未裁定不得放行，`semantic_review` 未放行不得写 phase（收口阻断）。不另写开放项账给详设
- 完整性按本阶段范围判定；开放项只登记，不降级
