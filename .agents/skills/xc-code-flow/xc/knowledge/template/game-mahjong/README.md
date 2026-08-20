# game-mahjong · 通用麻将游戏知识库

> **定位**：玄武麻将游戏领域的 **通用 profile 模板**。血战 / 血流 / 地方玩法等都以本目录为提取口径，差异只在 `--input` 需求文档。

## 覆盖阶段

| 阶段 | 路径 | 产物 | 备注 |
|---|---|---|---|
| 1-spec-clarify | `spec-clarify/` | `spec_*.md` / `spec_index.md` / 脑图 | 本清单外；提取类见下表 |
| 2-spec-check | `spec-check/` | `spec_check_report.md` | 本清单外 |
| **3-design-arch** | `design-arch/` | `runtime/delta_*.md` → proto + `hld.md` | 规则主题 ↔ delta 见 [rule-class-map](../../frameworks/server/game-mahjong/meta/fw-meta-rule-class-map.md) |
| **4-design-detail** | `design-detail/` | `design_server.md` + `design/server/M-*.md` | 默认 lane=server；**client 预留** |
| **5-task** | `task/` | `task_server.md`（及可选 client/integration） | 焊装 + 弱模型细拆 |
| **6-code-implement** | `code-implement/` | 短卡映射 / ID 登记 / gates | `domain_cards_map.yaml` → `base/mahs/fw-mah-*-short` |

硬约束（3～6）：[fw-meta-global-hard-constraints.md](../../frameworks/server/game-mahjong/meta/fw-meta-global-hard-constraints.md)
改动传播：[fw-meta-change-propagation.md](../../frameworks/server/game-mahjong/meta/fw-meta-change-propagation.md)

## 使用方式

```bash
1-spec-clarify \
  --profile game-mahjong \
  --input <workspace>/doc/<玩法规则目录> \
  --module <playKey>   # 小驼峰，如 xuezhanMahjong

2-spec-check --module <playKey>
3-design-arch --module <playKey>
4-design-detail --module <playKey> --lane server
5-task --module <playKey> --lane server
6-code-implement --module <playKey> --lane server
```

## 提取类（对齐需求文档分类 · 与 base/delta 同名链）

| 类 | 前缀 | 对齐需求文档 | base 分册 | design-arch delta |
|---|---|---|---|---|
| 原文切分 | `REQ-` | — | — | — |
| 配置 | `CFG-` | 横切 / 创房 | `base/fw-mah-config.md` | `delta-config` |
| 基础规则 | `BASE-` | 01-基础规则 | `base/fw-mah-rule.md` | `delta-rule`（spec 文件名仍为 `spec_basic.md`） |
| 游戏流程 | `FLOW-` | 02-游戏流程 | `base/fw-mah-flow.md` | `delta-flow` |
| 打牌操作 | `OP-` | 03-打牌操作 | `base/fw-mah-play.md` | `delta-play` |
| 番型 | `FAN-` | 04-番型 | `base/fw-mah-fan.md` | `delta-fan` |
| 胡牌类型 | `HU-` | 05-胡牌类型 | `base/fw-mah-hu.md` | `delta-hu` |
| 结算 | `SETTLE-` | 06-结算 | `base/fw-mah-settle.md` | `delta-settle` |

完整对照（含写码短卡）：[fw-meta-rule-class-map.md](../../frameworks/server/game-mahjong/meta/fw-meta-rule-class-map.md)。

**不包含**：准入、房间、奖励、埋点、UI（活动域分类，不用于通用麻将）。

## 维护约定

- 具体玩法规则正文放 `workspace.root` 下的 `doc/`；本目录只放提取/落盘口径。
- 与 `activity-go` 并列；代码环境用 `0-init-env --profile game-mahjong`。
- 写码短卡 id 一律 `fw-mah-<topic>-short`（详版 `fw-mah-*-full`；旧短名由 `knowledge_paths` 别名兼容）；改名须同步 `domain_cards_map.yaml`。
- 模板文档/脚本：`tpl-<stage>-…`；闸门：`gate-g*`；引擎：`tools/**/tool-*`。规范：[fw-meta-asset-naming.md](../../frameworks/server/game-mahjong/meta/fw-meta-asset-naming.md)。
- **client lane**：模板保留，写码 skill 未落地；勿删除预留，也勿假装端到端已通。
