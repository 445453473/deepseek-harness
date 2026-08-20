# tools/design-detail

通用 CLI（规范名 `tool-dd-*`；旧文件名为 CLI shim）。玩法闸门实现在：

`knowledge/template/<profile>/design-detail/scripts/`

| 入口 | 说明 |
| --- | --- |
| `tool-dd-ensure-design-dirs.py` | 转发 profile `tpl-dd-script-ensure-design-dirs.py`：建 `design/server|client` + README/code_tree 骨架 |
| `tool-dd-scaffold-l0-from-hld.py` | 转发 profile `tpl-dd-script-scaffold-l0-from-hld.py`：自 hld 投影冻结表 → `runtime/scaffold/l0_from_hld.md`（供 L1 对照，**勿并入**索引型 `design_server.md`）；可补 `M-*.md` 空壳 |
| `tool-dd-plan-parallel-waves.py` | 转发 profile `tpl-dd-script-plan-parallel-waves.py`：多 Agent 波次 → `runtime/design/parallel_waves.yaml` |
| `tool-dd-check-design-md.py` | 转发 profile `tpl-dd-script-check-design-md.py`；`--lane server\|client\|both` |
| `tool-dd-mark-phase.py` | `phase=detailed`；写盘前经 `bundle.yaml.validation.tools`（`after_lane_docs`）+ `tool-common-bundle-gate-runner.py` 做兜底二次校验 |
| `templates/design-report.md` | 详细设计报告模板 |
