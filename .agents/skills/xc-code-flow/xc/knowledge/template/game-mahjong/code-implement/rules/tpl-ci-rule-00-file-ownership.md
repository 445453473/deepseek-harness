<!--
@xc.asset id: tpl-ci-rule-00-file-ownership
@layer: tpl
@stage: ci
@profile: game-mahjong
@purpose: tpl-ci-rule-00-file-ownership
@consumers: code-implement-skill
-->

# game-mahjong `code-implement/` 文件归属与命名规范（单一事实源）

与 `design-detail/tpl-dd-rule-00-file-ownership.md`、`task/tpl-tk-rule-00-file-ownership.md`
同一套原则：**先按用途归到一个具名子目录，再在该子目录内部按 `server/`/`client/` 拆
lane**——只服务一端的内容放对应 `<用途目录>/server/` 或 `<用途目录>/client/`；两端都用的
留该目录扁平根。**禁止**直接在 `code-implement/` 根下开裸的 `server/`/`client/` 文件夹
（那样会把"lane"误当成"用途"，与 `design-detail`/`task` 的既有约定不一致）。

## 1. 当前布局

| 位置 | 用途 | 归属 |
| --- | --- | --- |
| `bundle.yaml`（顶层，仅路由/编排字段） | 路由 | 双端共用 |
| `bundle.server.yaml` | 路由 | 逻辑侧独占 |
| `bundle.client.yaml`（占位，字段命名对齐 `bundle.server.yaml`） | 路由 | 客户端独占 |
| `scripts/`（扁平，`tpl-ci-script-export-task-cards.py`，已 `--lane` 参数化） | 闸门/导出脚本 | 双端共用 |
| `scripts/server/`（`gate-g1`…`gate-g10`、`tpl-ci-script-run-gates.py` 等） | 闸门/导出脚本 | 逻辑侧独占 |
| `scripts/client/`（预留，无脚本） | 闸门/导出脚本 | 客户端独占 |
| `series/server/`（`id_registry.yaml`、`tpl-ci-id-segments.md`） | 系列 ID 登记 | 逻辑侧独占 |
| `series/client/`（预留，无文件） | 系列 ID 登记 | 客户端独占 |
| `templates/server/task_card.yaml` | Task Card schema | 逻辑侧独占（含 `forbidden: src/mah_frame/**`、`domain_cards` 服务端默认值） |
| `templates/client/`（预留，无文件） | Task Card schema | 客户端独占 |
| `pack/server/`（`domain_cards_map.yaml`、`tpl-ci-pack.md`、`tpl-ci-blood-flow-vs-xz.md`、`tpl-ci-weak-model-batches.md`、`feature_coverage_map.example.yaml`） | 写码知识包 | 逻辑侧独占 |
| `pack/client/`（预留，无文件） | 写码知识包 | 客户端独占 |
| `rules/tpl-ci-rule-00-file-ownership.md`（本文件） | 归属规则 | 双端共用 |

新增文件时（强制）：先判断"这是哪个用途目录（`scripts`/`series`/`templates`/`pack`，
或新增一个用途目录）"，再判断只服务一端还是双端共用——只服务一端 → 放
`<用途目录>/<lane>/`；两端都用 → 留 `<用途目录>/` 根。**禁止**把只服务一端的文件留在
用途目录根、也**禁止**把共用文件塞进某个 lane 子目录、更**禁止**在 `code-implement/`
根下新开裸 `server/`/`client/`（历史上曾误开过一次，已改名为 `pack/server/`，见 2. 中的
教训记录，不要重蹈）。

## 2. 路径解析约定（避免硬编码路径失配）

`.xflow/xc/tools/common/tool-common-knowledge-paths.py` 提供的
`domain_cards_map_path()` / `blood_flow_card_path()`（均落 `pack/<lane>/`）、
`id_registry_path()`（落 `series/<lane>/`）、`task_card_template_path()`（落
`templates/<lane>/`）四个函数均为 **lane-aware**：先试 `<用途目录>/<lane>/<file>`
（默认 `lane=server`），找不到再退回扁平 `<用途目录>/<file>`——与 `scripts/` 那套
`tool-ci-check-gates.py` 的解析顺序完全一致。`bundle.server.yaml` 里的
`domain_cards_map` / `id_registry` / `code_implement_pack` / `rewrite.batches` 等字段
已显式指向 `pack/server/…` / `series/server/…`（Agent 读 bundle 时按字面路径走，不经过
上述 Python 函数）。

`tpl-ci-script-export-task-cards.py`（双端共用、`--lane` 参数化脚本）加载
`task_card.yaml` 模板与 `domain_cards_map.yaml` 时也走上述 lane-aware 解析：
`--lane server` → 优先 `templates/server/task_card.yaml` / `pack/server/domain_cards_map.yaml`；
`--lane client` → 优先对应 `client/` 版本（当前会退回扁平，因为客户端资源尚未落地）；
`--lane both` 时该脚本仍只加载一份模板供两端复用，按 `server` 探测。

新增/客户端落地时若要新增 `series/client/`、`templates/client/`、`pack/client/` 下的
文件，**不需要**改 `tool-common-knowledge-paths.py`——lane-aware 解析已经支持，落文件
即生效。

**教训记录（2026-08-12）**：曾先把知识文件直接挪进 `code-implement/server/`（裸 lane
目录，无用途名），与 `design-detail`/`task` 的"用途目录 + lane 子目录"约定不一致，后订正
为 `pack/server/`（`pack` 对应 `tpl-ci-pack.md` 自身"写码知识包"的定位）。新增用途目录时
请直接给一个描述用途的名字，不要用 `server`/`client` 本身当目录名。

## 3. 与其它规则的关系

- 本文件只管"目录/文件名规范 + 谁能碰哪个文件"，不涉及写码业务口径；业务口径见
  domain_cards（`frameworks/.../base/mahs/*-short.md`）与
  `frameworks/.../meta/fw-meta-rule-layering.md`。
- `code-implement-skill` 只在 SKILL.md 中做一句话指针，不复述本文件内容。
