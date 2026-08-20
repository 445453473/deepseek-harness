<!--
@xc.asset id: tpl-tk-rule-00-file-ownership
@layer: tpl
@stage: tk
@profile: game-mahjong
@purpose: tpl-tk-rule-00-file-ownership
@consumers: design-detail-skill, task-skill, code-implement-skill
-->

# task/ 文件归属与目录约定（强制）

与 `design-detail/tpl-dd-rule-00-file-ownership.md` 同款规则，适配 `task/` 的 bundle 拆分形态。

## 1. 命名与目录约定（强制）

`task/` 下的 `rules/`、`extract-spec/`、`publish/`、`scripts/` 四个子目录混放两端资源，**目录 + 文件名双重区分**归属：

| 归属 | 目录要求 | 文件名要求 |
| --- | --- | --- |
| **逻辑侧独占** | 放对应子目录下的 `server/`（如 `rules/server/`） | 显式包含 `-server`（`scripts/` 例外见 §1.1，不加后缀） |
| **客户端独占** | 放对应子目录下的 `client/`（如 `rules/client/`） | 显式包含 `-client`（`scripts/` 例外见 §1.1，不加后缀） |
| **双端共用** | 留在子目录**根**（不进 `server/`/`client/`） | **不带** `-server`/`-client` 后缀 |

示例：

| 位置 | 归属 |
| --- | --- |
| `rules/tpl-tk-rule-00-file-ownership.md`、`rules/tpl-tk-rule-02-weak-model-split.md` | 双端共用 |
| `rules/server/tpl-tk-rule-01-server-hard-constraints.md` | 逻辑侧独占 |
| `rules/server/tpl-tk-rule-01b-server-parallel-waves.md` | 逻辑侧独占 |
| `rules/server/tpl-tk-rule-01c-server-proto.md` | 逻辑侧独占（§2 协议验收） |
| `rules/server/tpl-tk-rule-01d-server-acceptance.md` | 逻辑侧独占（§3–5.5 零件验收） |
| `rules/client/tpl-tk-rule-03-client-constraints.md` | 客户端独占 |
| `extract-spec/server/tpl-tk-xspec-01-server.md`、`publish/server/tpl-tk-pub-01-server.md` | 逻辑侧独占 |
| `extract-spec/client/tpl-tk-xspec-01-client.md`、`publish/client/tpl-tk-pub-01-client.md` | 客户端独占 |
| `extract-spec/tpl-tk-xspec-02-integration.md`、`publish/tpl-tk-pub-02-integration.md` | 跨端专属（`lane: both`），留根目录，见 §1.2 |
| `extract-spec/tpl-tk-xspec-01-task-index.md`、`publish/tpl-tk-pub-01-task-index.md` | 已废弃兼容壳（指针文件），留根目录 |
| 顶层 `bundle.yaml`（`task/` 根） | 双端共用（编排路由） |

**新增文件时（强制）**：先判断该文件只服务哪一端——只服务一端就必须放进对应子目录的 `server/`/`client/` 并带对应文件名后缀（`scripts/` 除外）；两端都要读才放子目录根、且不带后缀。**禁止**把只服务一端的文件留在子目录根、也**禁止**把共用文件塞进某个 lane 子目录。

### 1.1 `scripts/` 例外（目录区分，文件名不加后缀）

`scripts/` 下的 `tpl-tk-script-*.py` 命名受 `AGENTS.md §5.2` 的机器映射约束——`tools/task/tool-tk-<name>.py` 与 `template/<profile>/task/scripts/**/tpl-tk-script-<name>.py` 必须**去前缀后主体名一致**，不允许再插入 `-server`/`-client`。因此脚本的端归属**只体现在目录**，不体现在文件名：

| 位置 | 归属 |
| --- | --- |
| `scripts/`（扁平，直接在该目录下） | 双端共用 |
| `scripts/server/` | 逻辑侧专用 |
| `scripts/client/` | 客户端专用（当前预留，无脚本） |

当前状态：

| 脚本 | 路径 | 归属 |
| --- | --- | --- |
| `tpl-tk-script-check-task-md.py` | `scripts/` | 双端共用（`--lane` 参数化） |
| `tpl-tk-script-scaffold-task-server.py` | `scripts/server/` | 逻辑侧专用 |
| `tpl-tk-script-merge-task-shards.py` | `scripts/server/` | 逻辑侧专用 |
| `tpl-tk-script-plan-parallel-waves.py` | `scripts/server/` | 逻辑侧专用 |

**通用 launcher 解析顺序**（`tools/task/tool-tk-scaffold-task-server.py` / `tool-tk-merge-task-shards.py` / `tool-tk-plan-parallel-waves.py`）：传 `--lane <lane>` 时先找 `scripts/<lane>/<脚本名>`，找不到才退回扁平 `scripts/<脚本名>`（向后兼容）。`check-task-md` 是双端共用，其 launcher **不做** lane 子目录解析，始终读扁平路径。

**新增脚本时（强制）**：先判断该脚本只服务哪一端——只服务一端就必须放进对应 `scripts/<lane>/` 子目录；两端都要用才放扁平 `scripts/`。**禁止**把只服务一端的脚本留在扁平目录、也**禁止**把共用脚本塞进某个 lane 子目录。

### 1.2 `bundle.*.yaml` 拆分（与 design-detail 一致的 `bundle_file` 约定）

顶层 `bundle.yaml` **不含** `docs[]`，只保留 `lanes` / `validation` / `main_artifact` 等编排字段：

| 文件 | docs | 归属 |
| --- | --- | --- |
| `bundle.server.yaml` | `task-server`、`task-list`（兼容别名） | 逻辑侧独占 |
| `bundle.client.yaml` | `task-client` | 客户端独占 |
| `bundle.both.yaml` | `integration` | 跨端专属（`lane: both`，不归属任一单端，见 §2.1） |

`--lane both` 时按 `lanes.both.bundle_file` 声明顺序合并三个文件的 `docs`（`bundle-orchestrator-skill` Step 1 例外条款）。

## 2. 跨端修改边界（强制）

- 执行 `--lane server`（逻辑侧）的 Agent/会话，**只允许**改动：
  1. `rules/server/`、`extract-spec/server/`、`publish/server/` 下的文件（均带 `-server` 后缀）；
  2. `bundle.server.yaml`；
  3. `scripts/server/` 或 `scripts/`（标注为双端共用）中的脚本；
  4. 双端共用文件（如顶层 `bundle.yaml`、`rules/tpl-tk-rule-02-weak-model-split.md`、本文件），且仅限编排级字段（`lanes`/`validation`）或双端共识的通用规则，**不得**塞入单端业务口径。
  - **禁止**修改 `rules/client/`、`extract-spec/client/`、`publish/client/`、`scripts/client/` 下任何文件或 `bundle.client.yaml`。
- 执行 `--lane client`（客户端）的 Agent/会话对称：只能改 `*/client/` 下的文件 + `bundle.client.yaml` + 共用文件的编排字段；**禁止**改 `*/server/` 下的文件或 `bundle.server.yaml`。
- `--lane both`：仍按各自文档的 `doc_id` 归属改各自的端侧文件；`integration` 文档（`bundle.both.yaml` / `extract-spec/tpl-tk-xspec-02-integration.md` / `publish/tpl-tk-pub-02-integration.md`）可由 both 会话改动；**不得**因为同一会话跑了两端就互相改写对方文件。

### 2.1 例外处理

若某次需求变化确实需要影响双端（例如契约字段改名），**正确路径**是回 `hld.md` / `3-design-arch` 调整契约，让两端各自重新消费，而不是在本端会话里直接改另一端的详细任务文件。若确有不可避免的跨端触达（如同步一句指针性文字），必须在返回结果中**显式声明**触达了哪个对端文件、为什么，不允许静默修改。

## 3. 与其它规则的关系

- 本文件只管"目录/文件名规范 + 谁能碰哪个文件"，不涉及业务口径；逻辑侧业务口径见 `rules/server/tpl-tk-rule-01-server-hard-constraints.md`（总则）及 `tpl-tk-rule-01c-server-proto.md` / `tpl-tk-rule-01d-server-acceptance.md`；客户端业务口径见 `rules/client/tpl-tk-rule-03-client-constraints.md`；弱模型细拆（双端共用）见 `rules/tpl-tk-rule-02-weak-model-split.md`。
- `task-skill` 只在 SKILL.md 中做一句话指针，不复述本文件内容。
