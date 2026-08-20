# game-mahjong · task/scripts

本目录 = **麻将任务闸门**（会随玩法规则改）。归属边界见 `../rules/tpl-tk-rule-00-file-ownership.md` §1.1。

## 目录布局（按 lane 拆分）

| 位置 | 归属 | 脚本 |
| --- | --- | --- |
| `scripts/`（扁平） | 双端共用 | `tpl-tk-script-check-task-md.py`（`--lane` 参数化） |
| `scripts/server/` | 逻辑侧专用 | `tpl-tk-script-scaffold-task-server.py`、`tpl-tk-script-plan-parallel-waves.py`、`tpl-tk-script-merge-task-shards.py` |
| `scripts/client/` | 客户端专用（当前预留，无脚本） | — |

`tools/task/tool-tk-*.py` 通用 launcher 传 `--lane <lane>` 时先找 `scripts/<lane>/<脚本名>`，找不到才退回扁平 `scripts/<脚本名>`；`tool-tk-check-task-md.py` 不做 lane 子目录解析，始终读扁平路径。

## 脚本说明

- `tpl-tk-script-check-task-md.py`：由通用入口
  `py -3 .xflow/xc/tools/task/tool-tk-check-task-md.py`
  按 `--profile` / `change.yaml.project_profile` 加载。
  除弱模型细拆 / 焊装环 / SPEC 覆盖外，还拦：脚手架路径硬映射、**design FN 全覆盖**（`rules/01` §0.1b）、密集域 **P1 下限**（`rules/02` §1.1）、Step→Context depends。
  Context 发包选型见 `fw-mah-context-short` §7（原则；本闸门不点名拦具体 Send*）。
- `tpl-tk-script-scaffold-task-server.py`：任务骨架文案（阶段/卡片/完成标准）+ `game_<series>/<game>_server` 路径布局；系列猜不出时要求显式 `--series/--game`（无内嵌兜底）。
- `tpl-tk-script-plan-parallel-waves.py`：M-* 模块并行分片元数据（依赖拓扑/退化分片表）。
- `tpl-tk-script-merge-task-shards.py`：shard → FILL slot 映射表 + 阶段标题锚点。

以上均由 `tools/task/tool-tk-*.py`（通用 launcher）转发调用；`merge_task_shards`/`mark_phase`
经 `bundle.yaml.validation.tools` + `tool-common-bundle-gate-runner.py` 间接调用 `check-task-md`。

通用解析库在 `.xflow/xc/tools/common/`（`task_id_lib` / `lane_lib`）。
