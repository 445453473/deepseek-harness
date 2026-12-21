# 协议基线（fact-protocol）

见对照。

## 1. 对照

- 对照：①②③ 有没有；lml 主路径 XYID 有哪些；自建三跳 `Rec` 是不是 S→C 业务包；桌级方向落哪跳；Relink 只数是否扣掉吃碰杠胡听；中态 A–E 默认有没有袋；失败码复用谁。
- 不对照：字段 tag 怎么 +1；词根怎么取；嵌哪些 `S`；Context 出口怎么 override。

## 2. 做法

### 分层 ①②③

**硬卡**：一对一必须同时有 `seat` 和 `from_seat`；自建三跳都带同值 `askid`。流水行与结算分项不是一对一。
**硬卡（提交判据）**：账本写明「客户端提交 / 点击即提交 / 服务端接收…意图」的原子项，处置必须是「要提交」并落 C→S 消息；禁止判「无 / 仅展示」。房间层动作见下一条，不适用本判据。
**硬卡（房间层不进对局协议，`RC-PROTO-ROOM-LAYER`）**：准备 / 取消准备、入座 / 离座、开始游戏、继续游戏 / 返回大厅、解散发起与结果，均属房间层协议；对局协议只发开局、轮庄、发牌、行牌、结算等对局事实。此类原子项处置写「无」（纯房间层 + 客户端展示）或「仅展示」（对局侧确有对局事实要下发时挂对应 ①），并在 `no_code` / 说明里写明房间层承载；禁止为此新开 ② 消息（含 `MsgXxxRec` / `MsgXxxC` / `MsgXxxS` 三跳）或流程袋，房间层动作的「点击即提交」不适用上方提交判据。
**硬卡（袋名正名）**：系列配置袋统一 `MsgGameConfig`、局终袋沿用基线 `MsgSettle`；二者为本系列已落盘正名，禁止再并存 `<series>_Config` / `<series>_Settle` 第二只。系列未定型时不建玩法增量袋，增量 key 进系列袋，③ 不另开 `Msg<玩法Token>Config`。系列已定型后，本玩法增量才走 `Msg<玩法Token>Config`（③ 层内至多一只），只装系列没有的 key，不改写、不复述系列袋。
**硬卡（配置继承链）**：配置 key 按「基类 → 系列 → 玩法」取最深一层已有点，禁止同 key 双登记。系列未定型时系列袋装基类全量和本玩法新增。系列已定型后，系列袋装基类全量，玩法增量袋只装系列没有的新增/调整项。
**硬卡**：自建三跳 `Rec` 是 S→C 候选或提示业务包；是否含推荐由需求和基线确定，不能由消息名推断。
**硬卡**：本跳客户端要展示、服务端裁定、且已有 ① / 配置袋复算不唯一的字段，必须落在本跳对外消息上（落哪只看需求）。选牌前要展示的桌级方向必须落 Rec，禁止只落 S，禁止用 `ThrowChip` 交差。禁止用「某只 ① 已有近义语义」不加字段。禁止把本局取值写进本卡。

| 层 | 文件 | 号段参考 |
| --- | --- | --- |
| ① 框架 | `lml_protocol` | 768–901；只 import，不重定义同义 XYID |
| 重连 | `common_protocol` | 1280–1536；XYID 窗认 common（`RC-PROTO-XYID-WINDOW`） |
| ② 系列 | `<series>_protocol` | 系列窗认 `common_protocol` 已落盘 `FIRST`/`LAST`（`RC-PROTO-XYID-WINDOW`）；本系列已落盘且同窗才沿用业务号 |
| ③ 玩法 | `<game>_protocol` | 空壳号抄开号窗 `play_first`/`play_last`（认 simple 空壳窗，不是系列 `LAST+1`）；与系列 LAST 之间允许空号；可空 FIRST/LAST；禁空 import |

三层都有：①复用 → ②系列扩展 → ③玩法真增量。③ 可空。手册写「须扩展」时，有差异才开 ③；无玩法增量则 ③ 仍可空，禁止因为手册写了须扩展就必开 ③。业务枚举进 `*_define.h`。禁平行 Enter/Ready/Start/Deal/Op/Notify/Hu/Settle=1001~1009。

能力硬拦：财神→`MsgJoker`；得失分→`WinLost`；胡番→`MsgHuEx`+`MsgHuItem`；副露→`CombInfo`；胡牌提示 / 胡张 / 倍数→① `MsgPower`（`hu_mah` / `hu_point` / `hu_type`），禁止另开 HuTip 类消息。进桌须带号配置袋，别用 `StartGame` / JSON 顶。行中即时分先走 ①，① 够就不要另开带号袋。局终袋只装当局，禁止整场累计进袋。

### 主路径 XYID

| XYID | message | 方向 | 语义 |
| --- | --- | --- | --- |
| 769/770 | `MsgStartGame` / `MsgEndGame` | S→C | 开局 / 当局结束尾包 |
| 772–775 | `MsgJuData` / `WallMah` / `ThrowChip` / `TakeFirst` | S→C | 局数据/墙/骰/发牌 |
| 777/778 | `MsgJoker` / `MsgDrawn` | S→C | 财神 / 流局 |
| 779 | `MsgPower` | S→C | 权限+combs |
| 781 | `MsgTake` | S→C | 摸牌（含庄家补摸第 14 张；禁止并进 `MsgTakeFirst`） |
| 782/783 | `MsgPlayC` / `MsgPlayS` | C→S / S→C | 出牌 |
| 784 | `MsgCancel` | C→S | 过 |
| 785/787 | `MsgHuC` / `MsgHuEx` | C→S / S→C | 胡请求/结果 |
| 788–793 | `MsgChow*` / `Pung*` / `Kong*` | 成对 | 吃碰杠 |
| 795/797–798/812 | `MsgPlayLmts` / `Wait*` / `WaitInfos` | | 禁打 / 听 |
| 813–815 | `MsgNotifyInfo` / `PlayerScore` / `ActionNotify` | S→C | 通知/分/动作 |
| 807–811,816 | `MsgSpecf*` | | 做牌 |
| 771/900 | `MsgRelinkEnter` / `RelinkOnIdle` | S→C | 重连辅助 |

**硬卡**：局信息字段优先落已有 ① 局数据 / 牌墙包；① 没有的字段（如倍数类、局内计数）再开 ② 并在 Relink 嵌；禁止只落 Relink 交差，也禁止假定 ① 骰子 / 局数据包能带。自建阶段有「下发候选 → 提交 → 广播结果」的必须同层 `Rec` + `C` + `S`，`Rec` 带需求要求的候选及提示（`RC-PROTO-STAGE-TRIPLET`）。

**硬卡**：名册 / 名单写 ① 消息字段前，先对已落盘 `lml_protocol` 核该消息实际字段；① 装不下的语义一律开 ②，禁止给 ① 虚标不存在的字段名。

**硬卡（做牌协议）**：做牌只复用 ① `MsgSpecf*`（807–811 / 816：Power / Data / Hand / Take / Joker / Wall），禁止自建平行消息；焊了做牌阶段才需要 `SendSceneOnRelinkSpecf`，在 `MsgRelinkScene.base` 填 `specf_power` + `specf_data`（抄 common_protocol 已落盘），其余状态照常随阶段累积。没焊禁止留空壳。

**硬卡（Relink 字段名沿用代码约定）**：嵌入字段名 = 被嵌消息类型名去掉 `Msg` 前缀后 lower_snake（`MsgStartGame→start_game`、`MsgPlayerMah→player_mah`、`MsgSpecfPower→specf_power`）；系列配置袋 `MsgGameConfig` 的 Relink 字段名固定 `game_config`，禁止 `<series>_config`；玩法增量袋的字段名 `<playtoken>_config`，紧跟 `game_config` 之后按声明序挨号；两袋并存，禁止用增量袋替换系列袋。有同名已落盘 Relink 先抄该只字段名，禁止另起缩写或英文别名。

**承载消息对照（展示类原子项先查这张表，查到就 `仅展示` 并挂该消息）**：

| 信息类别 | 承载 |
| --- | --- |
| 开局 / 局结束尾包 | `MsgStartGame` / `MsgEndGame` |
| 座位 / 方位 / 定庄 / 门风 / 局序 | `MsgJuData` |
| 牌墙张数 | `MsgWallMah` |
| 骰子点数 | `MsgThrowChip` |
| 手牌 / 起手发牌 | `MsgTakeFirst` / `MsgPlayerMah` |
| 摸牌 | `MsgTake` / `MsgTurnData` |
| 出牌与牌河 | `MsgPlayS` / `MsgOutMah` |
| 碰 / 杠 | `MsgPungS` / `MsgKongS` |
| 胡（结果 / 请求） | `MsgHuEx` / `MsgHuC` |
| 分数变化 | `MsgPlayerScore` |
| 等待态 / 听牌信息 | `MsgEndWait` / `MsgWaitInfos` |
| 动作 / 通用提示 | `MsgActionNotify` / `MsgNotifyInfo` |
| 权限与可选动作 | `MsgPower` |
| 结算明细 | `MsgSettle` |
| 创房配置回显 | 配置袋 `MsgGameConfig` |

查不到承载、且只是规则/时序/数值口径 → `无`。表里没有的新信息类别，先在需求里找它属于哪只 ① 消息；仍找不到才开 ②。

**硬卡（Rec 不传播）**：`Rec`（候选及可能的提示）只在“该阶段仍在等玩家选”时随 Relink 携带，进入下一阶段后必须移除；`C` 是请求包，禁止嵌进 S→C 的 Relink。状态类 `S` / 袋才向后传播。

**硬卡（快照表写法）**：模块 `runtime/relink_fields.yaml` 用 `base` + `state_stage` + `one_off` 三段声明本层 Relink 消息上的字段名：`base` 是除 Idle 外每个非空闲阶段都带的本层字段；Idle 字段认当前系列 proto（`flag` 及是否带 `men_feng`）。基类单 Scene 的字段只在 `RelinkSceneBase` 里。整只嵌入后，这三段只写本层字段名，基类那一组只记嵌入字段名 `base`，禁止把 `RelinkSceneBase` 内部字段名再列进来。`state_stage` 写本层新增字段 → 产生阶段（其后自动累积，禁止逐阶段手抄），`one_off` 写只在单阶段出现的本层候选/一次性包（Rec、结算袋、Idle 的 flag）；没有消息承载的裸字段用 `scalar_fields: {阶段: [字段]}` 声明（Relink 里直接加标量字段），禁止为它硬造一只消息。

**硬卡（局内状态随阶段重连）**：倍数、候选结果、临时标记这类局内状态必须落②袋，并按模块 `runtime/relink_fields.yaml` 逐阶段随 Relink 携带；只落开局、只发实时广播、或只写进流水不留快照，都算漏重连。状态可复用②流程袋或专用②状态袋，禁止为同一状态新开平行袋；逐阶段字段集写在模块（玩法决定），不写进通用知识库或脚本。

**硬卡**：同一需求子流程只开**一套**同层 `Rec` + `C` + `S`；子流程内的后续界面并进这一套，禁止按界面 / 按钮 / 弹窗拆成两套三跳。① `MsgWaitC` / `MsgWaitS` 只带 `askid` 与座位，不能顶替。

嵌套：`CombInfo` / `WinLost` / `MsgHuItem`。字段不够 → ②③ 新增，不改 mah_frame。冻结 XYID 从已落盘 proto 抄号。禁止把 common 枚举示例抄进系列冻结表。对外消息才有独立 XYID；行消息（`*Item` / `SettleItem`）没有。


### Relink 协议来源（基类 / 系列 / 子游戏）

- 认当前系列 proto 与 `hld_proto` 冻结表：Idle 与各阶段 Relink 的消息名、XYID、字段全部从那里抄；知识库不写死系列名、消息名或号。
- 基类：一只 Idle + 单只 Relink。Idle 各游戏继承，不重写。
- 系列自己有一只 Relink（新 XYID）：从基类那一只拿来，整只嵌入，再只加基类没有的系列字段。不按阶段另拆。
- `RelinkSceneBase` 已有：`state`、`end_wait`、`start_game`、`men_feng`、`ju_data`、`wall_mah`、`throw_chip`、`specf_power`、`specf_data`、`player_mah`、`out_mah`、`turn_data`、`power`、`play_lmts`、`hu_ex`、`joker`、`player_score`。没有 `take`。
- 玩法从系列那一只拿来。玩法有差量才另建一只；没有则按照父类实现。嵌入二选一，缺一即漏：整只嵌入，或逐字段覆盖。禁止整只嵌入后再把父字段平铺到本层。阶段按需填，没有的不发。基类没有的功能不在系列协议里新造。
- `SendSceneOnRelink*` 是出口名，不是消息名；只填当前系列已冻结的对应消息。Idle 字段按系列 proto（`flag` 及是否带 `men_feng`）。
- `relink_fields.yaml` 只记本层差量和嵌入的父消息：`base` 排除 Idle，`state_stage` 字段→产生阶段，`one_off` 单阶段，`scalar_fields` 裸标量。`parent_covers` 的 `message` 是父消息，`field` 是本层嵌入字段名，`fields` 抄父消息全部字段。禁止把正在写的本层消息写成自己的父消息。父类没有该功能不新造字段。
- `take` 只有本层 Relink 已冻结该字段才写；没有就按本层已有字段组包，禁止套别层字段。禁止写 `base.take`。

### Relink 扩不削

**硬卡**：父层已按阶段拆开时才核对出口数，本层不按这个只数新建壳。
出口数 = Idle + 焊装表拆开后的会焊 `CreateStep` − 吃碰杠胡听（这七只走 Action 出口，不占独立出口）− 会焊摸牌并出口。`NextTake` / `SelfTake` / `ZhuangSelfTake` 会焊合计只占一只 Take 出口。没焊禁止留空出口。禁止把摸 / 出 / 选路也收成 Action 出口。Take 出口填当前系列 Take 消息（或当前系列 Action 消息）的 `take` + `play_lmts`；基类 `RelinkSceneBase` 没有 `take`，禁止写 `base.take`。已整只嵌入 `RelinkSceneBase` 时，基类已有字段禁止再在本层各写一遍，阶段看 `base.state`。11 型只用于父层已经按阶段拆开、本层在逐字段核对；禁止拿来给整只嵌入再平铺。禁止抄 Action 的 `power` / `hu_ex`。自建阶段一条宏一只出口，禁止为结果展示另开出口。名单只看焊装表；未齐时按需求关开，不是符号全表。`Cancel` 不是 Step。出牌限制是 `MsgPlayLmts`，禁止当成 `WaitStep` / `OnWait`。`Chip` 只投骰，选缺不是 `OnChip`（`RC-PROTO-RELINK-SKEL`）。

### 中态 A–E

默认**没有**中态快照袋。先按需求标类，再选型；禁止未分类就生成 `MsgGameState`。

| 类型 | 客户端需要 | 协议选型 |
| --- | --- | --- |
| A. 结果标记 | 只要局终结果，行牌中不展示进度 | **不下发**中态袋；进唯一结算扩展袋；禁止结算前另发同结果即时消息 |
| B. 轻提示 | 飘字/音效，无结构化进度 | ① `MsgNotifyInfo` 或 `MsgActionNotify` |
| C. 全局规则态 | 全桌立刻知道规则切换 | 优先① `MsgPlayS` / `MsgPower` / `MsgPlayLmts`；需要显式提示可再发轻提示 |
| D. 行牌 UI 进度 | 行牌中必须显示且无法从①牌面/出牌区推出 | ② **至多一个**快照袋（标准名 `MsgGameState`） |
| E. 按座隐私 | 只影响本座可出/供选 | ① `MsgPower` / `MsgPlayLmts` |

**硬卡**：自定义消息承载按座隐私时按座单发或拆公开 / 私有；禁止同一广播包同时装公开状态与私有候选 / 私有选择。简单状态通知（纯枚举、无数值）复用 ① `MsgNotifyInfo` / `MsgActionNotify` + define 枚举；带数值（倍数 / 张数 / 分数）的用 `int32` 字段，禁止编码成 enum，① 装不下就开 ②；带结构化列表则开 ②。


无 D 类 → **允许没有**中态袋，Relink 不嵌空 state。

### 失败码

行牌失败码用框架 `ActionFlag`。能表达为框架码的优先复用，不要为每个玩法金句新开一段。玩法扩展用 `ActionFlagEx`，从 `kAFCount` **之后只追加**。大厅 / 进房错误不写进对局段。码值对表 `base_define.h`。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `lml_protocol` / `<series>_protocol` / `<game>_protocol` | ① / ② / ③ |
| `MsgJoker` / `WinLost` / `MsgHuEx`+`MsgHuItem` / `CombInfo` | 能力硬拦；有这些袋，禁止平行另开 |
| Idle / 单只非空闲 Relink（`MsgRelinkScene` 嵌 `RelinkSceneBase`） | 系列那一只从基类拿来，整只嵌入，用 `base.state` 区分阶段；不按阶段另拆 `MsgRelinkOn*`，消息名/XYID/字段以系列 proto/冻结表为准 |
| 对外消息 / 行消息 `*Item` | 对外有独立 XYID；行消息没有 |
| `askid` / `MsgXxxRec` | 自建三跳同值 `askid`；`Rec` 是 S→C 候选或提示，推荐按需求和基线确定；选牌前桌级方向落 Rec，禁只落 S / `ThrowChip` |
| `RelinkSceneBase` | 基类已有 `state` 与牌面字段，没有 `take`。整只嵌入后本层不重写这些字段 |
| Take 出口 / 系列 `take` / `play_lmts` | 会焊摸牌三座共用一只 Take 出口；填当前系列消息的 `take` + `play_lmts`；禁止写 `base.take`、禁止抄 Action 的 `power` / `hu_ex` |
| `MsgGameState` | 仅 D 类至多一只；未分类禁止生成 |
| `ActionFlag` / `ActionFlagEx` | 失败码；从 `kAFCount` 之后只追加 |

## 4. 反例

1. 平行 Enter/Ready/Start/Deal/Op/Notify/Hu/Settle=1001~1009。
2. 用 `StartGame` / JSON 顶进桌配置袋；或本跳要展示且复算不唯一的字段用近义 ① 交差；或选牌前桌级方向只落 S / 用 `ThrowChip` 交差。
3. 未分类就生成 `MsgGameState`；或把摸拆成三只 Relink；或整只嵌入 `RelinkSceneBase` 后又把 `start_game` / `player_mah` 等基类字段平铺到本层。
4. 为每个玩法金句新开一段失败码。
5. 把 common 枚举示例抄进系列冻结表。
6. 系列另开 `FIRST=2000` 段，不用 `common_protocol` 窗。
7. ③ 空壳用系列 `LAST+1` 或 `2200`，不抄开号窗。
8. 行消息（`*Item` / `SettleItem`）占独立 XYID 或当对外消息。
