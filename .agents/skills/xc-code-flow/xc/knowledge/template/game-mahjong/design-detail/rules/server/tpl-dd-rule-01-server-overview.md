<!--
@xc.asset id: tpl-dd-rule-01-server-overview
@layer: tpl
@stage: dd
@profile: game-mahjong
@purpose: tpl-dd-rule-01-server-overview
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# game-mahjong 详细设计通则（逻辑 / server lane）

> 适用于 `design_server.md`（**默认 `--lane server`**）。客户端细则暂不强制。
> **只消费** `hld` 冻结表 + 落盘 proto；缺口回 `3-design-arch`，禁止在详细设计改 XYID/配置 key 名。
> **文件归属**：本文件为 **逻辑侧独占**（文件名含 `-server`）；跨端边界与"谁能改哪个文件"见 `tpl-dd-rule-00-file-ownership.md`。

### 契约消费（强制）

- **消息**：Context / 行牌时序 / HandleMessage 所用消息名 ⊆ `hld` **§4.1 消息冻结表** ∪ `lml_protocol` 骨架。
- **配置**：Config 全表必须 **覆盖** `hld` **§3.1 配置 key 冻结表**每一行；可增运行时-only 字段，但不得改冻结 key 名。
- **流程**：详细设计主流程阶段与 `hld` §5 对齐；消息全限定名一致。
- **上游自相矛盾 ⇒ blocked（强制）**：若 `hld` §5.1 与 §5.3 对同一消息职责矛盾（典型：把 `MsgEndGame` 标成整场大结算专用却又挂在中途胡事件上），**禁止照抄续写**；在 §14 blocked 写明并回 `3-design-arch`。`MsgEndGame`=当局结束（HC-A9）；胡事件用 `MsgHuEx`。
- **时序忠实（强制）**：详细设计行牌时序须对齐 `hld` §5.3（含 `MsgTakeFirst`/`MsgJoker`/`MsgEndGame` 相对顺序与分支语义）；状态机不得另造冲突顺序（例：状态机 CaiShen→TakeFirst，时序 TakeFirst→Joker）。
- **`MsgEndGame` 落笔口径（强制 · HC-A9）**：`Result` 内 **Settle 袋 → EndGame 尾包**。禁止详设写「仅大结算/整场专用/小局不发 EndGame」。整场出口另走系列/大厅。
- **手牌依赖阶段序（强制 · RC-HAND-STAGE-ORDER）**：hld/焊装中「从手牌选牌/选花色」阶段必须晚于发牌（`TakeFirst`）；禁止焊在发牌前（结构形例：`Chip→HuanZhang→TakeFirst`）。
- **轴 B 抄 hld（强制 · HC-G6）**：hld 写「未终局续打」时须 override `CheckIsEndGame`（及必要时 `GetTakeStep`）；禁止在 hld 已声明续打时仍写「胡后即终局 + HuChoose ①无override」。

0. **全模块总则（强制）**：①优先用父类 → ②继承重写差异 → ③最后才自己生成。
   适用于 Logic / Context / Init / Algorithm / FanType / Data / Config / Step / 协议 / define。
   落点表每行须能对应到 ① stub复用 / ② 差异覆写 / ③ common 或真增量自建；禁止跳过①②直接③。
1. **契约不可改**：`hld.md` 中的玩法 key、配置清单、协议 message/cmd、错误码只能消费/落地，不得改写。
2. **真实落点**：文件路径相对 bundle `code_root`（`.xflow/xc/xcodeDev/game-mahjong/server/Logic/mahjong_server`）或客户端约定仓；无证据则 blocked。
3. **禁改公共框架**：默认不改 `mah_frame` / 公共框架目录；玩法逻辑落在玩法层。
4. **禁止占位符**：不得保留 `TBD` / `待确认` / `?`；无法证实走 blocked。
5. **跨端一致**：同一协议字段、事件名、枚举在 `design_server.md` 与 `design_client.md` 命名一致。
6. **mermaid**：状态机 / 关键时序必须用 mermaid 表达。
7. **协议格式（优先章节 · 落实总则）**：须先给 `.proto` 落点——`package`、**XYID**、内嵌 **MSGID**、import。
   **标准**：`frameworks/.../base/fw-mah-protocol.md` + `fw-mah-protocol-lml.md` + `fw-mah-class-map.md`（**禁止**把 `game_gzmj/**/*.proto` 当设计必读）。
   **①②③**：① `lml_protocol` → ② 系列 proto → ③ 玩法 proto（可空）；业务枚举进 `*_define.h`。
   **增量强制**：复用 `lml_protocol.*`；禁平行全家桶与空 import；禁 Config/Settle 双份袋；禁「SeatInfo 语义袋」。
   hld 平行 cmd 表须**纠偏**，不得照抄进落点表。
8. **Context = 协议出口**：须写清 `Send*` / `FillMsg*` / `SendSceneOnRelink*`；**禁止**「仅缓存容器」。
   形态标准见后续写码短卡 `fw-mah-context-short`；设计章节用 `class-map` Context 行即可。
9. **系列分层（落实总则）**——见 `class-map` + §0：
   - 目录两层：`common_game/` + `<game>_server/`。
   - **③** 首款实装在 **`common_game`**，类名 **`CommonGame*`**（含 Data/Config/Logic/Context）；**①** server 默认空 stub（`Game*` / `<game>_server`）；**②** 仅真差异覆写。
     **禁止**首款把 Data/Config/Logic ③ 实装写成玩法名前缀类（如 `XuezhanServerData` / `HmjServerConfig`）。仅第二款或 L0 标明「玩法独有字段」才允许 `<game>_server` ③。
   - **禁止**双实装；落点表分栏：`common 实装(③)` / `server stub(①)` / `server 差异覆写(②)`。
   - **协议出口跟 proto 层（强制 · `fw-mah-context-short` §7）**：
     - **系列** `common_game/protocol`（如 `MsgSettleEx`/`MsgGameConfig`）→ `CommonGameContext` **默认** Fill+Send（`virtual`）；系列字段进 `CommonGameServerData`。
     - **玩法专属** `*_server/protocol` → `GameContext` 实装；**禁止** `common_game_context` include 玩法 `*.pb.h`。
     - **允许**特殊玩法对系列虚出口 ② override（common 已有默认实装；空转发不算②）。**禁止**「系列 proto + common LOG 虚桥 + 玩法独实装」。
     **组包形状**：结算扩展主袋等明细先落 Data（C++ 结构体）；`Send*` 宜瘦（如只带 `settle_kind`），内部 `GetSvrData()`→`FillMsg*`→发送。**禁止**「Result 拼好 proto 向量再传入 Context」。
   - **common Step → 出口调用链（强制）**：`CommonGameResultStep` 等 common 环件发**系列袋**时，直接 `GetContext()->SendSettleEx(...)`（命中 common 默认实装；玩法若 override 则多态）。发**玩法袋**时，**禁止** common `.cpp` 直接 include 玩法 `*.pb.h` / 直接调玩法具体发送实现——须：
     ① `CommonGameContext` 纯虚/`=0` + `GameContext` override；或
     ② 协变 `GetContext()` 返回 `GameContext*` 且 **仅玩法 server 内** Result 覆写调出口。
10. **番型标准写法（强制）**——形态对齐 `fw-mah-fantype-short`（勿点名 gzmj 路径）：
   - `CommonGameFanType` = 纯静态 `IsFanTypeXxx`；无副作用、无类内 static map 注册表。
   - 注册：`Init::AddFanType` → `GetFanMult>0` → `Algorithm::AddFan(...)`；由 **`InitAlgorithm`** 调用（Logic **禁** `RegisterAllFans` 代替）。
   - 倍数 `GetFanMult`；取高 `TestFan`；番 ID 用**本系列登记段**（禁表行号当 fan_id）。
   - **番型 ID / 路径 B `Get*FanId` 落点（调用方共置）**：系列共享原子番 → **`common_game_fan_type.h`**；组合番映射与 `TestFan` **同层**（`CommonGameAlgorithm::TestFan` 合成 → common；仅玩法 override 才落 `game_fan_type.h`）。
     **禁止**写入 `common_game_define.h` / `game_define.h`；**禁止** server 孤儿 `Get*`（声明了无人调用）。
   - **单一真相源**：禁止 `GameBaseFanTypeID`/`kGftid*` 与登记段 `kFT*` 双表；Init/Config/TestFan 必须同段。
   - **胡 vs 番**：`hu_type` 只用框架 `HuType`；**禁止** `HuTypeEx`/`kHtEx*` 列出爆头/财飘/杠爆等番名（那些是 fan_id）。
   - **焊装**：原子 `IsFanType*` ↔ `AddFanType`；组合番合成路径二选一（见 `fw-mah-fantype-short`）。
   - **判定质量**：档位精确 `==`；杠开须杠后摸证据（禁只比 `gang_level==1`）。
   - **Algorithm**：`NewFanFuncParams` 必须进 Hu/TestFan 路径；Init 登记组合番则 TestFan 须合成（禁「跳过合成」）；见 `fw-mah-algorithm-short`。
     **TestFan 互斥范围（强制 · `fw-mah-fan` §2.1）**：先收集全部命中，**仅**对互斥表声明的冲突组取高/裁剪。`InitFanType` 表与 TestFan 须同轨（优先 `CanCon`）；禁抄脚手架基础两两全家桶。禁止把「结构组 / FAN-037 整表 / `kStructuralFanPriority`」写成「命中只留最高」；未声明冲突的基础番可同时命中相乘。
   - **禁止** `InitDefaultRegistry`/`ResolveHighestFans` 当 common fan_type 主体。
11. **Data/Config 标准写法（强制）**——形态对齐 `fw-mah-data-config-short`：
   - 字段以 **`AutoProperty` / `AutoPropertyBySeat`** 为主；禁手写 Get/Set 袋。
   - **`ResetOffline`（RC-DATA-RESET-OFFLINE）**：重连入口只转基类；禁 `field_.clear(seat)`；局内规则态清零写 `ResetRound`（data-config §2.0b）。
   - **先对表父类再声明**：`BaseConfig` 已有（`base_score`/`max_mult`/`suit_count`…）→ 不重声明；人数走 `BaseData::PlayerCount`，禁 Config 平行 `player_count`。
   - `InitConfigByBox(int16_t)` / `ByGold` **只设默认**；创房 JSON 不进 Config。
   - Data≠Config；倍数 `SetFanMult`/`GetFanMult`；禁 Config 内嵌表行 kFanId 真相源。
   - **Data 声明按功能模块分块**（`fw-mah-data-config-short` §2.1）：按功能域分块、同模块相邻；§11.1 表须有「模块块」列；具体块随需求有则建、无则跳过。
   - **mah↔suit 派生比较（强制 · RC-TILE-SUIT / HC-G6）**：表行若把牌面花色与存储/协议 suit 比较，须钉 `GetSuit(mah)` 或 `mah/MAH_DIVIDED` **直接** `==` 该字段；**禁止**「0 基 +1」叙事或肯定式 `(…)+1 ==`（字段名随 SPEC，不写死玩法 API）。
12. **Logic 边界 + define（强制）**——形态对齐 `fw-mah-logic-short`：
   - 对局从 `OnGameStart` 起；编排含 `InitConfig*` → `Load*JsonConfig` → `SetPlayerCount` → `InitData` → `InitStep` → **`InitAlgorithm`** → `Start`。
   - 创房 JSON 解析/校验在 Logic；禁塞进 `ServerConfig::InitConfigByBox`。
   - Enter/Ready 不属于 Logic 主流程。
   - HandleMessage 按 lml+增量 XYID 段转 Context；禁 logic.h 内嵌 CmdId 全家桶。
   - 枚举：框架/`base_define` → `common_game_define.h` → `game_define.h`；**番型 ID 例外→`*_fan_type.h`**；禁业务 enum 进 proto。
   - InitStep：优先框架/common `Box*`；仅差异才玩法 Step。
   - **③新建 Step 身份（强制 · RC-STEP-IDENTITY / HC-G6）**：Step 全表「框架基类」为 `Step`/`StepBase`（框架无对应 `*Step`）时：① `GameStateEx` 以 `Init` 为哨兵、首阶段 **`Init+1`** 追加唯一枚举（玩法独有接 `common.Count`）；② FN/清单钉 `GetStateEnum`/`GetStateName`/`OnRelink` + Context Relink 出口；③ 禁写「①复用父类状态」。`GetStateName` 走 `GetExtendedGameStateString`（禁写死字面量；名表 `[0]=""`）。有独立 Recommend/Submit/Result 时 Relink 必须自有 `MsgRelinkOn*` + 一次 `SendScene`（禁委托 TakeFirst/Action 再拆包；禁 D 类中态冒充该阶段）。覆盖已有阶段仍继承 §1 框架基类。见 `fw-mah-step-types-short` §1.3。
   - **InitStep 连边（强制）**：焊装图 / FN 实现步骤必须写清 `AddNext`/`AddNexts` 调用意图（可对照 §3 边表）。
     **禁止**写「连边校验（脚手架已有，不重连）」——「脚手架已有」只指类文件骨架，**不**表示边已焊好；写码侧会误省略 `AddNext` 只留 `(void)step`。
     正确写法示例：`12. 按焊装图 AddNext/AddNexts：Start→Play；Take→AddNexts(Action,{…})；…`。
   - **进 Action hub（强制 · logic-short §3.6d）**：焊装图禁止裸 `AddNext(action)` **以及**两参直线边 `AddNext(src, action)`（阶段迁入 hub 同样无候选）；须写 `AddNexts(action, {…})`，**第二参非空且以边表为准**（摸后/Joker 后常见含 play；出牌后常见 `{next_take, pung,…}`——**不必固定含 Play**）。裸边 → `DoActionEnd` 空转（写码闸门 **G8** `G8_INITSTEP_BARE_ADDNEXT_ACTION`）。
   - **Step 类名跨文件一致（强制）**：`M-flow` Step 全表「类名」须与对应 `M-step-*.md`、焊装 `CreateStep<T>` **逐字相同**。`M-flow` **只由 W0 写**；零件波不得改、W3 不得回写。发现须 ①→② 时：零件文件保持与 W0 一致，或 **blocked 回主 Agent 重跑 W0**；禁止零件文件写「授权升级、不改原表」。
   - **delta 不得丢落 M-***（强制 · 闸门）**：`runtime/delta_*.md`「不得丢」表落点为 `M-flow` / `M-algorithm` 等时，对应 `design/server/M-*.md` 须含事实词；`§5` 等章节落点仍由 `check-hld` 验。无 `M-*` 行不拦。
   - **InitSuits / 组墙（强制）**：FN（通常 `FN-flow-0x` / InitData）实现步骤须写清——按花色 `AddWallAll(本花色 DEF_*_COUNT)` 各一次 + `WallAll` 对齐本玩法 BASE 总量；**禁止**只写「风箭入墙/136」却不钉 API 习惯。API 细则见 `fw-mah-logic-short` §3.8–3.9（**勿**把某玩法张数表抄进本通则）。
   - **Action / 权限 FN（强制 · `fw-mah-step-types-short` §3.1）**：
     - FN 符号必须是框架 `ActionStep` **已有虚函数**（如 `GetPowerAndCombs`、`DealTimeOutAction`、`DoActionEnd`）。
     - **禁止**发明 `FilterCombos`/`CollectActions`/`BuildPower`/`DispatchActions`/`OnNoResponse` 平行流水线（写码会落成无人调用的死方法）。**同理禁止**在 `ActionStep`/`CommonGameActionStep` 上新开 `JudgePung`/`JudgeKong`/`JudgeChow` 等单动作 Judge 方法——框架引擎调用的是各动作自己 Step 类的 `Judge()`（`PungStep::Judge`/`MKongStep::Judge`/…），挂在 Action 枢纽类上不在调用链上，写码后规则不会真正生效。
     - 只碰不吃 / 字牌不可吃 / 飘停 / 守庄 → 对应 `Chow`/`Pung`/… **`Judge` FN**，禁止塞进 Action「组合过滤」。
     - **SPEC→Judge（收敛 · 不写死玩法）**：SPEC **声明**的单动作限制（定缺/态/花色→碰/杠/吃等）→ 对应动作 **`Judge` FN**（或 Data 查询 + Judge）；**禁止**用出牌约束（Play/`must_que`）或胡前置（缺门才能胡）替代操作权。SPEC **未声明** → 可①复用，**禁止**脑补玩法惯例（见 `RC-POWER-LAYER` / step-types §3.1）。
     - **FN 类名/策略须与 Step 全表一致（强制 · RC-FN-STEP-MATCH）**：`### FN-* \`ClassName::Method\`` 的 `ClassName` 必须能在 `M-flow` Step 全表「类名」列查到，且该行「分层①②③」须是②/③；**禁止**给标①（纯框架复用）的类开 Judge FN——发现①/②矛盾时改 Step 全表（回 W0）或删 FN，二者只能选一，禁止两处各写各的。
     - **缺一色**：只写 `InitSuits` 去墙；**禁止**在 Action FN 写「缺一色去万/剔花色组合（保险层）」——墙无该花则无效且误分层。
   - **最小重写 / OnRelink（强制 · `fw-mah-step-types-short` §3）**：无玩法差异的 Step（含 HuChoose 仅「委托父类」）标 `①无override`，**禁止**为薄 `OnRelink`（只调 `SendSceneOnRelink*`）或空 `Execute` 再开 common 文件/FN。
   - **定财神 FN（强制 · `fw-mah-context-short` §7）**：步骤顺序必须是 **写入 BaseData Open/Jokers[/Ex] → `SendJoker` →（可选）中态**；禁止颠倒。Relink 揭晓后须嵌 `MsgJoker`。Data 字段先对表 BaseData（`fw-mah-data-config-short` §2.0），禁止平行「财神牌值/持财计数」当真相源。
   - **流局 / Take 迁移（强制 · `fw-mah-step-types-short` §3.2–3.3）**：流局条件写 `IsDrawn`/`CountWalls`+`DrawnCnt`；离开 Take 用 `ChangeNextStep`/`OnEndResult`。**禁止** FN 要求操作 Step 内 `JumpToStep(GameState::*)` 或平行「剩余可摸数」计数。
   - **结算计算方法 / Context 结算出口 FN**：`Calc*` 与 `SendSettleEx`（或等价）不得只写「骨架/空实现/实装见 xxx」；common 虚桥空体禁止交差。
13. **对局主流程 + Step 全表（强制 · 落 L1）**——形态对齐 `fw-mah-logic-short` + `fw-mah-step-types-short`：
   **落盘**：`design/server/M-flow.md`（+ 各 `M-step-*`）；**禁止**写进 `design_server.md`。
   - **主流程**必须写清开局编排链（§12 同序）+ 状态机 mermaid + 行牌时序（消息名对齐落盘 proto/lml）。
   - **Step 全表**每行：`StepKey` / 场景 / 框架基类 / 类名 / 路径 / 分层①②③ / 焊装 / **1 行摘要 + FN 锚点** / SPEC。
     摘要只写进/出要点；**实现步骤写在对应 `M-*.md` FN**，禁止把 5～15 行步骤塞进表格单元格。
   - **环件必齐**：Start（或等价开局）、Take、Play、Wait、Action（或等价多路）、Hu、Result；**有吃⇒Chi**；清单出现特色零件⇒CaiShen/Piao/Tan/GenZhuang/MixCard。
   - **禁止**只写到 TakeFirst；无差异行必须写「① CreateStep&lt;父类&gt;，无覆写」并在 FN 列写 `①无override`，不得省略行。
   - **动作行不得漏（强制 · RC-STEP-TABLE-ROW）**：`spec_*` 提到碰/杠/吃动作时，Step 全表**必须**有对应 StepKey 行（Pung/MKong·CKong·TKong/Chow）；漏行等价于漏写「①无override」，闸门 FAIL。玩法明确不支持吃（如血战麻将无吃）需写清「①禁用/不 CreateStep」，不算漏行。
   - **禁止**抄 `fw-mah-api-signatures-short` 签名全文或贴短卡正文；禁止在 L0/L1 写完整可编译 C++。
   - **框架基类列硬映射（强制 · `fw-mah-step-types-short`）**：§6「框架基类」必须与场景对表，禁止把分发/兄弟环基类填错：
     | StepKey | 框架基类（唯一合法） | 禁填 |
     | --- | --- | --- |
     | Chi / Chow | `ChowStep`（`com_chow.h`） | `ActionStep` |
     | HuChoose | `HuChooseStep`（`com_hu_choose.h`） | `HuStep` |
     | Pung | `PungStep` | — |
     | MKong/CKong/TKong | 对应三型 | 笼统 `KongStep` 当唯一基类且不说明三型 |
     | Action | `ActionStep` | — |
   - **Step 路径目录（强制）**：玩法/系列 Step 源文件路径写 **`…/common_game/com_game/`** 或 **`…/<game>_server/com_game/`**（与脚手架、`fw-mah-step-types-short` §4 Accessors 一致）。**禁止**自造 `common_game/steps/`、`common_game/step/` 等平行目录。
   - **焊装图**（publish §7）：`DelAllStep`→`CreateStep`×N→`SetFirst`/`SetResult`；**`CreateStep&lt;具体Step类&gt;` 须与 §6「类名」列逐字一致**（可拆多型：`CommonGameMKongStep` 等），**禁止**§6 写 `CommonGameXxxStep`、§7 却焊框架父类 `XxxStep`；说明文字勿写字面 `CreateStep&lt;T&gt;`（占位符会被闸门当类名）。
   - **杠三型焊装（强制）**：框架基类是 `MKongStep`/`CKongStep`/`TKongStep` 三型（`fw-mah-step-types-short`）。§7 须二选一写清：
     A) `CreateStep` **三次**（可对齐三型派生类名）；或
     B) 单壳类 + **显式焊装说明**（关键词：`一壳三型` / `三型同文件分别挂接` / `工厂挂三型`）。
     **禁止**只写一行 `CreateStep&lt;CommonGameKongStep&gt;` 却不说明如何挂明/暗/加杠三环。
   - **HuChoose 焊装与职责（强制 · 写死 · 权威）**——框架 `HuChooseStep` 是 **胡后路由枢纽**（`Hu → HuChoose → Result|Take`），**不是**「一炮多响选人」本身。
     **两条轴勿混**：
       - **轴 A 一响/多响**（`duo_xiang`）：同一张牌几家能胡 → 落 `Action`/`HuStep::TestHu`/`Judge*`（发权收集），**不**由 HuChoose 选人。落地组包仍在 Execute/`CheckHu`。
       - **轴 B 胡后终局/续打**：有人胡后走 `Result` 还是未胡座位继续 `Take`（川麻血战/血流典型）→ 落 `HuChooseStep::CheckIsEndGame`（及必要时 `GetTakeStep`/`GetResultStep`）。
     **「胡后即结算 / 不允许多次胡续打」≠ 可省略 HuChoose**——仍须焊环，只是常①走默认「任一已胡 → Result」。
     **禁止**再写模糊句「并入 Hu/Action、无独立环」来逃逸焊装（该逃逸口已废止）。

     | 玩法形态（轴 B 优先；轴 A 另栏） | §6 HuChoose 行 | CreateStep / 类名 | FN | 轴 A「谁胡」落点（非 HuChoose） |
     | --- | --- | --- | --- | --- |
     | **胡后即终局**（默认 `CheckIsEndGame`：任一已胡或墙尽 → Result；如杭麻） | **必须有** | `CreateStep<HuChooseStep>`；类名=`HuChooseStep`；路径=`mah_frame/.../com_hu_choose.*` | **①无override**；**禁止** `M-step-hu-choose` 开 FN；**禁止**玩法 `*HuChooseStep` 空文件 | 由 `duo_xiang`+Action 权重+`HuStep::Judge*`/`TestHu` 决定；单响时禁在 `JudgeDiscard` 再写平行「逆时针选首座」 |
     | **胡后可续打**（血战/血流等：须改 `CheckIsEndGame`/`GetTakeStep` 等） | **必须有** | 默认①不够时 → ②派生 `*HuChooseStep` | 仅对真差异开 **②/③** FN | 多响收集仍在 `HuStep::JudgeDiscard`/`TestHu`（`IsDuoXiang`）；落地标记归 Execute/`CheckHu`；与轴 B 正交，可单响+续打或多响+终局 |

     **硬禁止**：
     1. §6/§7 **漏** `CreateStep<*HuChoose*>`（胡后路由断）。
     2. HuChoose 框架基类填成 `HuStep`。
     3. 胡后即终局却建 `common_game_com_hu_choose.*` / 开「选取验证点」FN（与 Action① + Hu Judge 重复）。
     4. 正文写「不 CreateStep / 无 HuChoose 环」却又在别处 `CreateStep<HuChooseStep>`（自相矛盾）；或写「不允许多次胡所以不需要 HuChoose」。
     5. 只在 Action/Hu 文案写逆时针、焊装表无 HuChoose 行。
     6. 把「一炮多响」与「血战续摸」绑成同一条件（二者正交）。

   - **Hu × Algorithm 扩展 Params（强制 · 与①正交）**：系列若声明 `XxxFanFuncParams` + `NewFanFuncParams`，则
     - **发权 / 落地勿混**：`MakePower`→`Judge*`→**`TestHu`**（缺门/已胡/工厂判番/起胡）；`Execute`→**`CheckHu`**（记胡座、`MsgHuEx`）。**禁止**把缺门/发权资质写进 `CheckHu` 再让 `JudgeSelf`/`JudgeDiscard`/`JudgeRobKong` 改调它。
     - **禁止**合成一条 `HuStep::Judge`（或 `CommonGameHuStep::Judge`）当发权入口；须分 `JudgeSelf`/`JudgeDiscard`/`JudgeRobKong`，或只开 `TestHu`/`CheckHu`。
     - **禁止**在 `M-step-hu` 写「`TestHu` 沿用框架① / 保持①」交差（框架栈上 `TFanFuncParams` + `CountFanPoint` 会抹掉扩展字段与 `CalcFanPoint` 动态档）。`CheckHu` 保持①（父类 Execute 落地）可以，但**不能替代** `TestHu` ②。
     - 必须写清：**② override `TestHu`**（全程 `NewFanFuncParams`+`MakeFanFuncParams`，点数用 `TestFan`/`CalcFanPoint`）。`CheckHu` 仅当落地也要工厂/组包时才 ②；**禁止**只 ② `CheckHu`、`TestHu` 标①委托。
     - **轴 A（谁胡）以 spec/hld 为准，与轴 B 正交**：多响 / 单响是玩法口径，**不是**通则默认。
       - **仅当** spec/hld 明确「一炮单响 / `duo_xiang` 关」时，才强制 `SetDuoXiang(false)` 落 Logic（`LoadBoxJsonConfig`/`Reset`）或 Config 冻结表，**禁止**只写在 Action/HuChoose 散文。
       - **若** spec/hld 为一炮多响（如血战主路径），保持框架多响基线；**禁止** L0 纠偏把「必须 `SetDuoXiang(false)`」写成玩法默认单响；**禁止**无条件当主口径。冻结位可以写「仅当单响才调用」，但不得把主路径改成单响。
     - Result 权威结算时：Hu 侧 `CalcWinLost` 须标明空收敛/不写分，禁止「CalcWinLost 沿用①」与 Result 双算并存无说明。
   - **特色零件形态（强制 · 二选一）**：每条特色 Step（Piao/Tan/GenZhuang/ShiFeng/ShouZhuang/…）须标明
     `真环件`（补状态机转移边 + Init 挂接 + 进出邻 Step）或 `钩子/非环`（在 Play/Chow/Pung/Action 内更新 Data + **按 `fw-mah-mid-state-short` 选型发包**，**可不** `CreateStep` 入主环，但 §6 行仍保留并写「钩子」）。禁止只写「Play 转入后回 Action」却既无边也无钩子说明。
     **钩子发包口径（强制）**：钩子**禁止**默认一律 `SendGameState`。须按 hld 中态分类：
     - **D 类**（行牌 UI 进度，且无法从牌面推出）→ 才 `SendGameState` / 写入中态快照袋；
     - **C 类**（全局规则态，如规则切换后的权限裁剪）→ `MsgPower`（及骨架 `MsgPlayS`/`OutMah` 等），**禁止**把 C 类塞进中态快照袋；
     - **B 类**（轻提示）→ `MsgNotifyInfo` / `MsgActionNotify`；
     - **E 类**（按座限制）→ `MsgPlayLmts`；
     - **A 类**（结果标记）→ 结算袋，不进行牌中态袋。
     Context 侧发包增量另遵 `fw-mah-context-short` §7（统一出口优先 / 空转发不算② / 状态先落 Data）。
     特色表/Play 钩子方案若同一特色既写「权限裁剪/规则态」又写中态快照袋且未点明另有 D 类字段 → 视为跨类混用，须改掉。
   - 下游 task Step 零件与焊装卡**唯一来源**为本表+焊装图；design 未列的 Step 不得在 task 发明。
14. **短卡引用边界**：design 引用 `frameworks/.../base/mahs/*-short` 的**选型结论**；写码细则留给 `6-code-implement`。
    闸门：`py -3 .xflow/xc/tools/design-detail/tool-dd-check-design-md.py --module-dir …`（转发本 profile `scripts/tpl-dd-script-check-design-md.py`）。
15. **全模块增量清单（强制 · 落 L1，不进 L0 索引）**——每张表必须分清「已有 / 新增」与「①复用 / ②继承重写 / ③新建」：
   **落盘**：对应 `design/server/M-*.md`；冻结名号以 hld / `l0_from_hld.md` 为准，**禁止**整表抄回 `design_server.md`。
   - **统一列语义**：`来源`=`框架已有` | `父类已有` | `系列新增` | `玩法新增`；`策略`=`①复用` | `②override` | `③新建`；另给路径/类名与摘要。
     **FN 锚点只挂 ②/③**：① 行写 `①无override` 或 `①父类覆盖：<SPEC-id>`，**禁止**给 ① 再挂 `FN-…` 号（含「①复用验证点」伪装）。详见 §15b。
   - **Config 项全表**（`M-data-config` / `fw-mah-data-config-short`）：以 `hld` §3.1 冻结表为底逐 key 展开；**JSON key / proto 字段名必须逐字复制**，禁止另起一名（含加/去 `is_`、改 snake 分段）。父类已有→①禁再声明；真增量→③ AutoProperty；人数→Data；表中加列「hld §3.1」勾选覆盖。
   - **Data 字段全表**（`M-data-config`）：运行时字段同上；跨局语义写清；表含**模块块**列并按 `fw-mah-data-config-short` §2.1 排序。
     **覆盖强制**：中态快照 / Relink 字段、`MakeFanFuncParams` 扩展、结算附加项所需标记等凡设计用到，必须有对应 AutoProperty（或明确「胡时实时统计、不落库」）。
     **一人一胡（强制）**：spec/hld 已声明「一人一胡 / 至多胡一次 / 胡后退出摸打」时，Data 用途列**禁止**写成「可多次胡」（除非 spec 明确血流）。`already_hu_` 表示该座本局至多胡一次。
     **禁止复合语义挤一个 int**：多语义（状态+目标牌、from/to/count 等）须拆字段或结构体/BySeat 容器。
   - **Algorithm API 全表**（`fw-mah-algorithm-short`）：至少覆盖 `MakeFanFuncParams` / `NewFanFuncParams` / `SetBasicFanIds`·`SetAddonFanIds`·`SortFansByMult` / `TestFan`（若需）/ 听胡拆牌委托；每行标明 ①父类已有直接用、②common override、③真新建；**禁止** server 双实装整套引擎；听胡拆牌默认①委托基类。
     若番型表存在大量组合 fanid（杠飘/七客等），`TestFan`/大体方案须给**合成伪代码**（**声明冲突组**取高 → 合成一条组合 fan → 跨组规则），禁止只写「同组取高」，更禁止把结构组/FAN-037 **整表**当一组只留最高。
   - **FanType 全表**：每个番 → 已有判定复用 or 新增 `IsFanType*`；注册走 Init→AddFan；策略①②③分清；**fan_id 枚举落点写 `*_fan_type.h`**；**枚举名/数值以 hld §6 冻结表为准，禁止重分配**。同构 `IsFanType*` **合并为 ≤12 条 FN**（共用步骤模板 + 差异列），禁止一潘一条长 FN。
   - **Context API 全表**：每个 `Send*`/`Fill*`/`Relink*` → ①复用父类 / ②override / ③新建（玩法袋出口遵守 §9 分层；选型原则见 `fw-mah-context-short` §7）。**方法名跟冻结 Msg 逐字**：协议有 `MsgGameState` 则 `FillMsgGameState`，**禁止**自造 `FillMsgMidState`。
   - **define / 枚举全表**：框架·base_define 已有→①；系列非番型→③于 `common_game_define`；玩法非番型→③于 `game_define`；**番型 ID 行落点必须是 `*_fan_type.h`**；禁进 proto。
   - **Logic / Init 差异点表**：相对父类要 override 或新建的方法清单（如 `LoadBoxJsonConfig`、`InitStep`、`HandleMessage` 段路由）；无差异写「①空 stub / 无 override」。
   - **结算章**：关键公式须附**至少 1 条数值例**（底分×牌型×牢档×附加项）；含糊口径（如「放铳双倍」）必须可算。
     **`max_mult`（强制）**：仅当 `hld` §3.1 / `MsgGameConfig`（或等价冻结表）**含** `max_mult` 时，才写得分封顶/clamp 点；**若冻结表无此 key** → 写「无得分封顶 / 不 clamp」，最多注明「父类 `BaseConfig::max_mult` ①未启用、不重声明」，**禁止**臆造 `SetMaxMult` 玩法主路径或 `point>max_mult` 截断，也禁止伪引「hld §3.1 `max_mult` 冻结行」。
     **局终编排（强制 · RC-SETTLE-ASSEMBLE）**：分项只落明细；加总后一次总分封顶再 `SetWinLost`。**禁止**分项 `AddWinLost`/`SetWinLost`、禁止分项各自 clamp、禁止先 `SetWinLost` 再加分项。`CalcFanPoint(..., max_mult)` 是番倍钳制，不是总分 cap。见 `fw-mah-settle` §4。
     **轴例外（强制 · RC-SETTLE-AXIS）**：冻结轴下声明不成立的分项须在落地函数显式分支；无轴声明不脑补。见 `fw-mah-settle` §5。
     **协议出口落点（跟 proto 层 · 全量）**：凡 `MsgGameConfig` / `MsgGameState` / `MsgSettleEx` / `MsgRelinkOn*` 等增量袋——**message 在 `common_game/protocol` → `CommonGameContext` 默认 Fill+Send（声明 `virtual`）；仅在 `*_server/protocol` → 实装 `GameContext`（common 宜 `=0`）**。禁止「系列 proto + common LOG 虚桥 + 玩法独实装」。**允许**特殊玩法在 `GameContext` ② override 同名虚方法（common 已有默认实装；空转发不算②）。Result 只 `CalcWinLost` + 调 `SendSettleEx`；Step 全表 **禁止**把 `FillMsgSettleEx` 挂成 `*ResultStep` 方法。详见 `fw-mah-context-short` §7。
     **数值例合法性（强制）**：例中的胡/放铳座位关系必须服从**同文档** Hu/权限规则（如已写「闲家间禁放铳」，则禁止举例「闲 A 放铳闲 B」）。数值例是可执行规格，不是装饰。
   - 模块落点总表（publish §4）每行也须能勾到上述某张增量清单；缺任一强制表 ⇒ 闸门失败。

15b. **模块函数蓝图 L1（强制 · 方案 A）**——人审与写码需求正文；逻辑侧必须落盘目录拆分。

   **人机同文（强制 · 单真源）**——**不**另写第二份详设。每个 `design/server/M-*.md` 必须按稳定标题分层（模板见 `publish/server/tpl-dd-pub-server-module.md`）：

   | 节 | 标题（字面 · 闸门按字面识别） | 读者 | 预算 / 硬约束 |
   | --- | --- | --- | --- |
   | §0 | `## 0. 人读摘要` | 人通读 / 评审 | **≤15 行**正文；含职责 + 相对框架差异；**禁止** `### FN-*` 实现步骤 |
   | §1 | `## 1. 清单` | 人扫 + AI 索引 | 模块范围 + Step/API/字段/FN 索引表；① 不展开步骤；**禁止**自拟成 `## 模块范围` / `## FN 列表` 顶替本标题 |
   | §2 | `## 2. 函数蓝图` | AI / task / 写码 | 有 ②/③ FN 时**必须**用本标题；仅 ②/③ 的 `### FN-*`（5～15 行步骤） |
   | §3 | `## 3. 禁令与闸门锚点`（可选） | 双方 | 本模块真约束 ≤8 条；禁贴短卡/通则全文 |

   **生成顺序（强制）**：先写 §0 → 再 §1 → 最后 §2（§3 按需）。§0 与 §2 冲突时，先改业务口径（§0）再回改 FN。
   **切片约定**：人审/通读只加载各模块 §0（+ `M-flow` 图与 `M-settle` 例）；写码只加载目标模块 §1+§2 相关 FN。
   **① 全复用模块**（如胡后即终局的 HuChoose）：§0 ≤15 行写清「要焊 / 无 FN / 指针」；§1 仅 Step 表 +「无 FN」；**禁止**长篇轴对照/川麻教学（短表可留）；§2 省略；全文件 ≤60 行（闸门硬拦）。
   **单一叙述点（强制）**：HuChoose 轴 A/B 长文只落 `M-step-hu-choose`（+ `M-flow` 焊装一行）；结算总公式/数值例只落 `M-settle`；其他模块只写指针，禁止复述。
   **伪代码可执行（强制）**：FN / TestFan 步骤里出现的助手名（`Get*` / `Pick*` / `*Of` 等）必须在**同文件**已声明（清单/内部辅助/FN），禁止悬空发明名。
   **番型枚举（强制）**：`kFT…=数值` 以 **hld §6** 为唯一冻结源；`M-fantype` 只复述/落地，禁止重分配或写「详设分配」。
   **API 别名（强制）**：FN 标题方法名禁止用框架错名（`OnEnd`→`End`、`OnActionEnd`→`DoActionEnd`、`RegisterAllFans`→`InitAlgorithm` 等，见 `fw-mah-api-signatures-short`）。

   **两层分工**：
   - **L0**（`design_server.md`）：**纯索引**——范围/依赖 + 契约指针（hld / `l0_from_hld.md`）+ `design/server/` 模块表 + 短纠偏/blocked + ①父类覆盖。
     **模块表（强制）**：只索引波次已宣告的 `M-*`，且文件必须已落盘。换张/定缺 FN 落 `M-flow`，**禁止**另造 `M-step-huan-zhang` / `M-step-ding-que`（波次无此 unit）。
     **禁止**在本文件展开消息全表、Config 全表、Step 全表、主流程 mermaid、FN 步骤、长纠偏散文。
     **禁止**写**写码/交付排期**（P0-a…P0-g、Txxx 批次）——权威在 `5-task` → `task_server.md`。
     **blocked 继承（强制）**：`spec_check_report`「待确认/待答复」与 hld「产品未决/参数化预留」须落入 L0 §5 blocked（可参数化预留，**禁止**静默丢掉翻财神墩数、创房档位等产品拍板项）。
     `design/server/README`「阅读顺序」= **先各 `M-*` 的 §0**，再按需下钻 §1/§2；**≠** task 排期。
   - **L1**（`design/server/M-*.md`）：§0 人读摘要 + §1 清单真源 + §2 函数条目；每条 FN **5～15 行实现步骤**（编号列表或伪代码）。
     Step 全表 / InitStep 焊装 / 主流程 mermaid → **`M-flow.md`**（可与各 `M-step-*` 交叉引用）；Data/Config 全表 → `M-data-config.md`；发包 → `M-context.md`。

   **产物目录（强制 · 区分逻辑 / 客户端）**：

   ```text
   .xflow/xc/xtemp/<module>/
     design_server.md                 # L0 模块索引（薄；链到 design/server/）
     runtime/scaffold/l0_from_hld.md  # 冻结表投影（脚本；勿手抄进 L0）
     design/
       server/                        # 逻辑 L1（本阶段强制）
         README.md                    # 模块清单与阅读顺序
         code_tree.md                 # 预期 code_root 源码目录树（.h/.cpp 落点）
         M-context.md
         M-flow.md                    # 含环件/焊装/主流程（原厚 L0 清单迁此）
         M-step-<StepKey>.md
         M-algorithm.md
         M-fantype.md
         M-data-config.md
         M-settle.md
         …（按需；无内容模块可省略，但 README 须注明「无 / ①全复用」）
       client/
         README.md
   ```

   - **逻辑**：`design/server/**` 为 L1 真源；`design_server.md` 只做模块索引，**禁止**把全部 FN/清单正文堆回单文件。
   - **客户端**：仅预留 `design/client/README.md`；函数级客户端设计后置，不阻断 server lane。
   - 编排开始时须创建上述目录（可用 tools `ensure_design_dirs.py` + `scaffold_l0_from_hld.py`）。

   **模块划分（对齐 `spec_*`）**：

   | 模块 ID | 落盘文件（逻辑） | 主要 SPEC | L1 要求 |
   | --- | --- | --- | --- |
   | `M-protocol` | （hld §4.1 / scaffold） | 消息相关 | 否；Send/Fill 进 M-context |
   | `M-context` | `design/server/M-context.md` | 发包 | 每个新增/override 的 `Send*`/`Fill*` |
   | `M-flow` | `design/server/M-flow.md` | FLOW / BASE 开局 | `OnGameStart` + **Step全表/焊装/mermaid** |
   | `M-step-*` | `design/server/M-step-<key>.md` | OP / HU / FLOW | **仅**每个②/③ 虚函数开 FN；① 在 Step 表写「①无override」，**不开** FN 蓝图 |
   | `M-algorithm` | `design/server/M-algorithm.md` | HU / FAN 合成 | 真增量 API（① 委托不进 FN 块） |
   | `M-fantype` | `design/server/M-fantype.md` | FAN-* | 按组；同构模板+差异表 |
   | `M-data-config` | `design/server/M-data-config.md` | CFG / BASE | Reset / InitConfig / LoadJson / 字段全表 |
   | `M-settle` | `design/server/M-settle.md` | SETTLE-* | CalcWinLost、承包/跟庄等 |
   | `M-define` | `code_tree` / fantype.h | 枚举 | 番 ID 落 fan_type.h |

   **`code_tree.md`（强制）**：列出本玩法相对 `code_root` 将新增/覆写的目录与文件（`common_game/`、`<game>_server/`、`com_game/`、`protocol/` 等），与 L1 路径列一致；**不是**生成业务源码，只是设计期目录清单。

   **① 禁止独立 FN 蓝图（强制 · 权威收口）**：

   | 允许 | 禁止 |
   | --- | --- |
   | Step/API 清单行标 `①复用` + 摘要写「①无override」 | 为 ① 方法开 `### FN-…` 块（含标题/策略写「①复用验证点」） |
   | SPEC 用 `①父类覆盖：HU-002, OP-019`（模块 md 或 L0 §15） | 用「验证点 FN」复述父类 `GetPowerAndCombs` / `GetConActionWeight` / `GetSeatWeight` 等无差异实现 |
   | 真有跨动作差异 → 策略改 **②** 再开 FN | 策略列写①却带实现步骤、诱导 task/写码 override |

   典型反例（杭麻复发）：`ActionStep::GetPowerAndCombs` / `GetConActionWeight` / `GetSeatWeight` 语义已由框架 + `SetDuoXiang(false)` 覆盖 → **只在 Step 表标①**；唯一应开 FN 的常是 `DealTimeOutAction`（②）。

   **函数条目强制模板**（标题须可被闸门/export 解析；**仅 ②/③**）：

   ```markdown
   ### FN-<module>-<nn> `ClassName::MethodName`

   | 项 | 内容 |
   | --- | --- |
   | 路径 | `…/xxx.cpp` |
   | 策略 | ②override / ③新建 |
   | 签名意图 | 入参/返回语义（不必抄短卡类型全文） |
   | SPEC | HU-005, HU-006 |
   | 调用 | 被谁调 / 调谁 |
   | ①②③依据 | 为何不能① |

   **实现步骤**：
   1. …
   （5～15 行）
   ```

   **硬约束**：
   - 禁止完整可编译 C++；禁止粘贴 `*-short` / `fw-mah-api-signatures-short` 全文。
   - 消息名/配置 key 必须与 `hld` 冻结表一字不差。
   - 权限/发包步骤必须落在 Judge / Context 等正确层（对齐 `fw-mah-step-types-short` / `fw-mah-context-short`）。
   - 同构函数可合并（如一批 `IsFanType*` 共用步骤模板 + 差异列）；**`M-fantype` ② FN 条数 ≤12**；禁止 61 番各写重复长文。
   - **`### FN-*` 策略列只许 ②/③**；出现「①复用 / ①复用验证点」⇒ FAIL（改清单行或升为真 ②）。
   - `spec_index` 硬前缀（默认 `HU`/`SETTLE`/`FAN`/`OP`/`CFG`）每条须挂到 ≥1 个 **②/③** FN 的 SPEC 列，或显式写「①父类覆盖：`<SPEC-id>`」（可写在模块 md 或 `design_server.md` §15）。**禁止**为挂 SPEC 而伪造 ① FN。
   - 下游 task **必须**引用 `设计锚点: FN-…`（仅 ②/③）；写码 ctx 从 `design/server/**` 对应 FN 块切片，禁止任务发明 design 没有的业务分支。

   **编排建议**：`ensure_design_dirs` → `scaffold_l0_from_hld`（投影冻结表，**勿抄进 L0**）→ 写**薄索引** `design_server.md` → 按模块写 `design/server/M-*.md`（`M-flow` 承接环件/焊装/mermaid；优先 Hu / Result / Fan / Action）→ 填 `code_tree.md` → 跑 `check_design_md`。
   **与 task**：本节点不排 Txxx；写码先后一律留给 `5-task`（`ID确认→proto→define/data/config→Context→Logic/Fan→Step→焊装→CMake→冒烟`）。

16. **复盘成因卡（生成时自检 · 强制）**——下列问题曾在杭麻详细设计复审出现，生成时必须按右列约束自检，闸门也会抽查：

| 症状 | 成因（skill/生成侧） | 硬约束（写进本文哪条） |
| --- | --- | --- |
| common Result 调系列 `SendSettleEx` 却只标 GameContext / common LOG 虚桥 | 未把系列袋默认 Fill+Send 落 CommonGameContext（玩法可再 override） | §9 / §15 proto-layer |
| 结算数值例与胡权限矛盾 | 数值例当「展示文案」随手编，未回抠 §6 Hu 合法域 | §15 数值例合法性 |
| 杠只焊一个 CreateStep | 把「三型同文件」误当成「焊装一次即可」，忽略框架三环 | §13 杠三型焊装 |
| 一炮多响/单响无 HuChoose 焊装 | 把「选人」和「胡后路由」混为一谈，漏 CreateStep | §13 HuChoose 写死表 |
| 一炮单响却写「无独立环」+ 又焊基类 / 或开 HuChoose FN | 旧逃逸口「并入无环」未废；①做成验证点 FN | §13 HuChoose 写死表 / §15b |
| L0 纠偏写成单响、M-flow/spec 仍是多响 | 通则卫生句「必须 `SetDuoXiang(false)`」被当成玩法默认；L0 未对照 spec | §13 轴 A 条件句；闸门 L0↔M-flow |
| code_tree 把 `SetDuoXiang(false)` 写成轴 A 单响落点 | 冻结位字面被当 Logic 交付 | §13 轴 A；闸门 code_tree |
| L0 索引 `M-step-huan-zhang` 等未落盘/未宣告文件 | 把换张/定缺当成独立波次 unit | §15b L0 模块表 |
| 一人一胡却写 Data「可多次胡」 | 把续打（多人轮流胡）写成同一人可多次胡 | §15 Data |
| 胡发权写成合成 `HuStep::Judge` | 把 JudgeSelf/Discard/RobKong 或 TestHu 收成一条 | §13 Hu 发权 |
| 一潘一条 `IsFanType*` 长 FN | 未按同构合并 | §15b 同构合并 |
| 有 `MsgGameState` 却 `FillMsgMidState` | D 类快照另起同义袋 | §15 Context / mid-state-short |
| 首款 Data/Config ③ 写成玩法名前缀类 | 把「本玩法」直觉落到 `<game>_server`，未守首款 `CommonGame*` | §9 系列分层 |
| 多语义塞进一个 int 状态 | Data 表求省事，复合语义未拆字段 | §15 Data 禁止复合 int |
| Chi 框架基类写成 `ActionStep` | 短卡曾缺吃行；把「多路分发」基类套到吃环 | §13 硬映射 + `fw-mah-step-types-short` |
| HuChoose 框架基类写成 `HuStep` | 短卡曾缺 HuChoose；与胡环基类混用 | §13 硬映射 + `fw-mah-step-types-short` |
| Step 路径写成 `common_game/steps/` | 自造目录，未跟脚手架 `com_game/` | §13 路径目录 |
| C 类规则态钩子误绑中态快照袋 | 未按 `fw-mah-mid-state-short` 分型，把规则态当 UI 进度 | §13 钩子发包口径 |
| 同构空壳 `Send*` / 空转发标成② | 把业务语义命名当成须新建 Context API；忽略统一出口与①②③原则 | `fw-mah-context-short` §7 / §15 Context |
| 结算袋 `Send*` 吃 proto 嵌套向量 | 把组包前置到 Result，pb 渗进逻辑层 | §9 组包形状 / `fw-mah-context-short` §7 |
| Step 全表把 `FillMsgSettleEx` 挂 Result | 把玩法袋 Fill 误当成 Result 方法 | §15 结算章落点 |
| 冻结表无 `max_mult` 仍写 clamp / 伪引 hld | 通则旧句「clamp 点写清」被当成必写封顶 | §15 `max_mult` |
| 分项 `AddWinLost` / 先总分封顶再加附加项 | 把 `CalcFanPoint` 当总分 cap；分项各自入账 | §15 局终编排 / `RC-SETTLE-ASSEMBLE` |
| L0 blocked 丢掉 spec 待确认 | 再生时只留「无契约冲突」空话 | §15b blocked 继承 |
| `M-*` 缺 `## 0. 人读摘要` 或 §0 塞 FN | 只写零件、无人读入口；或人读/AI 两份漂移 | §15b 人机同文 |
| `M-*` 用 `## 模块范围`/`## FN 列表` 顶替 `## 1. 清单`/`## 2. 函数蓝图` | 标题漂移 → 切片/闸门失效 | §15b 标题字面 |
| ①全复用模块写川麻对照长文 | 把教学写进 L1，挤占人读/生成预算 | §15b ①模块预算 |
| HuChoose/结算公式跨模块复述 | 多真源叙述，改一处漏多处 | §15b 单一叙述点 |
| TestFan 伪代码用未定义 `XxxOf`/`Pick*` | 详设「细」但写码仍猜 | §15b 伪代码可执行 |
| `M-fantype` 重分配 fan_id / 详设分配 | 与 hld §6 双真源 | §15b 番型枚举 + hld |
| L0 只有空话、无 FN 步骤 | 把实现细节留给 task/写码猜 | §15b 模块函数蓝图 |
| ① 方法开「复用验证点」FN（如 GetPowerAndCombs） | 想钉 SPEC/G10 钩子名，却把 ① 做成写码蓝图 | §15b ①禁止独立 FN |
| task 发明 design 没有的分支 | 任务卡当需求正文 | §15b + task 设计锚点 |
| SPEC 有单动作限制（定缺/态等），碰杠却①全复用或只写 Play/Hu | 把「出牌/胡缺门」当成操作权；或无 SPEC 脑补 / 有 SPEC 漏 Judge | §12 Action SPEC→Judge / `RC-POWER-LAYER` |
| mah↔suit 比较不钉编码或写 `+1`/「0 基」 | 双坐标系 | §11 Data / `RC-TILE-SUIT` / HC-G6 |
| ③新建 Step 不扩 `GameStateEx` / 不写 `GetStateEnum`·`OnRelink` | `AddStep` 同 key 覆盖；重连 `false` | §12 / `RC-STEP-IDENTITY` |
| TestFan 把结构组/FAN-037 整表当「只留最高」 | 把入桶标签/明细表误当成互斥表 | §10 Algorithm / `fw-mah-fan` §2.1 |
