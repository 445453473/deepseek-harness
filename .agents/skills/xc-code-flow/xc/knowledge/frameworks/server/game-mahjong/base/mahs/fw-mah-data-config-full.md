<!--
@xc.asset id: fw-mah-data-config-full
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: full detail; default not in domain_cards. data config short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# Data / Config（详版）

总则：①继承父类字段 → ②子类只补差异 → ③禁止手搓平行 Get/Set 袋（`fw-mah-inherit-priority-short`）。
标准即本短卡。

## 1. 职责分离

| 类 | 职责 |
| --- | --- |
| `CommonGameServerData` / `GameServerData` | **对局运行时状态**（局内/跨局字段、按座状态）；继承 `BaseData` |
| `CommonGameServerConfig` / `GameServerConfig` | **创房/开局配置容器**；继承 `BaseConfig`；`InitConfigByBox` / `InitConfigByGold` **只设默认值** |
| `CommonGameLogic` / `GameLogic` | **创房 JSON 消费**：`LoadBoxJsonConfig` / `LoadGoldJsonConfig` 解析校验后 `GetSvrCfg()->SetXxx`（见 `fw-mah-logic-short`） |

禁止把 CFG 开关塞进 Data，或把运行时中态/过程字段塞进 Config。
禁止把创房 JSON 解析塞进 `InitConfigByBox`（与框架既有 Logic/Config 分工一致）。

## 2. 字段声明：必须 AutoProperty（强制）

1. 标量 / 简单类型：
   `AutoProperty(Type, field_name, Name);`
   → 生成 `GetName` / `SetName` / 成员 `field_name_`（跟宏约定，勿手写双胞胎）。
2. 按座容器：
   `AutoPropertyBySeat(Type, field_name, Name);`
3. **禁止**对同一字段再手写一套 `GetXxx`/`SetXxx`/`AddXxx`/`ClearXxx` 当「模块主体」。
   复杂矩阵/多步操作可另加**少量**业务方法（如 `AddTan`），但底层存储仍优先 AutoProperty 或明确注释为何不能用宏。
4. `Reset` / `ResetRound` / `ResetOffline`：覆盖框架虚函数；跨局字段在 `ResetRound` 保留（注释写清哪些字段跨局）。

### 2.0b `AutoPropertyBySeat` API + `ResetOffline`（强制 · RC-DATA-RESET-OFFLINE）

| 规则 | 口径 |
| --- | --- |
| 存储 | `AutoPropertyBySeat` → `std::map<uint8_t, T>`；对外只有 `SetName(seat,v)` / `GetName(seat)` |
| **禁** | `field_.clear(seat)`（`map::clear` 无参；编译即挂） |
| 按座删除 | 仅真有「删键」语义时用 `field_.erase(seat)`；默认 `SetName(seat, Type())` 复位值 |
| `ResetOffline(seat)` | 在重连 `OnGetScene` → Relink **之前**调用；默认只转 `BaseData::ResetOffline` |
| **禁清局内规则态** | 重连路径不得擦按座规则事实 / 中态标记 / 结算中间量（HC-G6：主语是「局内规则态」，阶段名随 SPEC） |
| 局内清零落点 | 按座规则态进 `ResetRound`（或 `Reset`）；写清跨局保留字段 |

闸门：**G8** `G8_MAP_CLEAR_SEAT`。一类：`RC-DATA-RESET-OFFLINE`（`fw-meta-rule-layering`）。

## 2.0 Data 先对表 BaseData（强制 · 与 Config §3 对称）

写 `AutoProperty` 前扫 `BaseData` / 框架已有 API：**父类已有存储或派生能力 → 禁止平行袋**。

| 能力域 | 父类已有（优先用） | 禁止平行增补（除非注释写清「BaseData 不足：…」） |
| --- | --- | --- |
| 财神/癞子牌值与翻开 | `SetJokers`/`GetJokers`/`SetJokersEx`/`SetOpen`/`GetOpen`… | 再造「本局财神牌值」标量袋替代 Jokers/Open |
| 手持财神数 | 由手牌 + `GetJokers*` **派生查询**（可 Data const 方法） | `AutoPropertyBySeat` 缓存 hold 计数当真相源 |
| 流局/可摸尽 | `CountWalls` + Config `GetDrawnCnt`；Take `IsDrawn()` | 「剩余可摸数」计数器并在摸牌时 `--` |
| 牌墙/出牌/手牌 | BaseData 墙/手/出牌 API | 平行再抄一份墙计数当流局源 |

系列 **真增量**（父类确实没有、且不能派生）才允许新 AutoProperty；中态 UI 若只需展示，优先 Fill 时读父类 Jokers/Open，勿为展示再复制一份运行时真相源。
闸门：**G8** `G8_DATA_PARALLEL_BASE`（平行财神标量 / 平行流局计数）。

## 2.1 ServerData 声明顺序：按功能模块分段（强制）

`common_game_server_data.h` / 玩法 Data **禁止**把无关字段乱序堆一坨。按模块分块，块内字段相邻；块前用分隔注释。

推荐块序（**无则跳过**，勿空块凑数；字段名随需求/design，下表为功能域而非某玩法清单）：

| 顺序 | 模块块 | 典型内容（示例） |
| --- | --- | --- |
| 1 | 基线入口 | ctor / `Reset*` / AI 标记 / 解析辅助 |
| 2 | 虚拟分（金币场） | `VirtualScore` / room_levels |
| 3 | 流水 API | `GetFlowRecordId` / `AddFlowRecord`…（实现细节进 private） |
| 4 | 癞子/财神 | **优先**复用 BaseData Jokers/Open；仅真增量字段（见 §2.0） |
| 5 | 行牌规则态 | 如飘态座位/档位等事实（有则建块）；**派生权限查询**见 §2.2 |
| 6 | 过程计数 | 如摊计数、连击过程等（有则建块） |
| 7 | 跟庄/首轮类 | 目标牌、跟出状态等（有则建块） |
| 8 | 连续牌型进度 | 如字牌连续计数等（有则建块） |
| 9 | 禁手 / 守位限制 | `forbid_mah`、按座禁打等 |
| 10 | 连杠 / 胡辅助 | 连杠计数、胡辅助标记等 |
| 11 | 跨局累计 | 已打局数、累计分等 |
| 12 | private 存储 | 流水容器；基线 host / end_reason / record_index 等 |

约束：

1. **同一模块**的 AutoProperty + 少量业务方法放同一块，勿穿插其它模块。
2. private 只放非 AutoProperty 存储与基线 game 字段；**不要**把系列中态字段塞进与流水混排的无注释 private。
3. 详细设计 §11.1 表须带「模块块」列（或等价分组），写码按该序落盘。

## 2.2 派生权限查询（推荐 · 多 Step 共用）

跨吃/碰/明杠等复用的「此刻能否动作」判定，优先做成 **Data 上的查询**（读已有事实字段，**不存结果**）：

- 例：`IsPiaoBlockOther(seat)`、`IsShouZhuangBlock(seat, shou_zhuang_on)`；花色比较类查询名随 SPEC
- **开关仍在 Config**（`GetShouZhuang` 等），由调用方传入查询，**禁止**把 CFG 开关塞进 Data
- **禁止**再挂 `can_chow[seat]` 一类需同步的缓存标记
- 调用点：各动作 `Step::Judge`（见 `fw-mah-step-types-short` §3.1）；勿在多个 Step 各抄一份座位算术
- **座位无效值**：`GetPiaoSeat() != INVALID_SEAT`（禁裸 `-1`；宏见 `fw-mah-symbol-index-short`）
- **读父类 Open/Jokers**：`GetOpen`/`GetJokers*` 非 const → 派生查询**优先不标 `const`**；禁再包 `GetJokerMah()→int(-1)` 平行语义（无牌用 `MV_NONE`）
- **mah↔suit 派生比较**：表行/实现须钉 `GetSuit(mah)` 或 `mah/MAH_DIVIDED` **直接** `==` 存储/协议 suit；**禁止** `+1` 换算（`RC-TILE-SUIT` / tile-encode §3；字段名随 SPEC）

## 3. Config 标准点

1. **先对表父类，再声明字段（强制）**
   - 写 `AutoProperty` 前扫 `BaseConfig`：父类已有 → **禁止再声明**，用继承来的 `SetXxx`/`GetXxx`。
   - 常见父类字段（勿平行袋）：`base_score` / `max_mult` / `suit_count` / `zhuang_type` / `first_count` / `is_joker` / 等待时间 / `bot_enable` / `tax` / `self_take_mult_type`…
   - **人数不在 Config**：`player_count` 落点是 `BaseData::PlayerCount`，由 Logic `GetSvrData()->SetPlayerCount`。
   - 子类只声明 **父类没有的系列/玩法真增量**（以 design Config 全表为准）。
2. 玩法开关、局数等真增量 → `AutoProperty`。
3. 番型倍数 → 基类 `SetFanMult` / `GetFanMult`（**不要**在 Config 里再抄一份 fanId 表行常量当真相源；引用 fan_type 枚举段 ID）。
4. **`InitConfigByBox` / `InitConfigByGold` 只设默认（强制）**
   - 签名对齐框架：`void InitConfigByBox(int16_t player_count)`（**无** JSON 入参）。
   - 函数体：`Reset()` + 系列默认 `SetXxx`；`player_count` 入参仅作人数分支（可 `(void)player_count`）。
   - **禁止**：`InitConfigByBox(..., const Json::Value&)` / `nlohmann::json`；禁止在 Config 内 `config.contains` / `SafeGetJson*` 读创房 JSON。
   - JSON 覆盖、档位校验、日志 → Logic `LoadBoxJsonConfig` / `LoadGoldJsonConfig`。
   - 子类 override：先调 common，再覆盖差异默认。
5. Excel/fanList：经 Logic 加载后写入 `SetFanMult` / 配置字段，**不**在 Data 维护第二套注册表。

## 4. 分层

| 层 | 放什么 |
| --- | --- |
| `common_game` Data/Config | 系列**真共享**字段与基线 Init |
| `<game>_server` Data/Config | 默认 stub 或**仅玩法独有**字段（首款若全在 common，server 可空派生） |

禁止为「目录对称」在 server 再抄一份完整字段袋。

## 5. 禁止（新系列 / 脚手架常见错）

- ❌ private 一长串裸成员 + 成对手写 Get/Set 代替 AutoProperty
- ❌ 完成标准只写「声明字段名」却不写 AutoProperty
- ❌ Data 平行 `joker_mah` / hold 计数 / `liu_ju_*` 可摸计数替代 BaseData Jokers/Open/`IsDrawn`（§2.0）
- ❌ Config 再声明 `player_count` / `base_score` / `max_mult` / `suit_count` 等父层已有字段
- ❌ `InitConfigByBox` 带 JSON 入参或在 Config 内解析创房 JSON（应 `LoadBoxJsonConfig`）
- ❌ Config 内嵌表行号当番型 ID 真相源
- ❌ `InitConfigByGold` 不先调 `InitConfigByBox`（须先 Box 再覆盖差异）
- ❌ `AutoProperty(int, …)` / `AutoPropertyBySeat(int, …)`（用 `int32_t`/`int16_t`）
- ❌ `field_.clear(seat)` / `ResetOffline` 清局内规则态（§2.0b / **G8** `G8_MAP_CLEAR_SEAT`）
- ❌ include/风格脱离系列 common 惯例（见 `.bp.md` 摘录）

## 6. 验收口令

- [ ] 业务字段以 `AutoProperty` / `AutoPropertyBySeat` 为主
- [ ] Data 声明按 §2.1 **功能模块分块**（同模块字段相邻）
- [ ] **无**与 `BaseConfig`/`BaseData` 重复的平行字段（人数→Data，底分等→BaseConfig）
- [ ] `InitConfigByBox(int16_t)` 只设默认；JSON 在 Logic `LoadBoxJsonConfig`
- [ ] Data/Config 职责未混
- [ ] Reset/ResetRound 语义与跨局字段注释清楚；`ResetOffline` 只转基类（§2.0b）
- [ ] 番型倍数走 `GetFanMult`，非 Config 内私货 fanId 表
- [ ] 分层符合 stub 策略
