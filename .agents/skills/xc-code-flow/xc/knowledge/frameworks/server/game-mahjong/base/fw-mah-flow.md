<!--
@xc.asset id: fw-mah-flow
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: flow
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 游戏流程基线（game_simple / mah_frame）

> simple / mah_frame 真实对局阶段序。协议细节见 [fw-mah-protocol.md](fw-mah-protocol.md)。
> 分类链：`FLOW-` → `spec_flow.md` → 本分册 → `delta-flow`（见 [fw-meta-rule-class-map.md](../meta/fw-meta-rule-class-map.md)）。

## 1. 基线阶段序

```
入座就绪 → Start → Zhuang(定庄) → Chip → [做牌可选] → TakeFirst(发牌)
  → 行牌循环(Power/Take/Play/Chow|Pung|Kong|Hu|Cancel|Wait)
  → 胡(HuEx) 或 流局(Drawn) → Result(结算袋 → MsgEndGame 尾包)
  → [未打满：下一局再从 Start→Zhuang…] / [打满：整场出口]
```

## 2. 能力边界（①有 / ③无）

| 阶段 | 基线 | 主协议 | 禁止平行造 |
| --- | --- | --- | --- |
| 开局准备 / 码牌 | ①有 | `MsgStartGame` / `JuData` / `WallMah` / `ThrowChip` | 自建 Start/Deal cmd |
| 定庄 | ①有 | `ZhuangStep`（通常无单独 XYID；`JuData` 等开局包） | 把定庄/轮庄画成局末独立阶段 |
| 做牌 | ①可选 | `MsgSpecf*` | 无做牌需求时勿造阶段 |
| 发牌 | ①有 | `MsgTakeFirst` | 自建 DealNotify 替代 |
| 行牌循环 | ①有 | lml 摸打碰杠胡 + `MsgPower` | 自建 Op/Notify 全家桶 |
| 流局 | ①有 | `MsgDrawn` | — |
| 当局结算袋 | ③系列可有 | 如 `MsgRoundSettle`（在 `ResultStep` 内、**先于** EndGame） | 把结算袋画在 EndGame 之后 |
| 当局结束 | ①有 | `MsgEndGame`（=**当局/牌局**结束尾包，非整场大结算） | 把 EndGame 当成「整场专用」或挂在中途胡事件上；或早于结算袋 |
| 续局定庄 | ①有（配置） | 下一局开局再进 `ZhuangStep`（消费 `next_zhuang_type`）；无单独轮庄协议 | 为轮庄单造行牌 XYID / 局末 Zhuang 环 |
| 阶段重连 | ①有 | `common_protocol` 1400–1406 | 自建重连快照袋替代 |
| 进房 / 大厅准备 | ③对局基线无（大厅职责） | 见 [../meta/fw-meta-service-boundary.md](../meta/fw-meta-service-boundary.md) | 写进对局 Logic 主流程 |

## 3. 手牌依赖阶段序（一类规则 · 强制）

> **问题类**：凡要求玩家对**私有手牌**做选择/提交的阶段，若排在手牌权威下发之前，协议必然不可玩（客户端无牌可选）。
> **不是**某一玩法特例描述，而是所有系列增量阶段的通用约束。

| 规则 | 口径 |
| --- | --- |
| 手牌权威点 | 默认以基线 `MsgTakeFirst`（发牌）为手牌首次权威下发 |
| 手牌依赖阶段 | 任何「从已发手牌选 N 张 / 选手牌花色」类增量阶段（例：换张、定缺；名随 SPEC） |
| 强制序 | **手牌依赖阶段必须晚于手牌权威下发**；典型：`… → TakeFirst → [手牌依赖…] → Action …` |
| 禁止 | 手牌依赖阶段排在发牌前，或「先提交牌值、后发手牌」的契约写法 |
| 一致性 | 需求 FLOW 总览、hld §5.1 总览链、§5.2 迁移表、§5.3 时序图**同序**；不得互相矛盾 |
| Relink | 手牌依赖阶段若可断线，须有可恢复入口（专用 Relink 或明确复用 TakeFirst Relink + 进度字段） |

## 4. 牌局 / 整场 / 胡事件 / MsgEndGame（一类规则 · 强制）

> **问题类**：把「胡一次」当成「当局结束」，或把 `MsgEndGame` 误标成「整场大结算」。
> 对局 Logic 作用域是**单局（当局）**；多局累计是整场。索引：**HC-A9** / **RC-ENDGAME-ROUND**。

| 术语 | 定义 |
| --- | --- |
| **当局 / 牌局 / 小局** | 一次发牌 → 当局结束；Logic 状态机作用域 |
| **整场 / 大局** | `round_count` 多局累计；大厅/房卡维度 |
| **胡事件** | 某人胡牌一次；发 `MsgHuEx`（可一炮多响多条）；**≠** 当局结束 |
| **当局结束** | `CheckIsEndGame==true` → 进 `ResultStep`：先当局结算袋，再发 `MsgEndGame`（小局最后一条） |
| **定庄** | 每局开局 `ZhuangStep`（首局+续局共用）；**不是**局末阶段 |

### 4.1 MsgEndGame 口径

| 规则 | 口径 |
| --- | --- |
| 语义 | `lml_protocol.MsgEndGame` = **当局（牌局）结束信号**，且为当局给客户端的**协议尾包** |
| 禁止 | 解释成「整场大结算专用」；或画在「仅中途胡 / 胡事件」分支且未终局；或画在结算袋**之前** |
| 胡事件通道 | `MsgHuEx`（+ 必要即时流水 / `MsgPlayerScore`）；中途胡**不**发 EndGame |
| Result 内序 | `CheckIsEndGame` →（流局 `MsgDrawn`）→ **结算袋（如 `MsgRoundSettle`）→ `MsgEndGame`（最后）** |
| 定庄位置 | `Start → Zhuang → Chip → TakeFirst…`；续局轮庄 = 下一局再进 Zhuang；**禁止**局末 Zhuang 阶段 |
| 整场出口 | 最后一局 `MsgEndGame` 之后；排行榜/总结算走**系列增量大结算袋或大厅**；hld §5 必须点名，禁止再用 EndGame 冒充整场 |

### 4.2 胡后路由（轴 B）与川麻终局

| 形态 | 胡后 | 当局结束条件（`CheckIsEndGame`） |
| --- | --- | --- |
| 胡后即终局（如杭麻） | 胡事件 → 当局结束 | 有人胡即终局 |
| **血战**（川麻） | 胡事件 → 已胡座退出摸打 → **续打** | 未胡人数不足以继续（典型已胡达 N-1 / 一炮多响后未胡≤1）**或**牌墙尽（流局）；**禁止**「第一人胡就 EndGame」 |
| **血流**（川麻） | 胡事件 → 可继续胡（另有过手/封胡等） | 通常牌墙尽及玩法规定特殊终局；hld 须写清条件 |

焊装：`HuChooseStep` + `CheckIsEndGame` / `GetTakeStep`（见 [mahs/fw-mah-step-types-short.md](mahs/fw-mah-step-types-short.md)）。

## 5. 弱模型口诀

- 对局 Logic 从 **开始游戏** 起，不从 Enter/Ready 起。
- 时序图消息名优先写 `lml_protocol.Msg*` 全限定名。
- 基线没有的阶段（定缺/换三张/翻鸡…）→ 才 ③ 系列/玩法增量；增量阶段若依赖手牌，遵守 §3。
- `MsgEndGame` = 当局结束尾包（结算袋之后）；胡事件用 `MsgHuEx`；定庄在开局 Zhuang；整场另出口（§4）。
