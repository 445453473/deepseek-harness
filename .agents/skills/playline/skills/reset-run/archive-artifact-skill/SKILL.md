> DSH：本技能可单独调用。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。

﻿---
name: archive-artifact-skill
description: >
  独立归档 skill：把一轮 brief / contract / blueprint 的必留产物归档到 stable/（按系列 / 游戏分桶），
  不含代码、报告与过程中间件。不进 1～5 流程。触发：归档、存档、archive、归档产物、收档。
---

# archive-artifact-skill

独立 skill，**不进 1～5 流程**，也不写 phase。只把「读懂这份设计所必需的产物」从 `run/<module>/` 收进 `stable/`。

## 调用

```text
# 预检：只算不写（默认行为）
py -3 <技能包根>/skills/reset-run/archive-artifact-skill/scripts/tool-ar-archive-run.py --module <module>

# 正式归档：必须显式 --formal
py -3 <技能包根>/skills/reset-run/archive-artifact-skill/scripts/tool-ar-archive-run.py --module <module> --formal

# 覆盖已有归档
py -3 <技能包根>/skills/reset-run/archive-artifact-skill/scripts/tool-ar-archive-run.py --module <module> --formal --force
```

`--module` 缺省读 `run/change.yaml` 的 `game_id`。**默认不归档**：不带 `--formal` 只输出 `READY` 与清单统计，不写盘。归档目标已存在时必须 `--force`。

## 收什么

白名单：[`references/yaml/archive.yaml`](references/yaml/archive.yaml)。改归档范围只改这个文件。

```text
stable/
  series/<series>/                       # 系列级：只留 proto_baseline_waiver.yaml；基线每次现冻，不归档
  game/<series>/<game>/
    MANIFEST.yaml                        # 产物清单 + sha256 + code commit + 时间
    inputs/change.yaml                   # 本轮身份快照
    brief/  contract/  blueprint/          # 只含白名单文件
    variants/<module>/                   # run/change.yaml 带 delta_of 时才有
cache/capability/<series>/<game>/<commit12>.yaml   # 可再生缓存
```

不收：`land-source/` 全部、任何 `*_check.md` / `*_report.md` / `analysis/`、`unit_input(s)/`、`owned_ids_*`、`baseline_index.yaml`、`spec_ui.md`、`autogen_fgui/`。

## 规则

- **默认不归档**：不带 `--formal` 一律只预检（`READY`），不写任何文件。
- 记录 `run/change.yaml.phase` 到 MANIFEST，仅作信息，不作门禁。
- **只归档仓库内 `run/<module>`**：路径含 `_archive` / `-bak` / `bak-temp` / `playline-bak` / `backup` 的一律拒绝；仓库外 `archive_root` 备份不归档。
- 只认 `run/change.yaml` 的 `logic_series` / `game_id` / `delta_of`；缺 `logic_series` 即停。
- `MANIFEST.yaml` 记录 `formal: true`、`phase`、每个归档文件的 `path / sha256 / bytes` 与 `repo_commit`。
- 系列级只归档豁免清单。`proto_baseline.json` 不归档；`stable/series/<series>/` 里已有的这份在正式归档时删掉，不从 `run/stable` 再抄。
- 能力清单进 `cache/`（可再生），不进 `stable/`。
- 归档后不改、不删 `run`；需要清理由 `reset-run` 显式执行。

完成后打印：`✅ archive 已完成 dest=<path>`。
