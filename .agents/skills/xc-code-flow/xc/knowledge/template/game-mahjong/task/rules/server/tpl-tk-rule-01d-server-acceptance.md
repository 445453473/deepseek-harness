<!--
@xc.asset id: tpl-tk-rule-01d-server-acceptance
@layer: tpl
@stage: tk
@profile: game-mahjong
@purpose: Context/分层/零件/番/Data/覆盖/CMake acceptance (split from 01)
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# Context / 分层 / 零件验收（lane=server）

> 从 `tpl-tk-rule-01` 拆出，§ 编号保留（§3–§5.5）。总则 / 排期 / 粒度 / 清单自检仍读 `tpl-tk-rule-01-server-hard-constraints.md`。

## 3. Context 硬验收（相对 `fw-mah-context-short`）

`common_game_context` / 玩法 `game_context` **不是**「牌墙/座位/骰子缓存容器」。

完成标准**必须**对齐协议出口职责（可分多卡，但缺一不可在清单中出现）：

1. 继承 `BaseContext`；提供类型安全的 `GetSvrData` / `GetSvrCfg`（或系列宏）
2. `#include` 对应 `*_protocol.pb.h`
3. **重连**：`SendSceneOnRelink*` 族（至少覆盖设计所列阶段；见 `fw-mah-context-short`）
4. **主动发包**：`SendXxx` / `FillMsgXxx`（Notify/Deal/Hu/Settle/Action 等由设计列出者）
5. Step 只调 `GetContext()->SendXxx()`，Context 内组包发送
6. **发包增量选型**对齐 `fw-mah-context-short` §7（统一出口优先 / 空转发不算② / Fill 读 Data、Send 宜瘦）；结算扩展袋验收应体现「明细落 Data + 瘦 Send」，**禁止**要求 Step 传入 proto 嵌套类型向量
7. **系列新增袋出口（闸门硬拦）**：设计/协议为系列新增、带独立 MSGID 的 S→C 袋，清单必须有 **P0** `Send*`/`Fill*` **实现卡**（`.cpp` 完成标准点名符号）。禁止只挂 Context 契约、只写签名、或只挂 P1 中态/边界核对卡交差（rules/01 §0.1b）

**禁止**的完成标准表述（曾导致杭麻 T003 写歪）：

- 「仅运行时上下文容器，不含状态机判定」且**不提** Send/Fill/Relink
- 只验收「牌墙引用、座位轮次、骰子缓存」
- 约束写「对照 game_gzmj/.../common_game_context.*」当必读路径
- 完成标准把「空转发父类」或「仅为语义拆同构 Send*」写成必做项（违反 `fw-mah-context-short` §7）

> 根因：design 写成缓存容器 → task 照抄 → implementer 生成无发包 API 的类；Step 却调不存在的 Send*。按 `fw-mah-context-short` 纠偏。

## 4. 系列分层任务（首款：③写 common + ① server stub + ②差异覆写）

落实 §0 总则 + `fw-mah-stub-layer-short` / `fw-mah-inherit-priority-short`：

| 层 | 对应总则 | 首款新建系列时任务形态 |
| --- | --- | --- |
| `common_game/` | ③ 自建实装（系列爸爸） | **P0 实装卡**：Logic/Init/Context/Algorithm/**FanType**/Data/Config |
| `common_game/com_game/` | ③ Step 零件 | **仅** `com_*_step.*`（及 `*_com_base` / include）；**禁**把 Logic/Init 写进此目录 |
| `<game>_server/` | ① 用父类 | **默认 stub 卡**；`game_logic` 另含 `DYNAMICCREATE` + 子系统持有 |
| `<game>_server/com_game/` | ② 继承重写 | **仅差异覆写卡**；禁止为每个 Box* 再复制完整 `.cpp` |

**脚手架路径硬映射（强制 · 闸门拦）**——与 `fw-mah-step-types-short` / design-detail 闸门同口径：

| 模块 | 主行 path 必须 | 禁止（高发误填） |
| --- | --- | --- |
| Logic / Init | `common_game/common_game_logic.*` / `common_game_init.*` | `common_game/com_game/common_game_logic\|init.*` |
| Step | `common_game/com_game/com_*_step.*` | 自造 `common_game/steps/`、`common_game/step/` |
| Chi / Chow | 框架基类 **`ChowStep`** | 基类填 `ActionStep` |
| HuChoose | 框架基类 **`HuChooseStep`** | 基类填 `HuStep` |
| stub Data / Config | `<game>_server/server_data.h` / `server_config.h` | `game_server_data.*` / `game_server_config.*`（非脚手架名） |

**首款必出 stub 卡**（完成标准必须是空派生 `class GameXxx : public CommonGameXxx {};`）：

| stub | 路径示例 |
| --- | --- |
| GameAlgorithm | `<game>_server/game_algorithm.h` |
| GameContext | `<game>_server/game_context.h` |
| GameInit | `<game>_server/game_init.h`（头文件 stub；**首款 InitStep/AddFanType 焊在 `common_game_init.cpp`**，玩法 `.cpp` 默认 ① 转父类） |
| GameFanType | `<game>_server/game_fan_type.h` |
| ServerData | `<game>_server/server_data.h` |
| ServerConfig | `<game>_server/server_config.h` |

**禁止**：

1. 对同一组件同时派「common 完整实现」+「server 完整覆写」两张实装卡（双实装）。**含 InitStep/AddFanType：common_game_init.cpp 已焊 CreateStep 时，禁止再在 `<game>_server/game_init.cpp` 焊一套。**
2. stub 卡的完成标准写成「实现某某业务逻辑」。
3. 把单玩法 cmd 常量表任务放进 `common_game_logic`（XYID 属 `.proto`；C++ 用 pb 枚举）。
4. 「先只建空 common、以后再合并」——首款可运行逻辑必须在 common 任务中交付。
5. 在 `*_logic.h` 内嵌 `HzmjCmdId` / `kRequestId*Enter/Ready/…`（见 §4.1）。
6. **首款把大量 `IsFanType*` 实装卡挂在 `<game>_server/game_fan_type.cpp`**，而 common 只留平胡/七对——必须纠偏为 **common 判定库 + server FanType stub**（`fw-mah-fantype-short`）。
7. 主行 path 违反上表「脚手架路径硬映射」（`check_task_md` 拦）。

若 design 落点表两层都写了完整实现：task **纠偏**为 common 实装 + server stub，并在任务约束注明「纠偏双实装」。

## 4.1 Logic 边界 + define 落点（强制；高于 design 原文）

标准：`fw-mah-logic-short` + `fw-mah-inherit-priority-short`：

| 规则 | 必须 | 禁止（任务验收不得出现） |
| --- | --- | --- |
| 对局起点 | Logic 从 **开始游戏**（`OnGameStart` → InitConfig → `LoadBoxJsonConfig` → `SetPlayerCount` → InitStep → Start）起 | 把 Enter/Ready/进房/准备 写进 Logic/HandleMessage 主验收 |
| 创房 JSON | Logic `LoadBoxJsonConfig` / `LoadGoldJsonConfig` 解析校验 → `GetSvrCfg()->SetXxx`；**LoadBox 卡覆盖并集 = hld §3.1 全 JSON key**（反引号 key 或 CFG-xxx）；禁「等」漏 key | 把 JSON 解析写进 `ServerConfig::InitConfigByBox`；LoadBox 卡只挂部分 CFG、「等」漏冻结表 |
| HandleMessage | 按 `lml_protocol` + 玩法增量 XYID **段**转 Context | 在 logic 头文件维护 1001~1009 CmdId 表当路由真相源 |
| 枚举/常量 | **先复用**框架/`base_define` → 系列 **`common_game_define.h`** → 玩法 `game_define.h`；**番型 ID → `common_game_fan_type.h` / `game_fan_type.h`**；业务 enum 不进 proto；**`M-data-config` §3.2 全部 ③ 枚举（含非创房项）须进 define 卡完成标准/约束** | 枚举写在 logic.h；`*FanTypeId` 塞进 define.h；或塞进 `.proto` 大表；只抄创房/Config 枚举、漏 §3.2 ③ 项 |
| XYID | 只在 `.proto`；C++ 引用 `*_protocol::…` | C++ 再抄 `kRequestIdHangzhouMahjongEnter=1001` 全家桶 |
| InitStep | **优先**框架父类 Step / common `Box*`（无差异不新建玩法 Step） | 默认为每个 Step 建玩法空壳再挂 |
| InitSuits / 组墙 | 完成标准含：按花色 `AddWallAll(本花色 COUNT)` + **`WallAll`/`GetWallAll` 等于本玩法 BASE 总量**（如 136/缺门后 100，数字来自 design/spec） | 只写「风箭入墙」不验收墙数；或循环内 `AddWallAll(FENG+JIAN)` 双计（见 `fw-mah-logic-short` §3.9） |
| InitStep 连边 | 焊装完成标准须含 **`AddNext`/`AddNexts` 按焊装图连边**（不仅 CreateStep+SetFirst） | 「连边校验/脚手架已有不重连」交差；或代码仅 `(void)step` |
| InitStep→Action | 进入 Action hub 须 **`AddNexts(action, {…})`**（非空候选，集合跟焊装图；**不必含 Play**） | 裸 `*->AddNext(action)`（无候选 → `DoActionEnd` 空转卡住） |
| Action 权限 | 完成标准挂框架真钩子（`GetPowerAndCombs` / 超时 `DealTimeOutAction` 等）；单动作限制验收写对应 `*Step::Judge`；**SPEC 声明的**定缺/态限制须在对应 Judge 验收（无 SPEC 不脑补） | 验收 `FilterCombos`/`OnNoResponse` 自造流水线；或 Action 验收「缺一色去万/只碰不吃/字牌不可吃」；或用 Play/Hu 替代碰杠操作权 |
| FN 锚点验收 | 设计锚点每个 FN 的符号进完成标准/goal（§0.1b）；`Send*`/`Fill*`/`Calc*`/`Execute` 须有 `.cpp` 实现卡（Send/Fill 为 P0）；Data 派生查询进契约；焊装 `CreateStep<类名>` 对齐 M-flow | 锚点只挂在约束；Send/Fill 只挂契约或 P1 核对；派生查询首次出现在 Step；焊装只写 StepKey |
| mah↔suit 编码 | Data 实现卡钉 `GetSuit`/`mah/MAH_DIVIDED==suit`，禁 `+1`（§0.1b / `RC-TILE-SUIT` / HC-G6） | 只写「花色==某字段」不钉编码；或抄「0 基+1」 |
| ③新建 Step 身份 | `public Step` 卡验收含 GameStateEx/`GetStateEnum`/`OnRelink`（§0.1b / `RC-STEP-IDENTITY`） | 只验收收包/超时；state 默认 None |
| 一炮单响 | **仅当** spec/hld/`M-flow` 明确单响 / `duo_xiang` 关 → Logic（`LoadBoxJson`/`Reset`）完成标准须含 **`SetDuoXiang(false)`**。主路径为多响时 **禁止** 完成标准写「落本卡/必须调用」`SetDuoXiang(false)`（「不调用/仅当单响才」冻结说明可保留） | 多响玩法仍强制单响验收；或只写在 Action/HuChoose 散文 |
| Hu×扩展 Params | design 有 `NewFanFuncParams` → Hu 实现卡须验收 **② `TestHu` + 工厂**；`CheckHu` 是 Execute 落地（override 只为工厂/组包，禁当发权资质）；禁「`TestHu` ①」交差；禁 `Judge*` 改调 `CheckHu`；禁 `CountFan` 后再 `CountFanPoint` | Algorithm 有工厂、Hu 只 ② `CheckHu` / 只 Judge*；缺门写进 `CheckHu` |
| 超时=过 | `DealTimeOutAction` 验收须含真人超时 `MsgCancel`（或明确代打 `MsgPlayC`） | 「不托管」理解成非 trust 直接 `return true`（卡桌） |
| 最小重写 | 无差异 Step 验收写 `① CreateStep<父类>/①无override`；不建空壳 `com_*` | 仅为薄 `OnRelink`/`Parent::Execute` 建实现卡 |
| 定财神 | 完成标准含：写 BaseData Open/Jokers → `SendJoker`；Relink 嵌 `MsgJoker` | 平行 `joker_mah` 当唯一源；「空实现可编译」交差 |
| Data 财神/流局 | 验收复用 BaseData Jokers/Open 与 `IsDrawn` | 验收平行 hold 计数 / 剩余可摸数计数器 |
| Take 迁移 | 验收 `ChangeNextStep`/`OnEndResult`/`IsDrawn` | 验收操作 Step 内 `JumpToStep(GameState::*)` |
| 结算实现卡 | 覆盖 SETTLE/HU 的实现卡须写可观测逻辑；Context 结算出口不得空体；局终分项只落明细、加总后一次总分封顶再 `SetWinLost`（`RC-SETTLE-ASSEMBLE`）；冻结轴下不成立的分项须显式分支（`RC-SETTLE-AXIS`） | 「空实现可编译」/「实装见 xxx」/仅 LOGD 空体交差；分项 `AddWinLost` / 先封顶再加项；多响轴仍无条件做声明例外分项 |
| Context 虚桥卡 | common `SendSettleEx` 等：**纯虚 `=0`** 或本层 Fill+Send；完成标准禁止写「默认空体」 | T020d 写「SendSettleEx 空体」当 P0 完成 |
| 协议出口落点 | `Msg*` 在 `common_game/protocol` → 验收 `CommonGameContext` **默认** Fill+Send（`virtual`）；仅 `*_server/protocol` → `GameContext`；特殊玩法可验收 `GameContext` ② override（须 common 已有真实装） | 系列 proto 验收「虚桥 common + 玩法独实装」；或验收空转发 override |
| 完成语义 | 卡勾选 = 本卡完成标准；**≠** 该 path 全部函数已业务填充 | 以「文件已生成」默认全 FN 已实装 |

**纠偏**：design/hld 若把进房~大结算都画进 Logic cmd 表，task 仍按本表拆验收，约束注明「纠偏 Logic 边界」。
可重生成：靠重跑 `5-task`，禁止手改业务头文件交差。

## 5. 零件卡 + 焊装卡

| 类型 | 职责 |
| --- | --- |
| 零件卡 `Tnnn` / `Tnnna` | 单文件/组件落地（遵守 §4 分层）；细拆同号用 `a/b/c…` 后缀（见 `02` §2.1） |
| 焊装卡 `Tnnn`/`Innn` | InitStep 完整环、`InitAlgorithm`→AddFanType、Start/Op 闭环 |

焊装：`InitStep` **首款**在 **`common_game_init.cpp`** 注册 Step（③）；`<game>_server/game_init.cpp` 默认 ① 转父类 / 空派生，**禁止** common 已焊后再 CreateStep/AddFanType 一套。仅第二款或 design 标明玩法独有环才在玩法 Init ② 覆写。
`CreateStep` **优先**框架父类 Step（如 `ChipStep`/`TakeFirstStep`）与 common `Box*`；**仅** design 标明玩法差异才用玩法差异类。
禁止 InitStep 只挂到 TakeFirst；**AddFanType 必须真实调用** `Algorithm::AddFan`；框架行牌消息走 `lml` XYID，勿用平行 Op msg_id 表。

**零件唯一来源（强制）**：`design_server.md` 各**增量清单**（design-detail 通则 §13/§15）：
Step 全表+焊装图、Config/Data 全表、Algorithm API、番型、Context API、Logic/Init 差异、define。
task **禁止**发明 design 未列的 Step/配置字段/算法 API；缺表回 `4-design-detail`。

**InitStep 焊装卡 `depends` 必须覆盖完整行牌环依赖**（以全部 InitStep 焊装卡——含 CreateStep 挂接 / SetFirst+SetResult——的 depends **并集**计；名称/路径含下列语义即可）：
`Action`、`Take`（摸牌）、`Play`、`Wait`（听）、`Hu`、`Result`（结算）；**有吃则含 `Chi`**。
**特色 Step（强制，与 Chi 同级）**：清单若已出现下列零件卡（path/goal 命中），焊装 depends **并集**必须挂到对应实现/契约卡；完成标准若写了挂接名却无 depends，同样失败：

| 特色 | path 关键词（示例） |
| --- | --- |
| CaiShen | `com_caishen` / `CaiShenStep` |
| Piao | `com_piao` / `PiaoStep` |
| Tan | `com_tan` / `TanStep` |
| GenZhuang | `com_genzhuang` / `GenZhuangStep` |
| MixCard | `com_mix_card` / `MixCardStep` |
| HuanZhang | `com_huan_zhang` / `HuanZhangStep` |
| DingQue | `com_ding_que` / `DingQueStep` |

**禁止** depends 漏掉 Take/Wait/Result/Chi（有吃时）/上述已存在特色 Step 仍声称「完整环 / CreateStep 玩法专属」。
直依单卡仍 ≤10：超限必须再拆焊装卡（例：框架开局 / 行牌环 / 玩法特色+SetFirst），**不得**为压预算省略 Chi 或 CaiShen/Piao/Tan/GenZhuang/HuanZhang/DingQue。
**③新建阶段 Execute**：零件卡已被 InitStep `CreateStep` 挂入开局/主环时，实现卡必须 **P0**（不得标 P1 把换张/定缺等开局链踢出首切）。

**Chi 分层（强制）**：清单已有 `common_game_com_chi` 且玩法侧已出多个 `game_com_*` 覆写时，**必须**再出 `game_com_chi.h/.cpp` 覆写卡（守庄/只碰不吃等常落在吃路径）；若 design 标明吃无玩法差异，须在焊装约束写明「Chi无差异用common」，否则 `check_task_md` 失败。
server Chi 契约完成标准须写 **`class … : public CommonGame*ChiStep`**（或清单内 common Chi 基类名）；**禁止**写成裸 `: public Step` 又声称「覆写 common」。

联调/收尾卡措辞：**禁止**单独写「9 cmd 打通」勾回平行全家桶；须写「`lml` 骨架 XYID + 玩法增量 XYID 双端打通」。

## 5.1 番型任务验收（标准写法，强制）

细则：`frameworks/.../base/mahs/fw-mah-fantype-short.md`（验收只写短卡名，不写 gzmj 路径）。

| 卡类型 | 完成标准必须含 | 禁止写成 |
| --- | --- | --- |
| **common** fan_type | 首款：**全部/绝大部分** `IsFanType*` + **系列 fan_id 枚举**落在 `common_game/common_game_fan_type.*`（类前 enum） | 仅平胡/七对进 common、其余全进 server；或 fan_id 写进 define.h |
| **server** fan_type | 默认 **stub 空派生**；仅第二款起或 design 标明「仅本玩法差异判定」才加少量 `IsFanType*` | 首款在 server 铺 10+ 张 fan 实装卡 |
| 番型焊装 | `Init::AddFanType`→`AddFan(登记段 id,…,IsFanType*)`；`InitDefaultFanMult` 同段 | 仅 `InitDefaultRegistry` / FanEntry 静态 map；或 `kGftid*` 旁路段 |
| 取高/倍数 | Algorithm `TestFan`：先全选再**仅对声明冲突组**裁剪；Config 倍数 | fan_type 自建 `ResolveHighestFans` 全集引擎；或 `kStructuralFanPriority` 整表只留最高 |
| 组合番 | 路径二选一（`AddFan(IsFanType*)` **或** 仅 TestFan 合成）；id 在 `game_fan_type.h` | 双路径并存；组合番 enum 堆在 common |
| define 胡类型 | 框架 `HuType`；非番业务枚举 | 完成标准要求 `HuTypeEx`/`kHtEx*` 番名扩展 |

- **番型 ID**：必须写 **本系列已登记段**（`ensure_id_registry.py --series <series>` / `id_registry.yaml` 中该 series 的 fan 段）。
  - **禁止**把非该系列登记段（尤其他系列公共段）抄成「系列段」交差。
  - 禁止 `0..53` 表行直挂为框架 fan_id；禁止 `game_id×1000`。
  - **禁止**同时验收 `GameBaseFanTypeID`/`kGftid*` 与登记段 `kFT*` 双表。
- 细拆：按「契约签名 → 分组 IsFanType*（每卡≤5）→ AddFanType 焊装（原子番全注册）」。
- design 若写成 FanEntry 表或「server 实装全部番」：task **纠偏**为 common 判定库 + server stub。
- **覆盖完整性（强制）**：`spec_index.md` 中全部 `FAN-*`（**除**分类/口径 `FAN-001`/`FAN-002`，可挂 Algorithm）必须出现在某张 `common_game_fan_type.*` 的「覆盖」里；**禁止**只拆前半档（如杠飘停在 FAN-029、七客停在 FAN-042）漏高档矩阵。`check_task_md` 对照 `spec_index` 校验。
- 契约卡完成标准写「声明本系列全部 IsFanType*」，**禁止**用偏小的「约 N 个」偷换全集。

## 5.1b Algorithm 任务验收（标准写法，强制）

细则见 `frameworks/.../base/mahs/fw-mah-algorithm-short.md`（**禁止**在任务文案里写具体系列仓库路径当蓝本）。

| 卡类型 | 完成标准必须含 | 禁止写成 |
| --- | --- | --- |
| common 算法契约 | `: public Algorithm`；声明 `NewFanFuncParams`/`MakeFanFuncParams`；`SetBasicFanIds`/`SetAddonFanIds`/`SortFansByMult`；按需 `TestFan`/`CalcFanPoint` | 仅声明 `IsHu`/`IsQiDui`/`GetTingMahs` |
| common 算法实现 | `MakeFanFuncParams` 先调基类再补系列字段；拆牌/听胡委托 `TestHuEx`/`SepHuStands`/`TestWaitEx`；`TestFan` 先收集全部命中、**仅**对互斥表声明的冲突组 `CanCon` 取高（表与 TestFan 同轨） | 自写拆牌引擎；Algorithm 内 FanEntry 静态表；结构组/FAN-037 **整表**互斥只留最高；抄脚手架基础两两 `AddFanFanRep` |
| server GameAlgorithm | 空 stub `class GameAlgorithm : public CommonGameAlgorithm {};` | server 再抄一套 TestFan/参数工厂 |

- 细拆建议：契约 `.h` → `MakeFanFuncParams` → `TestFan`/分类缓存 →（可选）系列特有算法。
- design/生成物若只有薄包装：task **纠偏**并注明「纠偏 Algorithm 非标」。

## 5.2 Data / Config 任务验收（标准写法，强制）

细则：`frameworks/.../base/mahs/fw-mah-data-config-short.md`（验收只写短卡名，不写 gzmj 路径）。

| 卡类型 | 完成标准必须含 | 禁止写成 |
| --- | --- | --- |
| ServerData | 字段以 `AutoProperty`/`AutoPropertyBySeat` 声明；`Reset`/`ResetRound` 语义；`ResetOffline` 不洗局内态、禁 `clear(seat)`（`RC-DATA-RESET-OFFLINE`） | 「声明 tan_matrix_/手写 GetTanCount…」无 AutoProperty；`ResetOffline` 清定缺/已胡 |
| ServerConfig | 继承 `BaseConfig`；**仅父类没有的真增量**用 `AutoProperty`；`InitConfigByBox(int16_t)`/`ByGold` **只设默认**；番型倍数 `SetFanMult`/`GetFanMult` | Config 再声明父层字段；`InitConfigByBox` 带 JSON / 在 Config 内 `contains` 读创房；内嵌 `kFanId=17/51` 表行真相源；手写 Get/Set 袋 |
| 分层 | 真共享 common；玩法独有 server 或注明首款暂放 common | server 再抄一份完整字段袋 |

- design 若写成手写 Get/Set 袋：task **纠偏**为 AutoProperty，约束注明「纠偏 Data/Config 非标」。
- **父类字段优先（强制）**：写 Config 字段前对表 `BaseConfig`；已有 → **禁止**再 `AutoProperty`。人数 `player_count` 落点是 `BaseData::PlayerCount`（Logic `SetPlayerCount`）。底分等走 `BaseConfig::SetBaseScore`。细则见 `fw-mah-data-config-short` §3。
- **创房 JSON 分工（强制）**：`OnGameStart` → `InitConfigByBox|Gold`（默认）→ Logic `LoadBoxJsonConfig`/`LoadGoldJsonConfig`（解析校验 → `GetSvrCfg()->SetXxx`）→ `SetPlayerCount`。Config 完成标准**禁止**写「InitConfigByBox 读 JSON / 带 Json 入参」；CFG 字段 JSON 覆盖挂到 Logic `LoadBox*` 卡（或 Logic 实现卡完成标准含 `LoadBoxJsonConfig`）。细则见 `fw-mah-data-config-short` §3.4 + `fw-mah-logic-short` §1。
- **CFG 覆盖不得跳号**：若 Config/LoadBox 实现卡覆盖了 `CFG-a`…`CFG-b` 区间，则 `spec_index` 中该区间内每一条 CFG 都必须挂到某张相关卡（例：不可挂 012 与 014 却漏 `CFG-013`）。
- **禁止** Config 完成标准写「fanList 加载 54 行 / HangzhouMahjongFan 加载」当番 ID 真相源；倍数用 `SetFanMult`/`GetFanMult`，判定与注册在 FanType + `AddFanType` 焊装。

## 5.3 「覆盖」域匹配（强制；防错挂 SPEC）

「覆盖」必须与主行 path / 完成标准同一语义域。`check_task_md` 硬拦典型错挂：

| 零件 | 禁止挂到「覆盖」 | 应挂 |
| --- | --- | --- |
| `WaitStep` / `com_wait` | `OP-034`/`OP-035`（放铳序/付双倍）、`HU-007`/`HU-008`、`SETTLE-015`/`016` | `BASE-028` 听牌 / 成牌判定相关 |
| `*context.cpp` Send/Relink | `FLOW-021`…`FLOW-026`（流局庄家/小结算/轮庄/大结算） | 重连/发包相关 FLOW 或本卡不挂 FLOW、改挂设计中的协议出口条 |
| 玩法 `game_com_*.cpp` 覆写 | 复述 common 全量主路径当完成标准 | 完成标准/约束必须含「**仅覆写差异**」；禁止复制 common 全部逻辑 |

## 5.4 「覆盖」追溯完整性（强制；挂号 ≠ 另拆任务）

**含义**：`覆盖: OP-030, …` 是把任务卡挂到 `spec_index` 编号，供验收/写码追溯。
**未挂覆盖 ≠ 未做任务**——完成标准里写了规则但没写编号，仍算追溯缺口，**交付失败**。

| 前缀 | 要求 | 豁免 |
| --- | --- | --- |
| `FAN-*` | 除 `FAN-001`/`002` 外全部挂到 `fan_type` 卡（§5.1） | 分类/口径两条 |
| `CFG-*` | 覆盖区间无跳号（§5.2） | — |
| `OP-*` / `HU-*` / `SETTLE-*` | `spec_index` 中**每一条**须出现在某卡「覆盖:」 | 无 |
| `BASE-*` / `FLOW-*` | 默认每一条须挂号 | **Logic 边界外（按语义，不按死号）**：实现功能含「入座」「码牌」「准备开始」的 `FLOW-*` 可不进 Logic 任务。定庄/发牌/换张等必须挂到已有 Zhuang/Init/对应 Step 卡的「覆盖:」 |

生成要求：

1. 完成标准写到的规则（拷响/闲家间放铳/放铳付双倍/连杠/流局/大结算/倒承包等）**必须**把对应 SPEC 写进「覆盖:」，不得只写在完成标准正文。
2. 名词类 `BASE-*`（摸/打/吃定义等）挂到实际落地的 Step/Init/MixCard 卡，**不必**为此再拆一张「名词卡」。
3. 单卡「覆盖」仍 ≤5：超了拆卡或把编号分到同 path 多张实现卡。
4. `check_task_md` 对照 `spec_index` 校验「覆盖:」字段（不认完成标准里的顺带提及）。

## 5.5 CMake 工程接入（新建系列强制）

细则：`frameworks/.../base/mahs/fw-mah-cmake-short.md`。

| 项 | 必须 | 禁止 |
| --- | --- | --- |
| 时机 | 清单出现 `src/game_<series>/` 且 series **不是**已内建三系（`simple`/`scmj`/`gzmj`）时，**必须**有独立 CMake 卡 | 只写业务/焊装/冒烟、假定同步会注册 |
| 主行 path | 反引号 **`CMakeLists.txt`**（相对 code_root） | 目录 path；或只写 `src/game_*` 当 CMake 卡 |
| 完成标准 | ①系列目录扫描含 `game_<series>`；②`common_game` 源收集；③`add_game_targets`（或等价）注册 `<game>_server`（如 `hmj_server_debug`） | 只改注释；残留他系列名未替换 |
| depends | 建议依赖脚手架确认卡 / T000 或 Logic stub；冒烟卡 **depends** 本卡（或完成标准写明已接入） | 冒烟声称可编却无 CMake 前序 |
| 短卡 | 写码挂 `fw-mah-cmake-short` | 通读无关业务 cpp 交差 |

**根因**：`scaffold_game` 只搭目录；`build-game` 常清掉其它系列只留本系列——CMake 未接入 → `REGISTERED_GAMES` 空 → `No games registered`。
