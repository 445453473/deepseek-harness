<!--
@xc.asset id: tpl-dd-rule-00-file-ownership
@layer: tpl
@stage: dd
@profile: game-mahjong
@purpose: design-detail 目录文件命名与跨端修改边界（强制）
@consumers: design-detail-skill, bundle-orchestrator-skill
-->

# game-mahjong design-detail 文件归属与命名边界（强制）

> 单一事实源：本文件是 `design-detail/` 目录下"文件属于哪端 / 谁能改哪个文件"的唯一权威。
> `bundle.server.yaml` 与 `bundle.client.yaml` 都在各自的 `rules:` 中引用本文件，**不得**在其它文件重复定义或另立口径。

## 1. 命名与目录约定（强制）

`design-detail/` 下的 `rules/`、`extract-spec/`、`publish/`、`scripts/` 四个子目录混放两端资源，**目录 + 文件名双重区分**归属：

| 归属 | 目录要求 | 文件名要求 |
| --- | --- | --- |
| **逻辑侧独占** | 放对应子目录下的 `server/`（如 `rules/server/`） | 显式包含 `-server`（`scripts/` 例外见 §1.1，不加后缀） |
| **客户端独占** | 放对应子目录下的 `client/`（如 `rules/client/`） | 显式包含 `-client`（`scripts/` 例外见 §1.1，不加后缀） |
| **双端共用** | 留在子目录**根**（不进 `server/`/`client/`） | **不带** `-server`/`-client` 后缀 |

示例：

| 位置 | 归属 |
| --- | --- |
| `rules/tpl-dd-rule-00-file-ownership.md` | 双端共用 |
| `rules/server/tpl-dd-rule-01-server-overview.md`、`rules/server/tpl-dd-rule-01b-server-parallel-waves.md` | 逻辑侧独占 |
| `rules/client/tpl-dd-rule-02-client-overview.md` | 客户端独占 |
| `extract-spec/server/tpl-dd-xspec-01-server.md` | 逻辑侧独占 |
| `extract-spec/client/tpl-dd-xspec-02-client.md` | 客户端独占 |
| `publish/server/tpl-dd-pub-01-server.md`、`publish/server/tpl-dd-pub-server-module.md` | 逻辑侧独占 |
| `publish/client/tpl-dd-pub-02-client.md` | 客户端独占 |
| 顶层 `bundle.yaml`（`design-detail/` 根，不属于任何子目录） | 双端共用 |

**新增文件时（强制）**：先判断该文件只服务哪一端——只服务一端就必须放进对应子目录的 `server/`/`client/` 并带对应文件名后缀（`scripts/` 除外）；两端都要读才放子目录根、且不带后缀。**禁止**把只服务一端的文件留在子目录根、也**禁止**把共用文件塞进某个 lane 子目录。

### 1.1 `scripts/` 例外（目录区分，文件名不加后缀）

`scripts/` 下的 `tpl-dd-script-*.py` 命名受 `AGENTS.md §5.2` 的机器映射约束——`tools/design-detail/tool-dd-<name>.py` 与 `template/<profile>/design-detail/scripts/**/tpl-dd-script-<name>.py` 必须**去前缀后主体名一致**，不允许再插入 `-server`/`-client`。因此脚本的端归属**只体现在目录**，不体现在文件名（其余三个目录是"目录 + 文件名"双重区分，`scripts/` 只靠目录）：

| 位置 | 归属 |
| --- | --- |
| `scripts/`（扁平，直接在该目录下） | 双端共用 |
| `scripts/server/` | 逻辑侧专用 |
| `scripts/client/` | 客户端专用（当前预留，无脚本） |

当前状态：

| 脚本 | 路径 | 归属 |
| --- | --- | --- |
| `tpl-dd-script-check-design-md.py` | `scripts/` | 双端共用（`--lane` 参数化） |
| `tpl-dd-script-ensure-design-dirs.py` | `scripts/` | 双端共用 |
| `tpl-dd-script-plan-parallel-waves.py` | `scripts/server/` | 逻辑侧专用 |
| `tpl-dd-script-scaffold-l0-from-hld.py` | `scripts/server/` | 逻辑侧专用 |

**通用 launcher 解析顺序（`tools/design-detail/tool-dd-plan-parallel-waves.py` / `tool-dd-scaffold-l0-from-hld.py`）**：传 `--lane <lane>` 时先找 `scripts/<lane>/<脚本名>`，找不到才退回扁平 `scripts/<脚本名>`（向后兼容未拆分 lane 子目录的 profile）。`check-design-md` / `ensure-design-dirs` 是双端共用，其 launcher **不做** lane 子目录解析，始终读扁平路径。

**新增脚本时（强制）**：先判断该脚本只服务哪一端——只服务一端就必须放进对应 `scripts/<lane>/` 子目录；两端都要用才放扁平 `scripts/`。**禁止**把只服务一端的脚本留在扁平目录、也**禁止**把共用脚本塞进某个 lane 子目录。

## 2. 跨端修改边界（强制）

- 执行 `--lane server`（逻辑侧）的 Agent/会话，**只允许**改动：
  1. `rules/server/`、`extract-spec/server/`、`publish/server/` 下的文件（均带 `-server` 后缀）；
  2. `bundle.server.yaml`；
  3. `scripts/server/` 或 `scripts/`（标注为双端共用）中的脚本；
  4. 双端共用文件（如顶层 `bundle.yaml`、本文件），且仅限编排级字段（`lanes`/`validation`/`report_artifact`），**不得**塞入业务口径。
  - **禁止**修改 `rules/client/`、`extract-spec/client/`、`publish/client/`、`scripts/client/` 下任何文件或 `bundle.client.yaml`。
- 执行 `--lane client`（客户端）的 Agent/会话对称：只能改 `*/client/` 下的文件 + `bundle.client.yaml` + 共用文件的编排字段；**禁止**改 `*/server/` 下的文件或 `bundle.server.yaml`。
- `--lane both`：仍按各自文档的 `doc_id` 归属改各自的端侧文件；**不得**因为同一会话跑了两端就互相改写对方文件。

### 2.1 例外处理

若某次需求变化确实需要影响双端（例如契约字段改名），**正确路径**是回 `hld.md` / `3-design-arch` 调整契约，让两端各自重新消费，而不是在本端会话里直接改另一端的详细设计文件。若确有不可避免的跨端触达（如同步一句指针性文字），必须在返回结果中**显式声明**触达了哪个对端文件、为什么，不允许静默修改。

## 3. 与其它规则的关系

- 本文件只管"目录/文件名规范 + 谁能碰哪个文件"，不涉及业务口径；逻辑侧业务口径见 `rules/server/tpl-dd-rule-01-server-overview.md` + `rules/server/tpl-dd-rule-01b-server-parallel-waves.md`；客户端业务口径见 `rules/client/tpl-dd-rule-02-client-overview.md`。
- `design-detail-skill` 只在 SKILL.md 中做一句话指针，不复述本文件内容。
