# tools/code-implement

通用 CLI（规范名 `tool-ci-*`；旧文件名为 CLI shim）。玩法 G* / `tpl-ci-script-run-gates` 在：

`knowledge/template/<profile>/code-implement/scripts/`

| 入口 | 说明 |
| --- | --- |
| `tool-ci-export-task-cards.py` | 转发 profile `tpl-ci-script-export-task-cards.py`（导出 Task Card + domain_cards；蓝本策略/forbidden 默认清单/ctx.md 文案均在 profile 侧） |
| `tool-ci-prepare-regen.py` | rewrite 准备 |
| `tool-ci-plan-parallel-waves.py` | 并行波次 → `parallel_waves.yaml` |
| `tool-ci-backup-codegen-artifacts.py` | 备份 → `runtime/backup/code-<series>-*` |
| `tool-ci-check-gates.py` | 转发 profile `tpl-ci-script-run-gates.py`（每卡 G1–G8/G10；需 `--task-card`/`--touched`） |
| `tool-ci-check-final-coverage.py` | 转发 profile `gate-g9-final-feature-coverage.py`（**G9 终检**，独立 CLI，不走每卡编排器） |
| `tool-ci-check-compile.py` | 收尾编译（lane 级一次；`--compile-cmd` 来自 `bundle.<lane>.yaml`，空则降级；非每卡 G3S） |
| `tool-ci-gen-proto.py` | 逻辑生成后按 `{code_root}/tool/gen_proto.bat` 动态编 pb；找不到脚本或非 0 退出硬拦 |
| `tool-ci-check-unit-smoke.py` | 冒烟 |
| `tool-ci-mark-phase.py` | `phase=implemented`；写盘前经 `tools/common/tool-common-bundle-gate-runner.py` 自动跑 `code-implement/bundle.yaml.validation.tools`（`when: before_mark_implemented` → G9 终检 + gen_proto + 收尾编译），非 0 拒绝写 phase（`--skip-final-coverage` 可跳过，仅用于分批中间态） |

卡片模板已迁到 `knowledge/template/<profile>/code-implement/templates/server/task_card.yaml`（原 `tools/code-implement/templates/task_card.yaml` 含 `mah_frame`/`domain_cards` 默认值，属于专用层数据，已随 export_task_cards 一并搬迁；lane-aware 解析见 `knowledge_paths.task_card_template_path()`）。

**重生前**：先 `tool-ci-backup-codegen-artifacts.py`（勿手改 xtemp/code 交差）。
错误录：**`xtemp/<module>/_meta/codegen_error_log.md`**（按模块；gitignore；**不在 runtime/**）。默认只追加，`--reset-log` 才清空。只给人优化 skill/短卡用，**不进写码 must_read**。

**mark_phase 统一规则**（AGENTS.md §3.8）：`tool-ci-mark-phase.py` 不硬编码具体检查脚本路径或默认
code_root，闸门声明只在 `knowledge/template/<profile>/code-implement/bundle.yaml.validation.tools` 里配置。
