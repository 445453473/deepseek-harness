# xc tools

与 profile **无关** 的流水线引擎。玩法特判脚本在：

`knowledge/template/<profile>/<stage>/scripts/`（麻将已按 `tpl-*` / `gate-*` 命名）

命名规范见
`.xflow/xc/knowledge/frameworks/server/game-mahjong/meta/fw-meta-asset-naming.md`。

| 目录 | 规范名前缀 | 职责 |
| --- | --- | --- |
| `common/` | `tool-common-*` | `bootstrap` / `lane_lib` / `knowledge_paths` / `task_id_lib` / `scaffold_engine`（实现体 kebab；旧模块名为 import shim） |
| `design-arch/` | `tool-da-*` | ID 登记、proto validate/sync、scaffold 调度、hld 闸门、phase→architected |
| `design-detail/` | `tool-dd-*` | ensure_dirs / scaffold_l0 / plan_parallel_waves / check_design / phase→detailed |
| `task/` | `tool-tk-*` | 任务清单闸门、lane_status、清理、merge、phase→tasked |
| `code-implement/` | `tool-ci-*` | export 卡片、`check_gates` 调度（转发 profile `tpl-ci-script-run-gates.py`）、prepare_regen |
| 根目录 | `tool-common-change/check-phase*` | `change.yaml.phase` 写盘与预检 |

**兼容**：各目录仍保留旧文件名 CLI shim（如 `check_design_md.py` → `tool-dd-check-design-md.py`），新文档一律写 `tool-*`。

入口示例：

```bash
py -3 .xflow/xc/tools/tool-common-check-phase.py checked
py -3 .xflow/xc/tools/task/tool-tk-check-task-md.py --module-dir … --lane server
py -3 .xflow/xc/tools/code-implement/tool-ci-check-gates.py --task-card … --touched …
py -3 .xflow/xc/tools/design-arch/tool-da-ensure-id-registry.py --series hzmj --repo-root …
py -3 .xflow/xc/tools/design-detail/tool-dd-plan-parallel-waves.py --module-dir …
```
