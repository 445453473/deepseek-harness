<!--
@xc.asset id: tpl-da-pub-01-overview
@layer: tpl
@stage: da
@profile: game-mahjong
@purpose: tpl-da-pub-01-overview
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# {玩法名} — 概要设计

> 输出结构对齐「川麻概要设计模版」七章；生成规则见同目录 `rules/tpl-da-rule-01-overview.md`。
> 双端公共约定：玩法标识、基础牌张、创房规则冻结表、协议分层、打牌主流程、番型互斥叠加与重连/边界、数据源分工。
> 供详细设计与 Task 拆分直接消费。禁止写单端实现（Logic/Step 类路径、FGUI 控件树、模块增量清单）。

---

## 1. 公共基础信息

| 项 | 值 | 说明 |
| --- | --- | --- |
| 玩法名 | {玩法名} | 客户端 UI 展示名 / 服务端日志 tag |
| 玩法 key | {playKey} | 业务唯一标识（小驼峰，= module 名） |
| 需求来源 | {source_doc_path_or_url} | 与 `change.yaml` / `source_doc.md` 对齐 |
| 需求版本 | {v1.0 或 spec_index@checked} | **具体字符串**；禁止「以 xxx 为准」 |
| 需求日期 | {YYYY-MM-DD} | 需求基线日期（源文档落档 / 确认日） |

> **命名约定**：module 名、玩法 key、xtemp 目录名、hld §1 活动 key 为同一字符串；派生命名（proto message / cmd / excel）由首字母大写派生。

---

## 2. 基础牌张

> 事实源：`runtime/delta_rule.md` + `spec_basic.md`。牌值 / 花色宏复用框架 `mah_frame/base/macros.h`，**禁止另造牌值**。

### 2.1 花色定义（框架）

| 枚举 | 值 | 含义 | 点数范围 | 默认张数宏 | 本玩法是否加入牌墙 |
| --- | --- | --- | --- | --- | --- |
| `kMSWan` | 1 | 万 | 1–9 | `DEF_WAN_COUNT` | 是 / 否 |
| `kMSTiao` | 2 | 条 | 1–9 | `DEF_TIAO_COUNT` | 是 / 否 |
| `kMSTong` | 3 | 筒 | 1–9 | `DEF_TONG_COUNT` | 是 / 否 |
| `kMSFeng` | 4 | 风 | 1–4 | `DEF_FENG_COUNT` | 是 / 否 |
| `kMSJian` | 5 | 箭 | 1–3 | `DEF_JIAN_COUNT` | 是 / 否 |
| `kMSHua` | 6 | 花 | … | `DEF_HUA_COUNT` | 是 / 否 |

### 2.2 牌值与牌墙构造

| 项 | 约定 | 说明 |
| --- | --- | --- |
| 牌值事实源 | 一律 `MV_*` 宏 | 双端协议字段传同一整型牌值 |
| 每种点数张数 | 通常 `DM_KONG_COUNT = 4` | 按本玩法实际填写 |
| 牌墙总量 | {N} 张 | 与加入牌墙的花色一致 |
| 顺 / 刻 / 杠组 | 加入牌墙时注册 | 供拆牌算法使用 |

### 2.3 本玩法取用

| 机制 | 如何保证 |
| --- | --- |
| 加入牌墙的花色白名单 | `{suits_pool}` |
| 房数 / 减门（若有） | {suit_count 约定} |
| 不改框架宏 | 未取用的花色宏仍保留，初始化路径永不加入牌墙 |

---

## 3. 玩法规则配置（创房规则 JSON · 配置冻结表）

> 相对基线创房；事实源 `runtime/delta_config.md`。
> **§3.1 = 配置 key 冻结表**：详细设计 Config 全表必须逐 key 覆盖；禁止两端各起一名。

### 3.1 字段清单（配置 key 冻结 · 强制）

| JSON 字段名 | 短名（可选） | 类型 | 合法取值 | 默认 | 判定（复用/调整/新增） | 双端用途 | 说明 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `{field_name}` | `{short}` | {类型} | {合法取值} | {默认} | 复用 / 调整 / 新增 | 逻辑读 JSON / 客户端创房展示 | {说明} |

### 3.2 取值宏 / 枚举

```cpp
// {本玩法用到的基线宏 + 增量枚举}
```

### 3.3 配置约束 / 互斥

- {字段依赖与非法值处理}

### 3.4 附属错误码（若有）

> proto 外、双端需对齐的操作失败码；无则整节省略。事实源 `meta/fw-meta-error-code.md`。

| Code / Flag | 枚举 | 含义 | 出现场景 |
| --- | --- | --- | --- |
| `{n}` | `k{Reason}` | {含义} | {对应操作} |

### 3.5 未决与参数化预留（有「待确认/参数化预留」时强制）

> 冻结 key 可以先落，但未决必须进本表，禁止只在 §3.1/§5 行内夹带。
> `下游可否进详设`：`可·带兜底`（详设按说明列兜底继续）或 `否·blocked`（先回产品/回 2）。

| 项 | 出现位置 | 影响 | 下游可否进详设 | 临时口径 |
| --- | --- | --- | --- | --- |
| {底分档位集} | §3.1 `base_score` | 创房展示/结算基数 | 可·带兜底 | 默认 1 片 |
| {发牌起始墩位} | §5.2 TakeFirst | 发牌表现 | 可·带兜底 / 否·blocked | … |

---

## 4. 协议设计

> 协议**父类优先**：①`lml_protocol` → ②系列公共 proto → ③玩法专属 proto。
> **§4.1 = 消息冻结表**；完整字段以 `.proto` 为准。中态选型（A/B/C/D/E）与 Relink/Config/结算主袋在本节或 §5.4 写明。

### 4.1 协议清单（消息冻结 · 强制）

> **冻结后**详细设计/task 不得改名改号；只消费。含本玩法主链路全部消息（①+②+③）。

| XYID | 全限定消息名 | 方向 | 来源层①②③ | 主流程阶段 | 说明 |
| --- | --- | --- | --- | --- | --- |
| {id} | `lml_protocol.MsgXxx` | S→C / C→S | ① | 开局/行牌/… | … |
| {id} | `lml_protocol.MsgPlayerMah` | S→C | ① | 重连 | Relink 嵌套骨架（有 RelinkOn* 时强制冻结） |
| {id} | `lml_protocol.MsgOutMah` | S→C | ① | 重连 | Relink 嵌套骨架 |
| {id} | `lml_protocol.MsgTurnData` | S→C | ① | 重连 | Relink 嵌套骨架 |
| {id} | `<series>_protocol.MsgXxx` | … | ② | … | … |
| {id} | `<game>_protocol.MsgXxx` | … | ③（可无行） | … | 仅真增量 |

### 4.2 协议文件内容

#### 4.2.1 基座 proto

直接引用 `mah_frame/protocol/lml_protocol.proto`，不在此贴正文。

#### 4.2.2 族 / 系列公共 proto

若无修改，直接引用系列 `common_game/protocol/<series>_protocol.proto`（或等价路径）；有差异再贴 diff。

#### 4.2.3 游戏专属 proto（强制贴正文）

> **必须贴内容**，不能只写引用。空壳亦贴 FIRST/LAST 正文。与落盘 `protocol/<game>_protocol.proto` 一致。

```protobuf
// 粘贴本玩法专属 proto 全文（与 xtemp/.../protocol/<game>_protocol.proto 一致）
```

---

## 5. 打牌完整流程

> 事实源：`delta_flow` + `delta_play`（+ hu/settle）。画**一整局打牌**主链路；消息全限定名 ⊆ §4.1 ∪ lml 骨架。
> 阶段英文名对齐基座 `GameState` / 族 `GameStateEx`（若有）；`MsgEndGame`=**当局结束尾包**（HC-A9）；Result 内序：结算袋 → EndGame；定庄在开局 `Zhuang`（禁局末轮庄阶段）；整场出口另钉。

### 5.1 阶段总览

`{Start} → {Zhuang} → {Chip} → {TakeFirst} → [{手牌依赖特色阶段：换张/定缺…}] → {Action} → {Result: RoundSettle → EndGame} → [{未打满续局再 Start→Zhuang} / {整场出口}]`

> 手牌依赖阶段必须晚于 `TakeFirst`（HC-A6 / `fw-mah-flow` §3）；禁止写在发牌前。
> 续局定庄 = 下一局开局再进 `ZhuangStep`（消费 `next_zhuang_type`），不是 Result 后独立阶段。

| 中文 | 英文 / Step | GameState | 来源①②③ | 说明 |
| --- | --- | --- | --- | --- |
| 开局 | Start | `kGameStateStart` | ① | … |
| 定庄 | Zhuang | — | ① | 每局开局 `ZhuangStep`（首局+续局） |
| 发牌 | TakeFirst | `kGameStateTakeFirst` | ① | … |
| 行牌 | Action | `kGameStateAction` | ① | …；胡事件 `MsgHuEx`（血战/血流可续打） |
| 当局结算 | RoundSettle | Result | ② | 结算扩展主袋（**先于** EndGame） |
| 当局结束 | End | `kGameStateEnd` | ① | `MsgEndGame`=当局尾包 |

### 5.2 阶段详细流程

#### 阶段迁移总表

| 阶段 | 英文标识 | 进入条件 | 默认下一阶段 | 分支（条件 → 去向） |
| --- | --- | --- | --- | --- |
| 开局 | Start | … | TakeFirst | … |

#### 分阶段说明

每个启用阶段写清：**进入条件**、**本阶段产出（消息）**、**下一阶段及分支**。标题格式「中文 + 英文」。

### 5.3 时序图

> **强制**：行牌 loop 内用 `alt`/`else` 画出碰/杠/胡/过（吃若启用）；禁止只有摸打的空 loop。
> **下图是骨架示例，不是默认玩法**：第一拍（先摸 / 先打 / 跳过摸）以本轮 `delta_flow`「不得丢」表为准，禁止原样粘贴后交差。
> 若本玩法 proto 有带 `score_type` 的即时流水袋，§4.1 必须冻结且 §5.3 杠/胡后画出该消息（闸门 `DA_SCORE_FLOW_SEQ`）；**本骨架示例不含该袋，禁止当成「可以不画」**。线上 int 枚举写入 §3.2 `kXxx=N`，禁止只写「见 `*_define.h`」。

```mermaid
sequenceDiagram
    autonumber
    participant C as 客户端
    participant G as 对局服

    Note over C,G: StartStep 开局
    G-->>C: lml_protocol.MsgStartGame
    Note over C,G: ZhuangStep 定庄
    G-->>C: lml_protocol.MsgJuData
    Note over C,G: ChipStep 投骰/组墙
    G-->>C: lml_protocol.MsgThrowChip
    G-->>C: lml_protocol.MsgWallMah
    Note over C,G: TakeFirst 发牌
    G-->>C: lml_protocol.MsgTakeFirst
    Note over C,G: 行牌循环（第一拍按 delta，勿默认先 Take）
    loop 直至 CheckIsEndGame 或流局
        G-->>C: lml_protocol.MsgTake
        G-->>C: lml_protocol.MsgPower
        C->>G: lml_protocol.MsgPlayC
        G-->>C: lml_protocol.MsgPlayS
        alt 碰
            C->>G: lml_protocol.MsgPungC
            G-->>C: lml_protocol.MsgPungS
        else 杠
            C->>G: lml_protocol.MsgKongC
            G-->>C: lml_protocol.MsgKongS
            G-->>C: lml_protocol.MsgTake
        else 胡
            C->>G: lml_protocol.MsgHuC
            G-->>C: lml_protocol.MsgHuEx
        else 过
            C->>G: lml_protocol.MsgCancel
        else 吃（若本玩法启用）
            C->>G: lml_protocol.MsgChowC
            G-->>C: lml_protocol.MsgChowS
        end
    end
    Note over C,G: Result：结算袋 → EndGame 尾包
    G-->>C: scmj_protocol.MsgRoundSettle
    G-->>C: lml_protocol.MsgEndGame
    Note over C,G: 未打满续局再 Start→Zhuang；打满整场出口另钉
```

### 5.4 特殊操作说明

#### 5.4.1 托管与超时

| 阶段 | 超时 | 默认动作 | 广播 |
| --- | --- | --- | --- |
| … | … | … | … |

#### 5.4.2 异常 / 边界

| 场景 | 识别 | 服务端 | 客户端 |
| --- | --- | --- | --- |
| … | … | … | … |

#### 5.4.3 重连机制

> Relink 骨架含 OutMah/Power/PlayLmts；有 Config 必嵌；仅 D 类中态嵌快照袋。写明各 `MsgRelinkOn*` 与阶段对应。

#### 5.4.4 其他特殊操作（若有）

- {财神 / 飘 / 跟庄 / …}

---

## 6. 番型设计

> 回答「算不算这个番」；倍数写入番型注册表。事实源：`delta_fan.md` + `spec_fan.md`。
> 胡结果经 `lml_protocol.MsgHuEx.fan_ids` 下发。
> **`FAN-xxx` = 需求编号**；`*_fan_type.h` 枚举名与数值 ID **在本阶段按 `id_registry.yaml` 号段分配并冻结**（`N` 落本系列 fantype 段、前缀对齐；系列共享番不得整表只占 next）；详细设计只消费、禁止重分配。
> **一行一倍率番**：禁止 `FAN-030~041` 区间行；多档倍必须拆行（有 `kFT` 也不过）；矩阵仅作速查，单元格须对应明细唯一行。
> **展示向叠乘必须番型化**（RC-FAN-WELD）：客户端按 `fan_ids` 展示的项须有 `kFT…` 并进 `fan_ids`；多档倍乘拆多行（一行一倍率）；**禁止**结算旁路乘 + `fan_ids` 空 / 塞附加袋。仅无客户端番映射的结算因子才可枚举 `—`。
> **注册语义**：基础番 Path A（`AddFan`+`IsFanType*`）；组合番 Path B（`TestFan` 合成）；有枚举者进 `MsgHuEx.fan_ids`。
> **计分算法**（`fw-mah-fan` §2.1）：先收集全部命中 → 互斥表裁剪/取高 → 相容相乘。**禁止**「基础番型=互斥取最高」。
> **入桶口径**（§2.2）：叠加=操作/外部；手牌可推断→基础。入桶与计分正交。

### 6.1 分层与总原则

| 原则 | 规则 | 说明 |
| --- | --- | --- |
| Path A / Path B | 基础番 `IsFanType*`；组合番 `TestFan` 合成 | 勿双路径同义实现 |
| fan_ids vs 附加袋 | 展示向叠乘 → 枚举 + `fan_ids`；附加袋仅无番映射结算因子 | 禁展示项枚举 `—` / 旁路乘 |
| 计分算法 | **先全选命中** → 互斥表裁剪/取高 → 相容相乘 | 禁「唯一基础×Π叠加」「基础桶一律只留 1 个」 |
| 叠加入桶 | 仅 **操作/流程** 或 **外部环境** | 例：自摸/杠上花/绝张/海底 |
| 基础入桶 | **手牌（+副露）可推断** | 例：平胡/清一色/断幺九/夹心五；入桶≠互斥 |
| 互斥表 | {本玩法冲突组与决胜序} | 写 §6.4；仅对声明冲突生效 |

### 6.2 基础番型明细

| ID | 枚举 | 名称 | 倍数 | 成立条件 | 互斥 / 升级 |
| --- | --- | --- | --- | --- | --- |
| FAN-00x | `kFT…=NNNN` | {名} | ×N | … | … |

### 6.3 叠加番型明细

> 仅操作/外部番；手牌可推断番不得出现在本表。

| ID | 枚举 | 名称 | 倍数 | 成立条件 | 相容说明 |
| --- | --- | --- | --- | --- | --- |
| FAN-0xx | `kFT…=NNNN` | {名} | ×N | … | … |
| FAN-0yy | `—` | {附加叠乘名} | … | … | 不进 fan_id 注册表 |

### 6.4 互斥 / 叠加规则

#### 6.4.1 关系矩阵（或清单）

| … | … |
| --- | --- |

#### 6.4.2 额外互斥清单（若有）

#### 6.4.3 排除与修正（需求侧）

### 6.5 判定顺序与示例

#### 6.5.1 推荐判定 / 注册顺序

#### 6.5.2 互斥表裁剪示例（先全选后再取高）

#### 6.5.3 相容相乘示例（含多个基础番并存）

---

## 7. 数据源相关设计

### 7.1 服务计算，客户端展示

| 数据源 | 设计思路 |
| --- | --- |
| 规则信息 | 服务端协议下发，客户端展示；重连随 Relink/Config 还原 |
| 番型结果 | 服务端写入 `MsgHuEx.fan_ids`；客户端按 ID 映射展示 |
| {其他权威数据} | … |

### 7.2 纯客户端计算

| 数据源 | 设计思路 |
| --- | --- |
| 手牌排序展示 | 本地排序 / 动画；不改变服务端权威序列 |
| {其他纯 UI} | … |

> **原则**：权威状态与结算一律服务端；客户端可做纯 UI 计算，不得单独推进对局状态。

---

## 附录 · SPEC 追溯（强制）

> 覆盖 `spec_index.md` 全量硬前缀；可用区间。闸门按区间展开校验。

| 编号（可区间） | 落点章节 | 说明 |
| --- | --- | --- |
| CFG-001~032 | §3.1 | 创房配置冻结 |
| BASE-001~044 | §2 / §5 | 牌张与基础规则 |
| FLOW-001~028 | §5 | 对局流程 |
| OP-001~029 | §5 / §5.4 | 打牌操作 |
| FAN-001~061 | §6 | 番型 |
| HU-001~017 | §5 / §6 | 胡牌路径 |
| SETTLE-001~032 | §5.2 Result / §6.4 | 结算 |
