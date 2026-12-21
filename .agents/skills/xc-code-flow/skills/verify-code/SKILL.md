---
name: verify-code
user-invocable: true
description: "verify-code：先部署 4-code-template 产物，再按 --lane 做验收验证。"
---

> DSH：本技能可单独调用。技能包根是本文件向上两级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


## 调用

```text
verify-code --module <module> [--profile <profile>] [--lane auto|server|client|both]
```

`--module` 缺省读 `change.yaml.game_info.game_id`。
`--profile` 缺省读 `change.yaml.project_profile`。
`--lane` 缺省 `auto`：按 `profile.common.lanes` 选择启用的端；两端启用时编排双端。显式选择被 profile 关闭的端则停止。

## 执行

1. 部署模板：`py -3 <技能包根>/xc/tools/test-verify/deploy_template.py`（将 4-code-template 覆盖到 server / client 目标目录）
2. 闸门：`py -3 <技能包根>/xc/tools/common/tool-common-check-phase.py implemented`（软检查，非 0 仅警告、不阻断、不回退 phase）
3. 调 `test-verify-skill`，透传参数。严格按 skill 步骤调用执行，直到成功
4. 全部通过后写 phase：写 `phase=verified`

## 约束

- 不改 1-spec、2-arch、3-design、4-code 已落下的任何产物；禁止反问，缺省直接跑
- 不硬编码 profile 章节；单 lane / `--cards` / `--no-phase` 不写 `verified`
