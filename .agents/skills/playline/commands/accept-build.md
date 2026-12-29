---
description: "accept-build：按 --lane 做验收验证。闸门：phase 软检查 source_landed。"
---

## 调用

```text
accept-build --module <module> [--profile <profile>] [--lane auto|server|client|both]
```

`--module` 缺省读 `run/change.yaml.game_info.game_id`。
`--profile` 缺省读 `run/change.yaml.project_profile`。
`--lane` 缺省 `auto`：按 `profile.common.lanes` 选择启用的端；两端启用时编排双端。显式选择被 profile 关闭的端则停止。

## 执行

1. 闸门：`py -3 <技能包根>/scripts/common/tool-common-check-phase.py source_landed`（软检查，非 0 仅警告、不阻断、不回退 phase）
2. 读取 `skills/accept-build/test-verify-skill/SKILL.md` 并执行，透传参数。子技能都在 `skills/accept-build/` 下，按文件路径读取。严格按 skill 步骤调用执行，直到成功
3. 全部通过后写 phase：写 `phase=build_accepted`

## 约束

- 不改 brief、contract、blueprint、land-source 已落下的任何产物；禁止反问，缺省直接跑
- 不硬编码 profile 章节；单 lane / `--cards` / `--no-phase` 不写 `build_accepted`
