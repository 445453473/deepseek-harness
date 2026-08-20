# common/ — 横切能力（不是流程阶段）

本目录 **不是** `1-spec-clarify` … `6-code-implement` 的某一步。

阶段目录（`spec-clarify/`、`design-arch/`、`task/` …）只放该节点的 bundle / rules / 闸门。
跨阶段、可单独跑的能力放这里，避免被当成「第 7 个特殊阶段」。

当前：

| 子目录 | 作用 |
| --- | --- |
| `principle-check/` | 设计原则合规扫描（独立命令，不改 G1–G10） |
| `completeness-check/` | 落点覆盖 + 实现深度（设计缺口不进平均；不对照线上代码，不改 G1–G10） |

通用 launcher：

- `.xflow/xc/tools/common/tool-common-principle-run.py`
- `.xflow/xc/tools/common/tool-common-completeness-run.py`
