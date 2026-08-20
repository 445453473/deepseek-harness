<!--
@xc.asset id: fw-mah-spec-index
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: spec index
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 麻将对局服务端框架索引（game-mahjong）

> `mah_frame` + `game_simple` 基线知识入口。只描述框架事实，不含各流程阶段写法。
> **弱模型**：按任务主题只开 1～2 份分册 + 必要时 [base/fw-mah-class-map.md](base/fw-mah-class-map.md)；禁止通读 `mah_frame/**`。
> 总则：①用父类 → ②继承重写 → ③最后自建。

## 1. 分类基线（`base/`）

详见 [base/README.md](base/README.md)（含主题分册 + **`base/mahs/` 写码短卡**分类、用途与调用方）。

| 主题 | 手册 |
| --- | --- |
| 父类 / 模块地图 | [base/fw-mah-class-map.md](base/fw-mah-class-map.md) |
| 创房配置 | [base/fw-mah-config.md](base/fw-mah-config.md) |
| 基础规则 | [base/fw-mah-rule.md](base/fw-mah-rule.md) |
| 游戏流程 | [base/fw-mah-flow.md](base/fw-mah-flow.md) |
| 打牌行为 | [base/fw-mah-play.md](base/fw-mah-play.md) |
| 番型 | [base/fw-mah-fan.md](base/fw-mah-fan.md) |
| 胡牌类型 | [base/fw-mah-hu.md](base/fw-mah-hu.md) |
| 结算 | [base/fw-mah-settle.md](base/fw-mah-settle.md) |
| 协议 | [base/fw-mah-protocol.md](base/fw-mah-protocol.md) · [base/fw-mah-protocol-lml.md](base/fw-mah-protocol-lml.md) |
| 写码短卡（弱模型热路径） | [base/mahs/](base/mahs/)（原 `cards/`，已改名避免与牌类混淆） |

## 2. 元信息（`meta/`）

| 主题 | 手册 |
| --- | --- |
| 实现分层（不可改 / 拷贝源） | [meta/fw-meta-impl-baseline.md](meta/fw-meta-impl-baseline.md) |
| 错误码 / ActionFlag | [meta/fw-meta-error-code.md](meta/fw-meta-error-code.md) |
| 服务边界 | [meta/fw-meta-service-boundary.md](meta/fw-meta-service-boundary.md) |
| 规则分类对照（BASE/FLOW/…↔delta↔短卡） | [meta/fw-meta-rule-class-map.md](meta/fw-meta-rule-class-map.md) |
| 硬约束速查（3～6） | [meta/fw-meta-global-hard-constraints.md](meta/fw-meta-global-hard-constraints.md) |
| 改动传播清单（3～6） | [meta/fw-meta-change-propagation.md](meta/fw-meta-change-propagation.md) |

## 3. 设计阶段怎么挂

| 阶段 | 建议挂载 |
| --- | --- |
| design-arch 各类 delta | 对应 `base/<主题>.md` + `meta/fw-meta-impl-baseline.md` + [rule-class-map](meta/fw-meta-rule-class-map.md) |
| design-arch 协议合并 | `fw-mah-protocol.md` + `fw-mah-protocol-lml.md` + `fw-meta-error-code.md` + `mahs/proto-short` + `mahs/mid-state-short` |
| design-detail 服务端 | 本索引 + `class-map` + `protocol*` + `meta/*` + bundle 所列 `mahs/*-short`（见 template bundle） |
| 5-task | design 锚点；验收写短卡 **id**（`*-short`） |
| 6-code-implement | `domain_cards_map.yaml` → `mahs/<id>-short.md`（每卡 ≤2，**HC-I2**）；编排见 `code-implement-skill` |

## 4. 旧路径

`modules/*` **已废弃**（目录不存在）。请改用 `base/` / `meta/`。
定点查源白名单见 [base/fw-mah-class-map.md](base/fw-mah-class-map.md) §6。
