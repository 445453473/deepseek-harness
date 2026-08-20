<!--
@xc.asset id: tpl-ci-pack
@layer: tpl
@stage: ci
@profile: game-mahjong
@purpose: tpl-ci-pack
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# game-mahjong · code-implement 知识包

> 写码阶段的 **profile 映射 + 系列增量**。基类契约短卡在 frameworks，不在本目录重复正文。

## 真相源分层

| 层 | 路径 | 内容 |
| --- | --- | --- |
| **B. 基类短卡** | `.xflow/xc/knowledge/frameworks/server/game-mahjong/base/mahs/` | `fw-mah-*-short.md`（弱模型热路径 ≤2 张） |
| **C. 本目录** | `domain_cards_map.yaml`、`tpl-ci-weak-model-batches.md`、`../../series/server/` | goal→短卡映射、批次序、ID 段登记 |
| **编排** | `skills/code-implement-skill/SKILL.md` + `agents/xc_implementer.md` | 闸门在 tools + 本目录 `scripts/` |
| **引擎** | `.xflow/xc/tools/code-implement/` | `tool-ci-export-*` / `tool-ci-prepare-*` / `tool-ci-check-gates` / `tool-ci-mark-phase` |

验收写「符合 `fw-mah-proto-short` / `fw-mah-data-config-short` / …」；由 `domain_cards_map.yaml` 解析到 `base/mahs/<card_id>.md`。

## 本目录文件

| 文件 | 用途 |
| --- | --- |
| [../../bundle.yaml](../../bundle.yaml) | 路由（`lanes`/`inputs`/`runtime`/`parallel`/`validation`） |
| [../../bundle.server.yaml](../../bundle.server.yaml) | code_root / domain 路径（逻辑侧知识/闸门配置） |
| [domain_cards_map.yaml](domain_cards_map.yaml) | goal → ≤2 短卡 |
| [tpl-ci-weak-model-batches.md](tpl-ci-weak-model-batches.md) | 弱模型批次序 |
| [tpl-ci-blood-flow-vs-xz.md](tpl-ci-blood-flow-vs-xz.md) | 血流/血战差异（按需） |
| [../../series/server/id_registry.yaml](../../series/server/id_registry.yaml) | 系列 ID 段机读 |
| [../../series/server/tpl-ci-id-segments.md](../../series/server/tpl-ci-id-segments.md) | ID 段摘要 |

## 弱模型硬约定

见 frameworks [`base/README.md`](../../../../../frameworks/server/game-mahjong/base/README.md) 短卡索引；编排细则见 `skills/code-implement-skill/SKILL.md`。

> 相对路径：本文件在 `template/game-mahjong/code-implement/pack/server/`，frameworks 在 `knowledge/frameworks/...`。
