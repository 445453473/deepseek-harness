# tools/task

通用 CLI（规范名 `tool-tk-*`；旧文件名为 CLI shim）。麻将闸门实现在：

`knowledge/template/<profile>/task/scripts/`

| 入口 | 说明 |
| --- | --- |
| `tool-tk-scaffold-task-server.py` | 转发 profile `tpl-tk-script-scaffold-task-server.py`：生成 `runtime/scaffold/task_server.skeleton.md`；`--apply` 可落盘 `task_server.md` |
| `tool-tk-plan-parallel-waves.py` | 转发 profile `tpl-tk-script-plan-parallel-waves.py`：多 Agent 填卡波次 → `parallel_waves.yaml` |
| `tool-tk-merge-task-shards.py` | 转发 profile `tpl-tk-script-merge-task-shards.py`：把 `shards/*.md` 焊入 `task_server.md` |
| `tool-tk-check-task-md.py` | 转发 profile `tpl-tk-script-check-task-md.py` |
| `tool-tk-mark-lane-status.py` | `runtime/lane_status.yaml` + 索引壳 |
| `tool-tk-mark-phase.py` | `phase=tasked`；交付闸门经 `bundle.yaml.validation.tools`（`before_mark_tasked`）+ `tool-common-bundle-gate-runner.py` 驱动，不硬编码检查脚本路径 |
| `tool-tk-clean-task-artifacts.py` | 重跑清理 |
| `tool-tk-migrate-legacy-task-md.py` | 旧 `task.md` 迁移 |
