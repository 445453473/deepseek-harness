<!--
@xc.asset id: fw-mah-data-config-short
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: data config short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# Data / Config（标准写法短卡片）

> 块序全表 / 禁止清单见 `fw-mah-data-config-full.md`（不进 `domain_cards`）。§ 编号与详版一致。

总则：①继承父类字段 → ②子类只补差异 → ③禁止手搓平行 Get/Set 袋。

## 1. 职责分离

Data = 对局运行时状态（`BaseData`）。Config = 创房/开局容器（`BaseConfig`）；`InitConfigByBox`/`ByGold` **只设默认**。JSON 消费在 Logic `LoadBoxJsonConfig`/`LoadGoldJsonConfig`。禁 CFG↔Data 互塞。

## 2. 字段声明：必须 AutoProperty

标量 `AutoProperty(Type, field, Name)`；按座 `AutoPropertyBySeat`。禁再手写双胞胎 Get/Set。`Reset`/`ResetRound`/`ResetOffline` 覆盖框架虚函数；跨局字段在 `ResetRound` 保留并注释。

### 2.0b `AutoPropertyBySeat` + `ResetOffline`（RC-DATA-RESET-OFFLINE）

对外只有 `SetName(seat,v)` / `GetName(seat)`。禁 `field_.clear(seat)`。复位用 `SetName(seat, Type())`。`ResetOffline` 只转 `BaseData::ResetOffline`，禁清局内规则态。闸门 G8。

## 2.0 Data 先对表 BaseData

父类已有存储或派生能力 → 禁平行袋。财神用 `SetJokers`/`SetOpen`；流局用 `CountWalls`+`GetDrawnCnt`/`IsDrawn()`。真增量才新 AutoProperty。G8 `G8_DATA_PARALLEL_BASE`。

## 2.1 ServerData 声明顺序

按功能模块分块（无则跳过）。推荐块序见 full §2.1。同模块字段相邻；详设 §11.1 须带「模块块」列。

## 2.2 派生权限查询

多 Step 共用判定做成 Data 查询（读事实、**不存** `can_*`）。开关仍在 Config。调用点各 `Judge`（step-types §3.1）。座位 `INVALID_SEAT`。读 Open/Jokers 优先不标 `const`。mah↔suit：`GetSuit` 或 `mah/MAH_DIVIDED == suit`（禁 `+1`）。

## 3. Config 标准点

先对表 `BaseConfig`：已有禁再声明（`base_score`/`max_mult`/`suit_count`…）。人数在 `BaseData::PlayerCount`。`InitConfigByBox(int16_t)` 无 JSON；子类先调 common。番倍 `SetFanMult`/`GetFanMult`。Gold 先调 Box。`LoadBoxJsonConfig` 须对 hld §3.1 每个 JSON key `contains`（G5）；Init 默认 ≠ JSON 消费。

## 4. 分层

真共享进 `common_game`；玩法独有才进 `<game>_server`（可空派生）。禁为对称再抄一份字段袋。

## 5. 禁止

裸成员手写 Get/Set；平行 `joker_mah`/剩余可摸数；Config 再声明父层字段；`InitConfigByBox` 带 JSON；`AutoProperty(int,`；`clear(seat)`。全表见 full。

## 6. 验收口令

AutoProperty 为主；§2.1 分块；无平行父类字段；Init 只默认；JSON 在 Logic；`ResetOffline` 只转基类。
