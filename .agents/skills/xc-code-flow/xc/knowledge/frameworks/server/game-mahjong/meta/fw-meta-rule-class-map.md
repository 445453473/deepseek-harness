<!--
@xc.asset id: fw-meta-rule-class-map
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: rule class map
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 麻将规则分类对照表（3～6 单一口径）

> **用途**：把「需求类前缀 / spec 文件 / base 主题分册 / design-arch delta / 写码短卡」收成一张表，避免同义多名。
> **改分类名或增删主题时**：同步本表 + `template/game-mahjong/README.md` 提取类 + `design-arch/bundle.yaml` delta docs + `base/README.md`。

## 1. 规则主题主链（人读 / 设计）

| 需求类前缀 | spec 产物 | base 主题分册 | design-arch delta | 典型写码短卡（≤2） |
| --- | --- | --- | --- | --- |
| `CFG-` | `spec_config.md` | [base/fw-mah-config.md](../base/fw-mah-config.md) | `delta-config` → `runtime/delta_config.md` | `fw-mah-data-config-short` |
| `BASE-` | `spec_basic.md` | [base/fw-mah-rule.md](../base/fw-mah-rule.md) | `delta-rule` → `runtime/delta_rule.md` | `fw-mah-tile-encode-short` / `fw-mah-logic-short` |
| `FLOW-` | `spec_flow.md` | [base/fw-mah-flow.md](../base/fw-mah-flow.md) | `delta-flow` → `runtime/delta_flow.md` | `fw-mah-step-types-short` / `fw-mah-logic-short` |
| `OP-` | `spec_play.md` | [base/fw-mah-play.md](../base/fw-mah-play.md) | `delta-play` → `runtime/delta_play.md` | `fw-mah-step-types-short` / `fw-mah-step-no-send-short` |
| `FAN-` | `spec_fan.md` | [base/fw-mah-fan.md](../base/fw-mah-fan.md) | `delta-fan` → `runtime/delta_fan.md` | `fw-mah-fantype-short` / `fw-mah-algorithm-short` |
| `HU-` | `spec_hu.md` | [base/fw-mah-hu.md](../base/fw-mah-hu.md) | `delta-hu` → `runtime/delta_hu.md` | `fw-mah-step-types-short` / `fw-mah-fantype-short` |
| `SETTLE-` | `spec_settle.md` | [base/fw-mah-settle.md](../base/fw-mah-settle.md) | `delta-settle` → `runtime/delta_settle.md` | `fw-mah-logic-short` / `fw-mah-context-short` |

协议横切（非独立需求类，但 Phase B 必合并）：

| 横切 | base | 短卡 |
| --- | --- | --- |
| PB / XYID / 中态 | [fw-mah-protocol.md](../base/fw-mah-protocol.md) · [fw-mah-protocol-lml.md](../base/fw-mah-protocol-lml.md) | `fw-mah-proto-short` · `fw-mah-mid-state-short` |
| 错误码 / ActionFlag | [meta/fw-meta-error-code.md](fw-meta-error-code.md) | （设计读 meta；写码跟 api/context） |
| 分层落点 | [fw-mah-class-map.md](../base/fw-mah-class-map.md) · [fw-meta-impl-baseline.md](fw-meta-impl-baseline.md) | `fw-mah-inherit-priority-short` · `fw-mah-frame-readonly-short` · `fw-mah-naming-layer-short` |

## 2. 命名纪律

| 层 | 命名 | 示例 |
| --- | --- | --- |
| 需求类前缀 | 大写+连字符语义段 | `BASE-` / `FAN-` |
| spec 文件 | `spec_<theme>.md` | `spec_basic.md`（基础规则；历史名 basic≠rule 文件名） |
| base 分册 | 主题英文短名 | `fw-mah-rule.md`（对应 BASE / spec_basic） |
| delta doc_id | `delta-<theme>` | `delta-rule` |
| delta 产物 | `runtime/delta_<theme>.md` | `delta_rule.md` |
| 写码短卡 id | `kebab-case` + `-short` | `fw-mah-fantype-short`；详版 `fw-mah-fantype-full` |

**已知历史别名（勿再扩展）**：

- `spec_basic.md` ↔ 主题 `rule`（BASE）：文件名保留 `basic`，分册/delta 用 `rule`
- 短卡目录原名 `cards/` → 现名 `mahs/`（避免与牌/tile 混淆）

## 3. 阶段消费（谁读哪一层）

| 阶段 | 读什么 | 不读什么 |
| --- | --- | --- |
| 3-design-arch | 对应 `base/<主题>.md` + delta 四栏对照；协议合并挂 `fw-mah-proto-short` | 单端类路径清单 |
| 4-design-detail | hld 冻结表 + class-map + 选型短卡 | 整本 mah_frame 源码 |
| 5-task | design 锚点 + 短卡 **名** 写入验收 | 短卡全文进任务正文 |
| 6-code-implement | `domain_cards_map.yaml` → ≤2 张 `*-short` | `*-full.md`；整本 hld/design |

## 4. 改规则主题时的检查（摘要）

完整传播清单见 [fw-meta-change-propagation.md](fw-meta-change-propagation.md)。最低限度：

1. 本表 §1 一行
2. `template/game-mahjong/README.md` 提取类
3. `design-arch/bundle.yaml` 对应 `delta-*`
4. `base/<主题>.md` 与（若有）相关 `*-short`
5. `domain_cards_map.yaml` 的 match/cards（写码侧）
