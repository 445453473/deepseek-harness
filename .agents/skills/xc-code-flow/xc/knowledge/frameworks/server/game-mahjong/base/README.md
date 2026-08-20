# 麻将对局基线（mah_frame / game_simple）

> 描述底座与拷贝源的**真实能力**，按主题分册。不含各流程节点的产出写法。
> 元信息见 [`../meta/`](../meta/)。
> **总则**：①用父类 → ②继承重写 → ③最后自建（短卡：[mahs/fw-mah-inherit-priority-short.md](mahs/fw-mah-inherit-priority-short.md)）。
> **写码真相源**：[`mahs/`](mahs/) 短卡 + 任务 acceptance；编排壳见 `code-implement-skill`（不托管知识正文）。
> **阶段映射 / 系列 ID**：[`template/game-mahjong/code-implement/`](../../../../template/game-mahjong/code-implement/)。

## 0. 两层知识怎么用

| 层 | 目录 | 读者 | 用法 |
| --- | --- | --- | --- |
| 主题分册 | 本目录 `*.md` | 人 / design-arch / design-detail | 能力边界、协议全表、配置字段 |
| 写码短卡 | [`mahs/`](mahs/) | 弱模型写码热路径（≤2 张，`*-short` ≤100 行） | 硬约束与落点；验收写短卡名；细则在同目录 `*-full` |

目录原名 `cards/` 已改为 **`mahs/`**（麻将知识短卡），避免与后期「牌 / tile」语义混淆。
概念名 `domain_cards` / `domain_cards_map.yaml` 仍表示「按 goal 分配的短卡列表」，**物理路径**一律指向 `base/mahs/`。

---

## 1. 主题分册（人读 / 设计挂载）

| 主题 | 手册 | 用途 |
| --- | --- | --- |
| 父类 / 模块地图 | [fw-mah-class-map.md](fw-mah-class-map.md) | 全模块①落点、Step 基类、查源白名单 |
| 创房配置字段 | [fw-mah-config.md](fw-mah-config.md) | 创房 JSON 复用/扩展；Init vs LoadBox |
| 基础规则能力 | [fw-mah-rule.md](fw-mah-rule.md) | 基线有/无规则 |
| 对局阶段序 | [fw-mah-flow.md](fw-mah-flow.md) | 时序阶段 ↔ 协议 |
| 行牌动作 ↔ 协议 | [fw-mah-play.md](fw-mah-play.md) | 禁平行 Op/Notify |
| 番型承载 | [fw-mah-fan.md](fw-mah-fan.md) | fanid + HuEx，禁番协议 |
| 胡牌协议 | [fw-mah-hu.md](fw-mah-hu.md) | HuC/HuEx 复用 |
| 结算能力 | [fw-mah-settle.md](fw-mah-settle.md) | WinLost / 增量结算 |
| 协议分层与流程映射 | [fw-mah-protocol.md](fw-mah-protocol.md) | ①②③判定 + 整局表 |
| lml 报文清单 | [fw-mah-protocol-lml.md](fw-mah-protocol-lml.md) | XYID ↔ Msg 速查 |

设计阶段建议挂载见 [`../fw-mah-spec-index.md`](../fw-mah-spec-index.md)。

---

## 2. 写码短卡（`mahs/`）— 谁调用？

解析入口：`tools/common/knowledge_paths.py` → `domain_cards_dir()` / `resolve_card_file()` →
`frameworks/server/<profile>/base/mahs/<card_id>.md`。

| 调用方 | 如何用到 `mahs/` |
| --- | --- |
| **6-code-implement** | `bundle.yaml` 的 `domain_pack_dir`；`export_task_cards.py` 按 `domain_cards_map.yaml` 给每张 Task 分配 ≤2 张短卡，写入 `Txxx.yaml` / `.ctx.md` |
| **code-implement-skill** | implementer 窄读 `domain_cards`（路径变量 `{domain_cards_dir}`）；验收以短卡为准 |
| **5-task / task rules** | 硬约束与验收文案引用短卡名（如「符合 `fw-mah-proto-short`」） |
| **3-design-arch** | bundle / extract-spec 挂 `fw-mah-proto-short`、`fw-mah-mid-state-short`；`closing_card`=`fw-mah-da-closing-short`；`validate_proto_artifacts.py` 与 `fw-mah-proto-short` 硬闸对齐 |
| **4-design-detail** | bundle 挂 logic / step / context / data-config / algorithm / fantype / inherit-priority 等选型结论 |
| **写码闸门 G6–G10** | 规则文案与短卡条款对齐（短卡写「该怎么写」，闸门拦「写错了」） |

`domain_cards_map.yaml` 的 `default` / `rules[].cards` 里写的是**卡 id**（无 `.md` 后缀），不是目录名。

---

## 3. 短卡分类索引

### 3.1 总则 / 分层（几乎每卡都会沾）

| 短卡 | 干什么 | 典型挂载 |
| --- | --- | --- |
| [fw-mah-inherit-priority-short](mahs/fw-mah-inherit-priority-short.md) | ①父类 → ②继承重写 → ③自建；全模块默认纪律 | map `default`；多数规则附带 |
| [fw-mah-frame-readonly-short](mahs/fw-mah-frame-readonly-short.md) | `mah_frame/**` 只读，禁止改底座 | map `default` |
| [fw-mah-architecture-short](mahs/fw-mah-architecture-short.md) | 系列分层 / Logic 边界 / 目录职责 | cmake、工程接入类 goal |
| [fw-mah-stub-layer-short](mahs/fw-mah-stub-layer-short.md) | 空派生 `GameXxx : public Common…` 形态 | stub / 空继承 goal |
| [fw-mah-naming-layer-short](mahs/fw-mah-naming-layer-short.md) | 系列/玩法命名层（Common vs Game） | 协议/落点选型时对照 |

### 3.2 协议与中态

| 短卡 | 干什么 | 典型挂载 |
| --- | --- | --- |
| [fw-mah-proto-short](mahs/fw-mah-proto-short.md) | 协议 ①lml → ②series → ③play；禁平行 Op/Notify/Enter 袋 | design-arch；proto goal；闸门校验 |
| [fw-mah-mid-state-short](mahs/fw-mah-mid-state-short.md) | 中态 / 事件下发分类（A/B/C/D/E） | design-arch 协议合并；proto goal |
| [fw-mah-da-closing-short](mahs/fw-mah-da-closing-short.md) | 概要 FIFO 收尾：线上 int 枚举本阶段冻死；冻了即时分袋必须画进 mermaid | design-arch `bundle.closing_card`（不进 domain_cards） |
| [fw-mah-context-short](mahs/fw-mah-context-short.md) | Context 为协议出口（SendScene/SendAction…） | Context / 发包 goal |

### 3.3 Logic / Data / Config

| 短卡 | 干什么 | 典型挂载 |
| --- | --- | --- |
| [fw-mah-logic-short](mahs/fw-mah-logic-short.md) | OnGameStart 编排、LoadBox、InitStep/InitAlgorithm、开局链 | InitStep / GameLogic / define goal |
| [fw-mah-data-config-short](mahs/fw-mah-data-config-short.md) | ServerData/Config 职责；Init 只默认、JSON 在 Logic | Data/Config goal |
| [fw-mah-api-signatures-short](mahs/fw-mah-api-signatures-short.md) | 关键 API 签名（OnRelink / CreateStep / SafeGetJson / 牌值出口） | Step API、Context、Config |

### 3.4 Step 环与动作

| 短卡 | 干什么 | 典型挂载 |
| --- | --- | --- |
| [fw-mah-step-types-short](mahs/fw-mah-step-types-short.md) | 场景→基类（Start/Zhuang/Joker/Play/Hu/Result…）；禁 mega Start、禁 `Enter()` 当结算入口 | Step / 行牌 goal；design-detail |
| [fw-mah-step-no-send-short](mahs/fw-mah-step-no-send-short.md) | Step 内禁直发协议；发包走 Context | design-detail；Step 实现 |

### 3.5 牌值 / 番型 / 算法

| 短卡 | 干什么 | 典型挂载 |
| --- | --- | --- |
| [fw-mah-tile-encode-short](mahs/fw-mah-tile-encode-short.md) | `MV_*` / GetSuit / 花色编码 | 牌值、花色 goal |
| [fw-mah-fantype-short](mahs/fw-mah-fantype-short.md) | FanType 判定库、`AddFanType`、禁平行注册口 | 番型 / InitAlgorithm goal |
| [fw-mah-algorithm-short](mahs/fw-mah-algorithm-short.md) | Algorithm 职责、FanFuncParams、TestFan | 算法 / 番型 goal |
| [fw-mah-fantype-full](mahs/fw-mah-fantype-full.md) / [fw-mah-algorithm-full](mahs/fw-mah-algorithm-full.md) / [fw-mah-step-types-full](mahs/fw-mah-step-types-full.md) 等 `*-full` | 详版（**不进**弱模型默认挂载；人读或专项） | 手动打开，勿进 `domain_cards`（HC-I2 / HC-G5） |

### 3.6 工程接入

| 短卡 | 干什么 | 典型挂载 |
| --- | --- | --- |
| [fw-mah-cmake-short](mahs/fw-mah-cmake-short.md) | CMakeLists / registered_games / 工程接入 | cmake goal |

### 3.7 易错与符号（窄读补强）

| 短卡 | 干什么 | 典型挂载 |
| --- | --- | --- |
| [fw-mah-common-mistakes-short](mahs/fw-mah-common-mistakes-short.md) | 提交前易错对照表（乱码注释、座位 `-1`、薄包装…） | tile_encode 等；写码前自检 |
| [fw-mah-symbol-index-short](mahs/fw-mah-symbol-index-short.md) | 符号→落点；`INVALID_SEAT` / `MV_NONE` 等强制宏 | 与 mistakes / api-signatures 交叉 |

---

## 4. 读法建议（弱模型）

1. 任务卡已列出的 `domain_cards`（≤2）是**唯一**框架细则源。
2. 需要协议全表或能力边界时，再开对应主题分册（§1），不要通读 `mah_frame/**`。
3. `fw-mah-*-full` 详版默认不挂；验收只写 `fw-mah-*-short` 卡名（**HC-I2 / HC-I7**）。
4. 短卡 id **一律** `fw-mah-<topic>-short`（旧短名由 `knowledge_paths` 别名兼容）；跨阶段硬约束见 [`../meta/fw-meta-global-hard-constraints.md`](../meta/fw-meta-global-hard-constraints.md)；规则分类见 [`../meta/fw-meta-rule-class-map.md`](../meta/fw-meta-rule-class-map.md)。
