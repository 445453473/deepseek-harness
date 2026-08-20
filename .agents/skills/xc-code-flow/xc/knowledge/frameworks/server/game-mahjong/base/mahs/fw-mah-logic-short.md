<!--
@xc.asset id: fw-mah-logic-short
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: logic short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# Logic / Define / Step 焊装（短卡片）

写 `common_game_logic` / `game_logic` / `*_define.h` / `InitStep` 时强制。
总则：①用父类 → ②继承重写 → ③最后自建（`fw-mah-inherit-priority-short`）。

## 1. 对局逻辑边界（从「开始游戏」起）

1. **入口编排**（对齐框架既有系列入口）：
   ```
   OnGameStart
     → GetSvrCfg()->InitConfigByBox|Gold(player_count)   // Config：仅默认值
     → LoadBoxJsonConfig / LoadGoldJsonConfig(config)    // Logic：解析创房 JSON → SetXxx
     → GetSvrData()->SetPlayerCount(player_count)        // 人数落 Data
     → GetGameInit().InitData(this)                      // 组墙等（有则）
     → GetGameInit().InitStep(this, game_mode)           // 焊装环
     → GetGameInit().InitAlgorithm(this)                 // 算法 Init + AddFanType（强制名）
     → DragonMah::Start()
   ```
   - **`InitAlgorithm` 强制名**（对齐框架既有入口）：内部至少 `Algorithm::Init`（+ SeedRng 若系列有）→ `AddFanType`（+ `InitFanType`/分类缓存若系列有）。
   - 分类缓存 `SetBasicFanIds`/`SetAddonFanIds`/`SortFansByMult` 只在 `CommonGameAlgorithm`：须 downcast，禁止对 `GetAlgorithm()` 基类指针直调（algorithm-short §9 / `G8_IFACE_ALGO_SERIES_CALL`）。
   - **禁止**自造 `RegisterAllFans` 等平行入口代替 `InitAlgorithm`（易漏掉 Algorithm::Init）。
   - 闸门：**G6** `G6_LOGIC_NO_INIT_ALGORITHM`；**G8** `G8_INITSTEP_NO_ADDNEXT` / `G8_ADDWALL_DOUBLE_COUNT`。
2. **创房 JSON 消费（强制）**：`LoadBoxJsonConfig` / `LoadGoldJsonConfig` 写在 Logic；**hld §3.1 每个 JSON key** 须 `contains`/`SafeGetJson*`（闸门 **G5** `G5_JSON_KEY_MISSING`；Init 默认 ≠ JSON 消费）；校验非法档位并打日志；通过 `GetSvrCfg()->SetXxx` 写入。
   - **禁止**把 `config.contains` / `SafeGetJson*` 塞进 `ServerConfig::InitConfigByBox`（见 `fw-mah-data-config-short` §3.4）。
   - JSON 类型用系列惯例（`nlohmann::json`），与框架其它系列一致。
3. **HandleMessage**：按协议 XYID **段**转发 Context（`lml_protocol::MLXY_*` + 玩法增量 XYID）。
4. **不属于**对局 Logic：进房 Enter、准备 Ready、大厅匹配等桌外阶段。
5. **禁止**在 `*_logic.h` 内嵌 `CmdId` / `kRequestId*Enter/Ready/…` 平行全家桶。
6. `DECLARE/IMPLEMENT_DYNAMICCREATE(GameLogic)` **只在**玩法 `game_logic.cpp`；禁止放进 `common_game_logic.cpp`。
7. 版本常量只在 `version/<id>.cpp`（勿放 common logic）。

## 2. 枚举 / 常量落点（define.h · 父类优先）

1. 框架 / `base_define` 已有 → **复用**。
2. 系列共享（**非番型 id**）→ `common_game_define.h`。
3. 玩法独有（错误码等）→ `game_define.h`。
4. **例外 · 番型 ID**：见 `fw-mah-fantype-short` §6（**调用方共置**）；**禁止**塞进 define.h。
5. 业务枚举**不进** `.proto`；proto 字段 `int32`。
6. XYID **只在** `.proto`；C++ 用生成枚举。

## 3. InitStep / InitSuits 硬点

1. **①** 无差异：`CreateStep<框架或 common Step>`。
2. **②** 有差异：才 `CreateStep<玩法差异 Step>`。已写 `Judge`/`Execute` 差异的类禁止再焊框架父类（闸门 **G8** `G8_INITSTEP_ORPHAN_OVERRIDE`）。
3. **禁止**为对称默认新建玩法空壳 Step 全家桶。
4. `InitStep*`：**首行** `DelAllStep()`；创建 Step 后须 `SetFirstStep` +（有结算环时）`SetResultStep`。
5. 用 `CreateStep<T>(gi)`，禁止手写 `new` + 手动 `AddStep` 再 `delete`。
6. 焊装须完整行牌环（Start→…→Result），禁只挂到 TakeFirst。
6b. **连边强制落地**：`CreateStep` 之后必须按焊装图调用 `AddNext` / `AddNexts`（例：`take->AddNexts(action, {play, hu, …})`）。
   - **禁止**只写注释「连边校验」或 `(void)step` 消告警交差。
   - 「脚手架已有」只表示类/文件骨架存在，**≠** 边已焊好、**≠** 可省略 `AddNext`。
   - 设计文案**禁止**写「连边…不重连」诱使跳过 API；应写「按焊装图 `AddNext`/`AddNexts`」。
   - 闸门：**G8** `G8_INITSTEP_NO_ADDNEXT`。
6d. **进 Action hub 必须带非空候选集 `{…}`（强制）**：任何进入 `ActionStep` 的边须 `AddNexts(action, {…})`，**第二参候选集非空且以焊装图为准**。
   - **禁止**裸 `AddNext(action)`（无 `cur_power_steps` → `DoActionEnd` 报 `next_action_step_ is nullptr`，流程卡住）。
   - **候选不必含 Play**：摸后/Joker 后常见 `{play, c_kong, t_kong, hu, wait}`；出牌后常见 `{next_take, pung, m_kong, chow, hu}`；吃碰后常见 `{play, c_kong, t_kong, wait}`——集合随边变化，闸门只拦「空集/裸 AddNext」，不钉死 Play。
   - 闸门：**G8** `G8_INITSTEP_BARE_ADDNEXT_ACTION`；设计焊装图同禁裸写法（design-detail check）。
6c. **开局链强制拆分（对齐框架开局链）**：`Start → Zhuang → Chip → (Joker?) → TakeFirst → …`
   - **禁止** `Start → Play` 并把定庄/骰子/洗牌/发牌/`SendJoker` 全塞进 `*com_start*`。
   - **`SendJoker` 只在 `JokerStep`（翻财神之后）**；Start 内调 `SendJoker` → FAIL（**G8** `G8_START_MEGA_STEP`）。
   - 玩法 `game_init.cpp` 缺 `Zhuang`/`Chip` CreateStep → **G8** `G8_INITSTEP_NO_OPENING_CHAIN`。
   - 有财神配置时必须焊 `JokerStep`（或系列等价翻财神 Step）。
7. Step 选型 / 最小重写见 `fw-mah-step-types-short`；签名见 `fw-mah-api-signatures-short`。
8. **`InitSuits`（强制）**：按 **本系列 spec 牌张构成**（数牌 + 风/箭/花等）组墙，`WallAll` 对齐总张数；`suit_count`/缺门只裁**数牌**；**禁止**无脑拷贝川麻「仅万条筒」。任务卡须把 BASE 牌张写进 Init 完成标准。
9. **`AddWallAll` 花色一一对应（强制 · 防双计）**：
   - 先 `SetWallAll(0)`；对每个入墙花色 **只**调用一次 `AddWallAll(该花色 DEF_*_COUNT)`（如万→`DEF_WAN_COUNT`，风→`DEF_FENG_COUNT`，箭→`DEF_JIAN_COUNT`）。
   - **禁止**在 `for (风, 箭)` 循环体内写 `AddWallAll(DEF_FENG_COUNT + DEF_JIAN_COUNT)`（会翻倍字牌墙数）。
   - `AddAllMah` / 刻杠组可按花色循环；**墙计数**与牌张循环解耦时，仍须「一花色一 COUNT」。
   - 完成后 `GetWallAll()`（或等价）须等于本系列 BASE 总量（例：完整墙 136；缺一门数牌后按 spec）。玩法具体张数写在 **xtemp/spec/hld**，本短卡只钉 API 习惯。

## 4. 反例（不合格）

- `*_logic.h` 内嵌 1001~1009 CmdId（含 Enter/Ready）+ 按该表路由 → 删除常量表；XYID 走 proto；Logic 从 OnGameStart 起。
- `InitConfigByBox(player_count, json)` 在 Config 内读完全部 CFG → 拆回：Config 只默认；Logic `LoadBoxJsonConfig` 解析。
