# 业务枚举落哪个 define.h

见对照。

## 1. 对照

- 对照：枚举 / 宏 / 过程袋结构体写在哪份头、`GameStateEx` 怎么追加；系列共享阶段和玩法独有阶段各往哪追加、号从几起；方向 / `score_type` / `GameMode` / 结算分项由谁冻；`SettleItem` / `FlowRecord` / `LiuShuiType` 运行时结构体谁占行；本玩法裁掉的副露 / 行牌操作怎么占清单；同一需求编号是否只占一行。
- 不对照：番谓词怎么写、proto 字段怎么填、XYID 怎么扫、焊环。番 ID / XYID 不进 define。

## 2. 做法

### 哪份头文件

1. 框架已有 → 复用 `base_define.h`。系列共享（非番型 id）→ `common_game_define.h`。玩法独有 → `game_define.h`。
   **硬卡**：推荐 / 提交 / 结果过程袋若不是单只 `TMahs` / 标量，按落点自建结构体：② 系列 / ③ 玩法。禁止一律塞系列。禁止 `Msg*` proto 当 Data 类型（`RC-DATA-BAG`）。
   **硬卡**：系列首款（`src/game_<series>/` 下除 `common_game` 外无其它玩法目录）的玩法模式枚举进 `common_game_define.h`。`game_define.h` 保持空 stub。禁止把模式枚举放玩法头，再让 `common_game` include。
2. 番 ID（`*FanTypeId` / `kFT*`）和 `IsFanType*` 共置 `*_fan_type.h`，不进 `define.h`。XYID 只在 `.proto`，禁止手写进 `logic.h` / `define.h`。业务枚举不进 `.proto`；proto 字段 `int32`。组包装本表枚举，禁止 proto 另开 enum，禁止 define 抄 proto 注释当号。禁在 `*_logic.h` 内嵌 CmdId 全家桶。
3. 状态 / 流水号从本系列已落盘 `*_define.h` 扫，只追加、不改旧值。禁止另维护登记表，禁止抄他系列，禁止用 `0..N-1` 表行当框架 ID。
   **硬卡**：已落盘 `kGameExState*` 名和值都不改；需求换中文叫法不改宏名。
4. 无效座 `INVALID_SEAT`（禁裸 `-1`）。通用无效编号 `INVALID_ID`。无效桌 `INVALID_TABLE`（`0`，不是座位）。无牌 `MV_NONE`。相对下一座 `BaseData::GetNextSeat(seat)`。
### 过程袋

1. **硬卡**：创房档位号必须抄已冻结 JSON 合同。互斥模式或类别先查已有枚举，无则按归属新增；实际数量或计量不因选项有限就另造枚举。协议字段为整数不免除业务枚举。define 只起名；ident 从已冻 JSON key 按段首字母推出（与 Config `SetXxx` 同一词根）。禁止另起词根、另映射（枚举值当张数、档位 `0` 当未定）、另开第二套平行枚举。JSON 数字只在 Load 收，收完 `Set` 成枚举，业务分支与规则映射描述使用枚举名。禁止把枚举底层数字当张数；张数由调用方按档位闭集映射成计量。
2. 对局过程整数（换张方向、行中 `score_type`、`GameMode`、结算分项）由 define 起名冻值：框架已有 → ①复用，否则按落点追加。需求出现过就必须各占一行，禁止只冻 `GameStateEx`。系列 `GameMode` 三个值必须占行：`kGameModeNone=0` / `kGameModeBox=1` / `kGameModeGold=2`。写分只比枚举名。
   **硬卡**：结算分项 `type` 复用流水 `LiuShuiType` 的 `kLT*`，禁止另开 `SettleItemType` / `kSettleItem*`。每种收付成对占行：先赢家、后输家（自摸 / 被自摸）。系列已有的对照抄符号和值，标复用。需求有而流水没有的种类，按赢家 / 输家成对追加到 `LiuShuiType`，接已有最大号之后，禁止只追加单边。结算清单照抄这些 `kLT*`，禁止再从 1 起编分项号。运行时行仍是 `dragonmah::SettleItem`，协议行是另一只。禁止枚举与行同名。禁止用协议 `SettleItem` 当运行时袋（`RC-DATA-BAG`）。`kLT*` 只填分项和流水的 `type`，禁止赋给 `WinLostItem.state`。禁止把加倍项或公式编进 `type`。自摸与点炮已分列则禁止再造一只胡统称。写码只抄符号列已写出的完整名。需求已写的收付必须在 define 清单各占一行，符号列写出完整 `kLT*` 名和数字。清单只冻枚举名和数值。已有 `SettleItem` / `FlowRecord` 不进概要清单、不拆成员。清单出现 `LiuShuiType` / `kLT*` 时，详设清单占一行 `FlowRecord` 复用，仍不拆成员。没有的种类不占行。
3. 首写见需求已写的收付，必须在 `LiuShuiType` 占成对 `kLT*`，结算清单复用同一套。禁止等邻篇清单再补，禁止另开 `SettleItemType`。已有 `SettleItem` / `FlowRecord` 不进概要清单。详设清单必须占 `FlowRecord` 运行时行。概要「其它定义」按类别开表：结算分项、流水、对局模式、过程枚举。没有的类别写本玩法无。
   **硬卡**：概要清单不写结构体，不把 `id` / `seat` / `score` 这类成员拆成符号行。已落盘结构体保持原样，不在清单里重列成员。写码头时来源座容器用 `from_seats`，标量用 `from_seat`，禁止容器写成单数、标量写成复数。分项和流水的 `type` 都只准已占完整 `kLT*`。禁止按类型名拼 `kLiuShuiType*`，禁止再造 `kSettleItem*`。缺的种类先按赢家 / 输家补进流水，再让分项复用。框架没有这只枚举，禁止标复用 ①。禁止用协议行消息顶运行时行，禁止去掉后缀另造平行名。
4. 写码落盘。
   **硬卡**：清单已占的 `LiuShuiType` / `kLT*` 必须在落点 `*_define.h` 正文写成枚举声明，禁止再声明 `enum SettleItemType`。已有 `SettleItem` / `FlowRecord` 不按清单重写成员。禁止详设占了枚举行、头文件空。`namespace dragonmah` 内短名只许解析到这只运行时行；禁止靠 `*.pb.h` 或 `using namespace *_protocol` 过编译（`RC-DATA-BAG`）。
### 清单和阶段

1. 杠收付若进结算或流水，类型同样用成对 `kLT*`，禁止另开 `kSettleItemMKong` / `kSettleItemCKong` / `kSettleItemTKong`。未定必须有哨兵且在 define 占行。
   **硬卡**：禁止只占 `kSettleItemZhiGang` / `kSettleItemAnGang` / `kSettleItemBuGang` 当第二套分项号（`RC-STEP-IDENTITY`）。合法值已占 `0` → 未定另占。过程方向只认已冻那一个；未定占 `0`，合法方向从 `1` 起；随机顺 / 逆不新开方向值。符号列除各值外必须写出枚举类型名，禁止只写各值。禁止 Data 写「见 define」却不冻。
2. 枚举 / 宏 / 状态名一行一个。符号列禁止 `kXxx*` 通配；每个枚举值写出全名和数字。
   **硬卡**：同一需求编号只占一行。多个枚举值各占一行时，编号列禁止反复抄同一个号。本玩法裁掉的副露 / 行牌操作必须在 define 清单占行。禁止只在运行态写「不进 Data / 无入口」交差。
3. 阶段分两层，别混着连号。同系列其它款会用 → 系列共享；只有这一款有 → 玩法独有。发牌后、行牌前的自建阶段默认系列共享。框架 `Chip` 只是投骰，不是选缺。
   **硬卡**：一条自建阶段只登一条 `kGameExState*`。Recommend / Submit / Result 是协议三跳，不是三套宏。禁止拆成 Choose + Result。需求含换张 / 定缺时各占一条阶段宏；禁止并进 `Chip` / 做牌。增量表标「调整」时，这条自建阶段宏仍必须登；禁止因为标了调整就不登宏（`RC-DEF-STATE`）。`GameStateEx` 是 `enum class`，取值写 `GameStateEx::kGameExState*`，禁止裸名。
   - 系列：Count 前追加。空壳也要先建枚举再追加宏，禁止因为是空壳就不登宏。`Init` = `GameState::kGameStateCount`（不挂 Step）；首阶段从 `kGameExStateInit` 起接续已有 `kGameExState*`（读头现算并写具体数值，禁止在规则层固定 26/101，也禁止只写表达式）。禁止写成 `Init`/`Count` 或 101。名表 `[0]=""`。系列首款（`src/game_<series>/` 下除 `common_game` 外无其它玩法目录）→ 自建阶段视为系列共享，宏落 `common_game_define.h`；`game_define.h` 保持空 stub，禁止从 101 起。宏名取该阶段主名，分支动作不得代替主名，禁止反义意译。
   - 玩法（非首款）：另开一套，第 1 款从 `101` 起，隔 100。不要接到系列后面。没有独有阶段则只 include 系列。
   **硬卡**：`GetStateName` 只调 `GetExtendedGameStateString`，禁止返回字面量。ctor `SetName` 只认 `GetStateName()`（`RC-STEP-SETNAME`）。
   中文名只登记 `kStepExNameStrings`（系列一份、玩法一份）。Logic 先 `GetGameStateString`，未命中再走扩展名表。
   **硬卡（自建状态编号）**：`GameStateEx` 的自建值必须从 `kGameExStateInit`（= `GameState::kGameStateCount`）起**连续**追加，名称表下标 = 值 − `kGameExStateInit`，两处**等长**；禁止把首个自建状态写死成 26 / 27 这类字面值，也禁止跳号或只加枚举不加名称表。每个实际扩展状态按枚举顺序逐项填 `kStepExNameStrings`；`Init` 占空名，`Count` / `Max` 不占名。`GetExtendedGameStateString` 索引前同时核对状态范围与数组实际长度，越界返回空名。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `base_define.h` | 框架复用 |
| `common_game_define.h` / `GameStateEx` | 系列阶段；取值带 `GameStateEx::` |
| `game_define.h` | 玩法独有阶段；系列首款保持空 stub |
| 玩法模式枚举 | 系列首款进 `common_game_define.h`；禁止放玩法头再让 `common_game` include |
| 过程袋结构体 | Rec / Commit / Result 组合值；≠ `Msg*` |
| `*FanTypeId` / `kFT*` | 只进 `*_fan_type.h` |
| `INVALID_SEAT` / `INVALID_ID` / `INVALID_TABLE` / `MV_NONE` | 无效值 |
| `kStepExNameStrings` / `GetExtendedGameStateString` | 阶段中文名 |
| `dragonmah::SettleItem` | 分项运行时行；`type` 复用 `kLT*`；≠ 协议 `SettleItem`；禁止 `SettleItemType` / `kSettleItem*` |
| `LiuShuiType` / `kLT*` / `FlowRecord` | 分项和流水的 `type` 都用这一套；每种收付成对（赢家 / 输家）；概要清单只写 `kLT*`，不拆 `FlowRecord` / `SettleItem` 成员；详设清单占 `FlowRecord` 运行时行；写码头来源座容器 `from_seats`，标量 `from_seat`；禁止按类型名拼 `kLiuShuiType*` |
| 连杠 / 杠上杠次数 | 需求要求维护连杠链时，链必须建在 Data 并按过程袋立项：`Add<Kong>Chain` / `Get<Kong>Chain` / `Clear<Kong>Chain` 三件口齐、`ResetRound` 清理、补牌后打出无人接即清；框架无通用连杠计数器，禁止用 Step 临时变量或未立项的口顶着用；番型倍数不得乘入连杠倍数 |
| `GameMode` / `kGameModeNone` / `kGameModeBox` / `kGameModeGold` | 系列 `common_game_define.h`；`None=0` / `Box=1` / `Gold=2`；写分只比枚举名，禁止比数字 |

## 4. 反例

1. 把 `*FanTypeId` / `kFT*` 整表塞进 define.h。
2. XYID 手写进 logic.h / define.h。
3. `GetStateName` 返回字面量，或 Logic `switch` 再写中文。
4. 创房档位与 JSON 两套口径（另起词根、枚举值当张数、档位 `0` 当未定）；或写分把 `GetGameMode` 跟 `1` / `2` 比。
5. 阶段分层落错：共享填玩法、独有接到系列连号、无骨架写成 `101`、第一阶段写成 25、号段不隔 100；`GetStateEnum` 写裸 `kGameExState*`。
6. 独立三跳不登宏，或并进 `Chip` / 做牌；或把同一阶段拆成 Choose + Result 两套宏。
7. 另开 `SettleItemType` / `kSettleItem*`，或分项从 1 起自编号；或收付只占赢家、不占输家；或 `kLT*` 赋给 `WinLostItem.state`；或自摸 / 点炮已分列仍造胡统称；或流水写成 `kLiuShuiType*`；或把 `FlowRecord` / `SettleItem` 成员拆进概要清单；或把容器来源座写成单数 `from_seat`、标量写成 `from_seats`；或只用协议行消息当运行时袋；或详设占了枚举行却不在落点头写出 `enum LiuShuiType`，让短名落到协议行；或需求写了分项却不补成对 `kLT*`；或方向只写各值不写类型名。
8. 多个枚举挤同一清单行，或符号列写 `kXxx*` 通配，或同一需求号抄到多行。

## 5. RC-*

一类：`RC-DEF-LAYER`。一类：`RC-DEF-STATE`。
