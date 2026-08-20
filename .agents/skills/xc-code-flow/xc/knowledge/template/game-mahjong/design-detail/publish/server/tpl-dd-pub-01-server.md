<!--
@xc.asset id: tpl-dd-pub-01-server
@layer: tpl
@stage: dd
@profile: game-mahjong
@purpose: tpl-dd-pub-01-server
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# {玩法名} 服务端详细设计（L0 模块索引）

> 契约事实源：`.xflow/xc/xtemp/<module>/hld.md`（**§4.1 消息冻结** + **§3.1 配置冻结** + §5 流程）+ `protocol/*.proto`。
> **本文件只做 L0 索引**：范围/依赖 + 契约指针 + `design/server/` 模块表 + 纠偏/blocked。
> **不是**第二份详细设计——禁止在本文件重抄消息全表、Config 全表、Step 全表、FN 步骤。
> - 冻结投影：`runtime/scaffold/l0_from_hld.md`（`scaffold_l0_from_hld.py`）
> - 函数蓝图：`design/server/M-*.md`（通则 §15b）
> - 环件/主流程/焊装清单：写在 `design/server/M-flow.md`（或各 `M-step-*.md`）
> - 任务拆分：留给 `5-task` → `task_server.md`（本文件不写 P0/Txxx 排期）
> 短卡只引用选型结论，**禁止**贴全文。

## 1. 范围与依赖

| 项 | 内容 |
| --- | --- |
| 玩法key | {playKey} |
| series / game | `{series}` / `{game}` |
| code_root | `.xflow/xc/xcodeDev/game-mahjong/server/Logic/mahjong_server` |
| 上游契约 | `hld.md`（§4.1 / §3.1 / §5） |
| 落盘协议 | `xtemp/<module>/protocol/*.proto` |
| 需求输入 | `spec_*.md` / `spec_index.md` |
| 冻结投影 | `runtime/scaffold/l0_from_hld.md` |
| L1 目录 | `design/server/`（见 §2） |
| 客户端预留 | `design/client/README.md` |
| 源码目录树 | `design/server/code_tree.md` |

## 2. 模块索引（`design/server/` · 强制）

> 函数正文只在下列文件；本表只做索引。模块模板：`publish/server/tpl-dd-pub-server-module.md`。

| ModuleId | 文件 | 主要 SPEC | 状态 | 备注 |
| --- | --- | --- | --- | --- |
| M-context | `design/server/M-context.md` | 发包 | 必填 | Send*/Fill*/Relink* |
| M-flow | `design/server/M-flow.md` | FLOW-* | 必填 | OnGameStart；**含环件/焊装/主流程 mermaid** |
| M-step-start | `design/server/M-step-start.md` | FLOW-* | 按需 | … |
| M-step-take | `design/server/M-step-take.md` | OP-* | 按需 | … |
| M-step-play | `design/server/M-step-fw-mah-play.md` | OP-* | 按需 | … |
| M-step-action | `design/server/M-step-action.md` | OP-* | 按需 | … |
| M-step-chow | `design/server/M-step-chow.md` | OP-* | 按需 | … |
| M-step-pung | `design/server/M-step-pung.md` | OP-* | 按需 | … |
| M-step-kong | `design/server/M-step-kong.md` | OP-* | 按需 | … |
| M-step-hu | `design/server/M-step-fw-mah-hu.md` | HU-* | 必填 | … |
| M-step-hu-choose | `design/server/M-step-hu-choose.md` | OP/HU | 按需 | … |
| M-step-result | `design/server/M-step-result.md` | SETTLE-* | 必填 | … |
| M-algorithm | `design/server/M-algorithm.md` | HU/FAN | 必填 | … |
| M-fantype | `design/server/M-fantype.md` | FAN-* | 必填 | … |
| M-data-config | `design/server/M-data-config.md` | CFG-* | 必填 | Data/Config 字段表在此，不在本文件 |
| M-settle | `design/server/M-settle.md` | SETTLE-* | 必填 | … |

**源码目录树**：见 [`design/server/code_tree.md`](design/server/code_tree.md)。
**人读入口**：[`design/server/README.md`](design/server/README.md)。

## 3. 契约与清单指针（禁止在本文件展开全表）

| 清单 | 事实源（只读） | 深化落点 |
| --- | --- | --- |
| 消息冻结（XYID/Msg） | hld §4.1 + `l0_from_hld.md` | `M-context` |
| 配置冻结（JSON key） | hld §3.1 + `l0_from_hld.md` | `M-data-config` / `M-flow` LoadBox* |
| 对局主流程 / mermaid | hld §5 | `M-flow` |
| Step 清单 / 焊装 CreateStep | — | `M-flow`（类名须与 CreateStep&lt;具体Step类&gt; 一致）+ 各 `M-step-*` |
| Context / Algorithm / Fan / Logic | — | 对应 `M-*.md` |
| 结算公式与数值例 | — | `M-settle` |

**总则**：①用父类 → ②继承重写 → ③最后自建。首款 ③在 `common_game`；server 默认 ①空 stub。

## 4. 纠偏要点（可选短表 · ≤10 行）

| 项 | 落点模块 | 一句话 |
| --- | --- | --- |
| （脚手架↔冻结偏差等） | `M-…` | … |

## 5. 风险与 blocked

| 项 | 说明 | 建议 |
| --- | --- | --- |
| hld 契约冲突 | 如 §5.1/§5.3 MsgEndGame 矛盾 | **回 3-design-arch**，禁在本文件猜语义；hld 已定时：`MsgEndGame`=当局尾包（非「仅大结算」） |
| … | … | … |

## 附录 · ①父类覆盖声明（无独立 FN 的硬前缀 SPEC）

> L0 **不要**用 `## 6.` / `## 7.` / `## 8.` 数字章号（易与 M-flow Step 全表/焊装切片冲突）。

| SPEC | 声明 |
| --- | --- |
| … | ①父类覆盖：… |
