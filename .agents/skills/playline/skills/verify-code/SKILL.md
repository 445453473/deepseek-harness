---
name: verify-code
user-invocable: true
description: "verify-code：先部署 land-source-template 产物，再按 --lane 做验收验证。"
---

> DSH：本技能可单独调用。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把工作区联接目录、`.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


## 调用

```text
verify-code --module <module> [--profile <profile>] [--lane auto|server|client|both]
```

`--module` 缺省读 `run/change.yaml.game_info.game_id`。
`--profile` 缺省读 `run/change.yaml.project_profile`。
`--lane` 缺省 `auto`：按 `profile.common.lanes` 选择启用的端；两端启用时编排双端。显式选择被 profile 关闭的端则停止。

## 执行

1. 部署模板：`py -3 <技能包根>/scripts/test-verify/deploy_template.py`（将 land-source-template 覆盖到 server / client 目标目录）
2. 闸门：`py -3 <技能包根>/scripts/common/tool-common-check-phase.py source_landed`（软检查，非 0 仅警告、不阻断、不回退 phase）
3. 调 `test-verify-skill`，透传参数。严格按 skill 步骤调用执行，直到成功
4. 全部通过后写 phase：写 `phase=build_accepted`

## 约束

- 不改 brief、contract、blueprint、land-source 已落下的任何产物；禁止反问，缺省直接跑
- 不硬编码 profile 章节；单 lane / `--cards` / `--no-phase` 不写 `build_accepted`
