# 协议怎么分层、怎么编号

见对照。

## 1. 对照

- 对照：①②③ 怎么落、协议字段怎么从客户端消费清单倒推、系列禁不禁 `import` 玩法 proto、Relink 字段号怎么加、定庄后 `ju_data`、`OnStart` 禁不禁 `wall_mah`、发牌后 `out_mah`、一对一内容同行、结算一对多、无号表收不收行消息、词根跟不跟阶段宏、过程整数字段禁不禁另开 enum、XYID 怎么扫、桌级方向落哪跳、托管 / 自动摸打要不要进业务协议、本阶段 Relink 能不能省掉 `C`、行中全桌计分变化通知怎么落袋；复用闭集 Step 的别名 / 变体，其补充 `Rec`/`C`/`S` 是不是权限下发口。
- 不对照：Context 里 `Send*` / `Fill*` 怎么写。

## 2. 做法

### 客户端消费

1. 先按阶段列客户端状态：展示什么、能点什么、断线恢复什么，逐条写需要的数据；字段从这份清单倒推，不按服务端数据或名册聚合反推。
2. 再按能力选承载：① 先对已落盘 `lml_protocol` 字段；① 装不下开 ② 三跳或扩展袋。
   **硬卡**：每个字段必须有展示 / 操作 / 重连消费者；① 字段以已落盘 `lml_protocol` 为准，装不下开 ②，禁止给 ① 虚标字段，禁止服务端便利字段。

### 分层和袋

玩法层消息 token 使用 `logic_game` 去尾 `mj` 的拼音首字母加 `mj`，不超过 4 字母并 PascalCase；同一轮沿用已声明的短码。

1. **分层**：① 复用 → ② 系列（下一款还发的增量）→ ③ 玩法（可空）。delta 写成 ③ 也进系列。
   **硬卡**：空壳 ③ 只留 `FIRST`/`LAST`，禁 import、禁 `Msg*Stub`。② 不是空壳：顶层 enum 必须列出对外业务号。下一款还发的壳进 ②，禁止写进玩法 proto。系列 proto 禁止 `import` 玩法 proto。② Relink 只嵌本层或 ①，禁止嵌玩法 `Msg*`。禁止名单把下一款还发的三跳标 ③ 再让系列去引。
   **硬卡（基类已有）**：① 只指当前框架基类，不写死目录名或协议包名。基类已有且装得下的消息按父类嵌入或复用，不在 ②/③ 另开同职责消息。脚手架模板不是基类，也不是系列父类；系列未定型时模板要改。系列未定型时，基类装不下的新增整只落 ②，③ 只留空壳。系列类是 ②，不是这句说的基类。
   **硬卡（Relink 跟随阶段层）**：Relink 归属只看该阶段是否多玩法共用，不看消息前缀。系列未定型（新建系列首款，脚手架不算已有系列）时，新增落 ②，③ 只留空壳。已有系列上，阶段已在系列基线实现（写 `file:line` 证据）→ ② `relink` 段；只有本玩法新增 → ③，号落 `play` 段，禁止塞进系列 `relink_begin..series_last`。③ Relink 嵌 ①/③；② Relink 嵌 ①/②；② 嵌 ③ 或 ③ 嵌 ② 均禁止（例外：③ Relink 需要系列已有数据时必须整包嵌入该系列消息，字段天然全量，禁止只挑部分字段平铺、禁止改名、禁止在玩法层复制定义；玩法新增数据另加在 ③ 自己的字段上，系列 N 字段 + 玩法 M 字段 = N+M 字段，缺一不可；业务三跳与行牌消息仍不得嵌入）。「只有本玩法新增 → ③」和「禁止把单玩法独占重连推给 ②」只在系列已定型之后生效。系列未定型时重连只有系列那一只，落 ②，③ 不得另建 Relink。脚手架里已有、但号不在 `relink_begin` 的 Relink 不是父层已有，不得据此在 ③ 再复制一只；把这一只收到 `relink_begin`，新增字段写在这只 ② 上。

2. 财神走 `MsgJoker`，得失分走 `WinLost`，胡番走 `MsgHuEx`+`MsgHuItem`，副露走 `CombInfo`。
   **硬卡**：禁止另开平行袋。
3. 行中即时分先走 ①，① 够就不要另开带号袋。需求写了行中流水展示，系列普通段必须另有一只带号流水袋，行对齐 `FlowRecord`。结算只一只带号的系列袋，只装当局。
   **评审提示**：MsgSettle 同时出现嵌套 hu_items/SettleItem 与同义平铺字段时，先确认是否为需求或兼容所需；只有同义字段导致客户端无法判定时才要求收敛，不强制改协议。
   **硬卡**：协议流水行 / 结算分项字段抄已落盘协议。来源座必须是 `repeated`，禁止写成一对一标量。`MsgPlayerScore` / `WinLost` 不算流水协议。袋上必须有 `end_type`，分项行必须叫 `SettleItem`。袋名沿用已落盘，禁止 `MsgJuSettle` / `JuSettleItem`，禁止对向座四标量。别拿 `WinLost`/`EndGame` 当袋。整场累计不进协议、不塞进这只袋。禁止袋上再开当局/整场种类字段，禁止另开整场分项行。禁止流水袋与局终袋共号共职责（`RC-PROTO-FLOW-BAG`）。
   **硬卡（计分变化通知）**：需求写了行中全桌计分变化通知 → 系列普通段另有一只带号袋，同袋并列嵌 ①`MsgPlayerScore`（全桌当前总分）+ ①`WinLost`（本次变化值）+ 触发类型（只准 `LiuShuiType`/`kLT*`）。禁止另造总分 / 增量结构体，禁止用总分相减模拟增量，禁止只给类型不给变化值。这只袋不算流水袋、不算局终袋，禁止跟那两只共号共职责。焊上的 Step 的 Relink 都嵌这只袋（Idle 除外）；字段名沿用已落盘（`RC-PROTO-SCORE-SNAPSHOT`）。
   **硬卡（结构化展示数据）**：牌面 / 计数 / 分项等结构化展示数据，① 轻提示只有 `flag` + `seat`，装不下就按 ② 另开或扩结算袋；禁止用 `MsgActionNotify` 顶。
4. `score_type` / 方向 / `SettleItem.type` / `end_type` 保持 `int32`。阶段消息名 / Relink 名 / 三跳 / 行消息先抄已冻结阶段宏去掉 `kGameExState` 的词根，同一职责必须同一串；没有阶段宏才按职责起一次名。
   **硬卡**：禁止拿 spec 阶段编号（`ST-xxx` / `S002`）当消息词根或枚举项；阶段改号不得引起协议改名。二段重渲染必须把 `hld_flow` 的阶段宏词根回灌到三跳名，渲染前后不一致视为未完成。
   **硬卡**：禁止在 proto 另开业务 enum。`end_type` 复用框架 `kEt*`。号源在 define。禁止另拼近义换名；同一交互只准一族，另开同义族必须写明 ①② 三跳为什么装不下本次提交，写不出就不开（`RC-PROTO-STEM`）。
5. 有独立候选、提交和结果的自建阶段配一套 `Rec` / `C` / `S`；自动承接阶段不因新建而开三跳。选牌等待和结果展示不是第二只 `CreateStep`。
   **硬卡**：禁止再开 `OnXxxResult` 或第四只结果阶段消息。有独立候选下发 / 提交 / 校验的选择类阶段同样按这一组三跳处理；禁止拆成只有 `C` / `S` 的两段，也禁止把候选塞进上一阶段的结果包。
   **硬卡（复用闭集 Step 的变体不是自建阶段）**：某动作是闭集已有 Step（`play` / `c_kong` / `t_kong` / `hu` / `wait`）的别名或变体、复用该 Step 而非新建时，权限已随该 Step 的 `PowerId` 走 `MsgPower`，跟其它闭集候选同批下发，本条「`Rec` 不过 `MsgPower`」不适用于它。该变体另开的 `MsgXxxRec` / `MsgXxxS` 只装展示 / 结果细节，不是权限下发口，Relink 仍按 `RC-PROTO-RELINK-SKEL` 并入 `OnAction`。变体的 `MsgXxxRec` 同样属于该 Relink 的恢复项，必须一并嵌入；只嵌 `MsgXxxS` = 断线时拿不到候选 / 推荐，判为漏。
   **硬卡（默认独立，复用需三条件全满足）**：复用原动作提交口不是默认路径，只有同时满足才可套：① 触发时机、权限位、所属 Step 与原动作同窗（权限位不同即判不同窗，直接按独立三跳走，不再看 ②③；亮倒、扣牌这类先下放独立权限位的动作不得套出牌 `flag`）；② 原 `C` 包已有同语义提交字段（`flag` / `comb` / `mahs`），或可在原包追加同语义字段且不改变原字段含义；③ 不需要独立 `Rec` / `S` 生命周期、独立超时或逐座结果。三条件全满足 → 用原字段或原包追加字段，不新开 `MsgXxxC` / XYID；缺任一条件 → 按独立 Step / 独立窗口另建 `C`，禁止硬并。`MsgPlayC.flag` 只是条件 ② 的示范，不是通用必选口；禁止拿语义无关的 `flag`（如 `MsgPower.flag` 的庄 / 抓 / 杠）顶动作提交。用动作枚举时，公共 `ActionFlag` 已有值不改义，玩法专属值放 `scenario_<series>_enums.proto`。本卡只给判定，不替已落盘 proto 选型；具体用哪只字段、值域是枚举 / 组合号 / 位掩码，由已冻结协议合同决定。已落盘 proto 明确写 `flag` 作为提交口时按冻结执行，写独立三跳时按独立三跳，KB 不写死某一种。`flag` 只是承载字段；`ActionFlag` 只在值域是动作枚举时用，组合号 / 位掩码不用。只承担展示 / 广播、不驱动下一步、不承载权限或提交回执的 `Rec` / `S` 不算条件③的独立生命周期，可以保留；承载逐座裁定或提交回执的才算。判定只看它是否参与 `Judge` / `Check*` / `ChangeNextStep` / 失败回执：不参与才是展示-only。

### 一对一和Relink

1. 一对一：`seat` = 行归属，`from_seat` = 来源座。只看这行里有没有从别座来的东西。换入的牌、被吃碰杠走的牌 → 一对一。只有本座自己的东西 → 按座公示，只写 `seat`。结算是一对多，不是一对一。
   **硬卡**：一对一必须两字段都在。`repeated` / 名叫 `Item` / 注释写「公示」都不是免掉 `from_seat` 的理由。一对一口径不管流水行与结算分项。一对一行除座位外，从别座来的内容必须写在同一行。禁止座位一对一、内容另开平行表或只写在包级。需求含换张类行消息时，换入 / 换出字段必须同行：结果行必须同时有换出牌字段（`out_mah` / `out_mahs`）和换入牌字段（`mah` / `in_mah` / `in_mahs`）。禁止只写换入。禁止只有 `from_seat`。禁止用包顶方向、轮转、座位环顶来源座。只拦结果行，不拦 Rec 带桌级方向。按座 Rec / 公示 / 配置袋只用 `seat`。
   **硬卡**：来源座字段名单复数跟类型走、抄本消息已冻结协议：标量用 `from_seat`，容器 / `repeated` 用 `from_seats`。一对一结果行是标量 `from_seat`。流水行 / 结算分项是一对多，字段名 `from_seats`。禁止容器写成单数、标量写成复数。禁止套一对一行（标量 `from_seat` + 换入/换出内容）。别座给的分走结算袋，不走进一对一结果行。按行归属座一条，一条可挂多个来源座，禁止按来源座再拆条。禁止用一对一口径给流水补标量 `from_seat`。进桌必须有一只带号配置袋，别用 `StartGame` 顶。
   **硬卡（按座明细不成裸数组）**：按座一条的明细（漂分 / 亮倒 / 出牌 / 得分快照等）必须是 `repeated` 行消息、行内带 `seat`；禁止 `repeated int32` / `repeated uint32` 裸数组，也禁止两只 `repeated` 数组按下标对齐表达同一批按座数据。袋名沿用已落盘；没有则 `Msg` + 系列 stem + `Config`，禁止 `MsgRoomConfig`。字段名逐字抄已冻结 JSON key，一个 key 一个字段，禁止收成掩码。

2. Relink 归属：基类是一只 Idle + 单只 Relink，Idle 继承、不重写。
   系列自己有一只协议（新 XYID）：从基类那一只拿来，整只嵌入，再只加基类没有的系列字段。不按阶段另拆，不从模板整份另起。
   玩法从系列那一只拿来。玩法有差量才另建一只；没有则按照父类实现，不另声明玩法消息。
   嵌入二选一，缺一即漏：整只嵌入，或逐字段覆盖。禁止整只嵌入后再把父字段平铺到本层。阶段按需填，没有的不发。基类没有的功能不在系列协议里新造。
   系列差量记在 `relink_fields.yaml` 的 `parent_covers`：`message` 是父消息，`field` 是本层嵌入字段名，`fields` 抄父消息全部字段，再加本层增字段。禁止把正在写的本层消息写成自己的父消息。
**范围**：以下 3–5 条只用于核对嵌入父层已经拆开的消息要抄哪些字段。本层不另拆一套阶段消息，也不按阶段另算只数。
**硬卡**：Idle 出口必占，且是 Relink 声明顺序与号段的第一只；缺它 = Relink 未完成，不得用 Start 出口顶替。
   **硬卡**：Idle 禁止 `config` / 牌面；`men_feng` 以 Idle proto 为准，有则保留、无则不补。
3. 父层已经拆开时，吃 / 碰 / 杠三型 / 胡 / 听走父层 Action 消息。本层不新建这些壳。出牌 / 摸 / 胡后选路 / 结算各认父层已有的那一只。名单**只**看焊装表里父层已有的出口。
   **硬卡**：禁止另开壳：`OnWait` / `OnChow` / `OnPung` / `On*Kong` / `OnHu` / `OnSub*`。没焊 **禁止** 留空壳。嵌入父层时禁止丢掉父层已有壳，禁止只抄 common 七只就当本层差量写完。本层不因这条再新建壳。
   `OnAction` 只覆盖 Action **以及** 上列吃碰杠胡听，禁止再顶 `Play` / `Take` / `HuChoose`。框架 `Chip` 是投骰，禁止把选缺 Relink 写成 `OnChip`。禁止按阶段宏表点名（那张表只登新建 `kGameExState*`，行数不是 Relink 只数）。焊装表未落盘时，名单按 delta 对照表推会焊的 `CreateStep`（吃碰杠胡听并进 `OnAction`），外加 Idle。复用/调整=焊；不适用/不开/无吃/无做牌/不焊投骰/无听/无财神=不焊。禁止按符号全表抄齐。出牌限制是 `MsgPlayLmts`，禁止当成 `WaitStep` / `OnWait`（`RC-PROTO-RELINK-SKEL`）。
4. 下面的出口数只用于核对父层已经拆开的壳，不是本层要新建的只数。出口数 = Idle + 拆开后的会焊 `CreateStep` 数 − 吃碰杠胡听（这七只不占独立出口）− 会焊摸牌并出口。`NextTake` / `SelfTake` / `ZhuangSelfTake` 会焊合计只占一只 Take 出口。基线项单元格里用 `/` 并列的，按框架 `CreateStep` 拆开。
   **硬卡**：禁止把对照表行数当 Relink 只数。吃碰杠胡听并进 `OnAction`，禁止再拆 `OnChow` / `OnPung` / `On*Kong` / `OnHu` / `OnWait`。`Power`→`OnAction`；会焊摸牌三座→一只 `OnTake`；`Play` 仍一只。`Cancel` 不是 Step。父层主环已有 `OnAction`、`OnTake`、`OnPlay` 时，嵌入这三只都要在。本层不新建这三只。禁止把摸 / 出 / 选路也收成 `OnAction`。禁止再开 `OnNextTake` / `OnSelfTake` / `OnZhuangSelf`。
5. 词根分两路：框架类去掉 `Step`；焊装表里的自建阶段才抄已冻结 `kGameExState*` 去前缀。系列 / 玩法 Relink 字段 tag **按声明顺序从 1 起挨号**。焊上的 Step 的 Relink 按继承链嵌配置袋：系列未定型时只嵌系列袋（`game_config`），不嵌玩法增量袋。系列已定型且本玩法有系列没有的增量 key 时，系列袋后再嵌玩法增量袋（`<playtoken>_config`，仅增量 key），两份并列、跟在牌面后挨号，禁止用增量袋替换系列袋。**Idle 除外**。没有同名只时抄阶段序最近源的字段清单（本层已写 > 已落盘系列 > common）：只抄牌面和源上的 `config`，禁止把源上的 Rec/C 当牌面一起搬，禁止抄 `reserved`。发牌前抄最近发牌前 Relink（否则 `OnStart`）；发牌后、未入行牌抄最近发牌后 Relink（否则 `OnTakeFirst`）；已入行牌抄最近行牌 Relink（否则以 `OnTakeFirst` 为源再补出牌区 / 轮转 / 权限）。源上已有的 `start_game` / `ju_data` / `throw_chip` / `wall_mah` 必须留下，禁止下一阶段削掉。抄源后仍须按阶段序补已广播的阶段级 `MsgXxxS` 与无 Rec/C 的阶段级通知，禁止因源是 `OnTakeFirst` 就丢掉。
**硬卡**：禁止用框架 `kGameState*` 当 Relink 词根。禁止近义 `OnEnd` / `OnSubHu` / `OnPlayEnd`。冻了的只加不削。焊了做牌（`SpecfHandStep`）就用系列 Specf 消息，只填 `specf_power` + `specf_data`（tag 紧跟 `throw_chip`），不并进 Action、不嵌 `specf_hand`（C→S 请求不作恢复项）；没焊不留空壳。非 Spec Relink 禁止抄 `specf_power` / `specf_data`。剥掉 common 的 `reserved` 后不要留空号。自建三跳的本阶段 Rec/C/S 与其它本层增量接在最后一个字段 +1。`OnRelink` 一次 `SendScene`。禁止只进桌下发、不嵌 Relink（`RC-PROTO-RELINK-SKEL` / `RC-PROTO-RELINK-CONFIG`）。流水袋不进 Relink（行中流水可能很长，会撑爆重连包）；重连只靠当前窗 + 阶段级结果 + 结算袋恢复。禁止为省包把流水塞进重连，也禁止因重连不嵌流水就不发实时流水。
### XYID和形态

1. 号只抄开号窗表（`series_first` / `series_last` / `relink_begin` / `play_first` / `play_last`）。系列窗 = `common_protocol` 已落盘 `FIRST`/`LAST`。同窗已有对应职责的业务消息 → 名和号都沿用。脚手架把 Relink 放在 `1400` 时开号脚本视为未落号，号以开号窗的 `relink_begin` 为准。③ 空壳抄 `play_first` / `play_last`。顶层 `enum <STEM>_XYID`。只有对外消息嵌 `enum MSGID { ID = 号 }`。冻结表号必须等于本文件 `MSGID.ID`。普通号 FIRST+1 起挨号且 < relink_begin，配置袋占 FIRST+1。需求写了行中流水则普通段还要占流水袋号。重连已冻结号不改，新增按阶段顺序占本层未用号。父层已按阶段拆开时，嵌入核对用的只数 = Idle + 会焊 CreateStep − 吃碰杠胡听 − 会焊摸牌并壳。本层不按这个只数新建壳。
    **硬卡**：禁止手算另开段。禁止因阶段宏改中文或改词根而重开号、改消息名。沿用看职责，不看汉字。禁止 `系列 LAST+1`、禁止 `2200`。③ 与系列 `LAST` 之间允许空号，禁止补齐。`FIRST`/`LAST` 仅边界。只留 `FIRST`/`LAST` 只约束 ③ 空壳。② 顶层 enum 必须在 `FIRST` 与 `LAST` 之间列出全部对外业务号，与各 `message` 的 `MSGID.ID` 同号同序。禁止把 ② 写成只有边界。行消息（`*Item` / `SettleItem`）禁止嵌 MSGID、禁止占独立 XYID。无号表必须收这些行消息，禁止只列 Relink 嵌套的 ①。禁止抄另一 package Relink 号。禁止 `message MSGID { enum ID }`，禁止字段 `MSGID.ID ID = 1`。Relink 真嵌到的 ① 消息逐条进表。挨到 series_last 不够就停手，禁止越段、共号。`relink_begin` 只由开号脚本算，禁止 Agent 自选 LAST 再套公式。禁止 Relink 堆段首、普通号走进重连段、平行 `1001–1009`、`game_id×1000`、抄兄弟玩法业务号。本系列 `common_protocol` 已落盘的 1280 窗必须用，禁止因为「禁抄」就把这扇窗整扇关掉。
    **硬卡（全量重生成）**：全量重写 series proto 时普通号仍从 `FIRST+1` 挨号；开号不得把本模块上一轮 sync 的旧 proto 当已占用号。
    **硬卡（存量优先）**：本玩法已有实质实现时，先抄已落盘消息名与字段；需求没改的禁止改名、重排 XYID 或删字段。全量重编号只用于没有对应实现的首次生成。系列既有对外消息只增不削；仍被兄弟玩法使用的消息禁止删除 / 改名。
对外消息嵌套写成：

```
message MsgXxx {
  enum MSGID { NONE = 0; ID = 1281; }
  int32 field = 1;
}
```

`ID = 号` 不占 payload tag。
2. 配置袋业务字段跟创房 JSON 同一套，禁止另编档位号。XYID / `MSGID.ID` 只抄开号窗。Relink tag 按声明顺序挨号，禁止按 JSON 顺序排号，禁止拿 JSON 数字当 XYID。
3. 有 payload 必须 `import "mah_frame/protocol/lml_protocol.proto"`，禁止短路径 `lml_protocol.proto`。空壳禁止 import。顶层 `enum` / `message` 上一行必须是 `//`，禁止空行隔开。嵌套 `enum MSGID` 除外。文件头写职责和号段；业务字段行尾中文短注只说本字段。`syntax=proto3`；`package` = 文件 stem。空壳 `FIRST`/`LAST` 旁注「起始/结束标记，不实际发送」。
    **硬卡**：字段语义是花色时，`int32` 必须落框架花色枚举 `kMSNone` / `kMSWan` / `kMSTiao` / `kMSTong`。短注只写这些枚举名。禁止另编数字对照。赋值直接用枚举，禁止换算（`RC-TILE-SUIT`）。只改 `.proto`；`*.pb.cc` / `*.pb.h` 由仓库脚本生成，禁止手改，protoc 版本与参数固定。
4. Relink 重写必须照抄短注，禁止光杆字段；Idle 字段按 Idle proto（`men_feng` 以 proto 为准）。
   短注闭集：`end_wait` 等待态；`start_game` 开局；`ju_data` 局数据；`wall_mah` 牌墙；`throw_chip` 骰子；`player_mah` 手牌；`men_feng` 门风（长度 0 = 未定风位，只写本只已冻结有该字段的对局 Relink；本只没有则走 `start_game`，禁止平行填）；`specf_power` / `specf_data` 做牌；`out_mah` 已出；`turn_data` 轮转（本只已冻结有该字段才写，没有就回 2-arch 补，禁止拿邻只顶）；`power` 权限；`play_lmts` 出牌限制；`hu_ex` 可胡；`joker` 财神；`take` 摸牌（本只已冻结有该字段才写；没有则按本只已有字段组包，禁止假设 `turn_data` 一定存在）。Idle 字段按 Idle proto。
5. `MsgXxxC` 请求，`MsgXxxS` 主结果。第三跳就是 `S`，禁止改成 `End` / `Result`。独立 Recommend/Submit/Result 必须本层自建 `MsgXxxRec` / `MsgXxxC` / `MsgXxxS`。禁止用 ① `MsgSpecf*` 顶换张，禁止用 `ThrowChip` 顶定缺。三跳 `Rec` / `C` / `S` **必须**各带一个 `askid`，同次同值。`Rec` 按座下发（自建阶段不过 `MsgPower`）；`S` 用 `repeated` 行一次广播。已落盘字段只加不削。行 message 定过一次就沿用。通知仅当 payload 与 S 不同才拆；轻提示走 `MsgNotifyInfo`（只有 `flag`+`seat`）。禁每个动作再配 Info。三跳必须齐。
    **硬卡**：`Rec` 承载本次候选及需求要求的提示；有无推荐及其来源由需求与基线决定，禁止仅凭消息名添加推荐。本跳客户端要展示、服务端裁定、且已有 ① / 配置袋复算不唯一的字段，必须落在本跳对外消息上（落哪只看需求）。禁止用「某只 ① 已有近义语义」不加字段。禁止把本局取值写死。`C` 是提交跳，只带玩家选定的牌。选牌前要展示的桌级方向必须落在 `MsgXxxRec`（桌级 `int32`）。禁止只写在 `MsgXxxS`。禁止用 `ThrowChip` / 色子 / 配置袋交差。禁止另开第四只方向消息。`S` 可再带同值。有没有这只方向看需求（`RC-PROTO-STAGE-TRIPLET`）。
   **硬卡（托管 / 自动摸打不进业务协议）**：托管、自动摸打不走本玩法 `Msg*`；服务端落地是 `CommonGameLogic` 已给出通用实现的 `OnBotStatus` / `OnBotAction` / `OnBotAutoAction` / `OnBotAutoStatus`。禁止为托管 / 自动摸打在玩法 proto 里另开 `MsgXxxRec` / `MsgXxxC` / `MsgXxxS`；某系列历史上开过这类协议不算可抄的先例。
   **硬卡（房间层交互不进对局协议）**：表情、快捷语、语音/麦克风、喇叭这类纯房间交互，与托管同属房间层，玩家点了只影响本机表情或房间状态，不进对局 `Msg*`、不占 XYID；对局侧只为它们保留「无」处置。

### 协议字段来源与基数

- 类型与基数以冻结 `.proto` 为准：标量用 `set_`，`repeated` 用 `add_` / `mutable_`。
- 每个字段写取值口（`GetSvrData()->` / `GetSvrCfg()->` / `GetAlgorithm()->` 或常量）。
- 字段名只从冻结表抄；缺字段回上游补，不在本阶段造。

- 准备、入座、返回大厅、解散结果走房间层协议；对局协议只发对局事实，禁止为准备态开系列消息或塞流程袋。
- 结算消息对齐基类 `MsgResultHu`：`end_type`、`hu_items`、`win_losts`、`player_score`、分项、按座牌面、余牌；番型与倍数只放 `hu_items`。
- 局内中间状态（承包、摊数、落地）按业务对象取语义名（`Msg<业务对象>Notify`）单条广播；`Msg*Flow` 只留给行中流水袋（`FlowRecord`），禁止拿流水袋装承包/摊数；基类通知值域不足时禁止硬塞常量或改框架枚举。

### 上游协议复用（硬卡）

1. 系列已有协议：复用已有消息、号段、枚举；单条消息/字段缺失 → 在玩法 `protocol/<game>_protocol.proto` 追加，禁止补 common、禁止按首款重写、禁止重定义/重编号/覆盖。
2. 系列协议从基类那一只拿来，系列自己落一只，只加基类没有的字段。禁止把脚手架或模板工程当这只协议。
3. 基类也没有：只在缺口那一层补。模板只读，禁止用模板覆盖已有代码，禁止整份另起。
4. 号段仍从 `xyid_window`；禁止因复用另开平行袋或换名。

### 重连协议归属（硬卡）

1. 系列 Relink：系列自己一只（新 XYID），从基类那一只拿来，整只嵌入再加系列差量。不另拆阶段消息。
2. 玩法 Relink：从系列那一只拿来。有玩法差量才另建一只；没有则按照父类实现。
3. 对 common/系列 Relink 的任何改动必须有本轮变更单 / waiver，否则判失败。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `FIRST` / `LAST` | 仅边界；③ 空壳可只留这两只；② 禁止只留边界；禁当业务号；数字只抄开号窗 |
| `enum MSGID { ID = 号 }` | 每只对外消息内嵌；`Msg*Item` / `SettleItem` 禁止嵌、禁止占号；禁止字段 `MSGID.ID ID = 1` |
| `seat` / `from_seat` / `from_seats` | `seat`=行归属。一对一结果行用标量 `from_seat` + 同行内容。流水行 / 结算分项用 `repeated from_seats`。按座公示只用 `seat`。禁容器写成 `from_seat`，禁标量写成 `from_seats`，禁换入/换出内容套进流水 |
| `askid` | 询问序号；自建三跳 `Rec` / `C` / `S` 三只都带、同次同值 |
| `SettleItem` / `end_type` | 分项行字段抄已落盘协议；袋上结束类型；只装当局；禁止另开整场分项行 |
| `Msg` + 系列 stem + `Config` | 配置袋名；本系列已落盘的 `MsgGameConfig` 沿用基线正名；禁止 `MsgRoomConfig`，禁止再并存系列名第二只 |
| `Msg` + 系列 stem + `Settle` / `MsgFlowS` | 未落盘时局终袋 / 流水袋正名；同一只袋只准一个名。本系列已落盘的 `MsgGameConfig` / `MsgSettle` 沿用基线正名，禁止再并存系列名第二只 |
| 配置袋全量 | 系列袋逐 key 覆盖基类/本系列全部配置字段；玩法增量袋只装系列没有的新增/调整 key，不复述系列 key；各自覆盖完整，禁止只抄一部分 |
| `MsgJoker` / `WinLost` / `MsgHuEx`+`MsgHuItem` / `CombInfo` | 能力硬拦，禁止平行全家桶 |
| 本层 Relink / Idle | 系列从基类拿一只，系列自己一只再加差量；玩法无差量则按照父类实现；Idle 继承不重写 |
| Action/出/选路/结算 Relink 11 型 | 只用于父层已拆开的逐字段核对。整只嵌入 `RelinkSceneBase` 后禁止再平铺。逐字段时 `OnAction` 与 `OnPlay` / `OnHuChoose` / `OnResult` 同套 11 型：`lml_protocol.MsgEndWait`、`MsgStartGame`、`MsgJuData`、`MsgThrowChip`、`MsgWallMah`、`repeated MsgPlayerMah`、`repeated MsgOutMah`、`MsgTurnData`、`MsgPower`、`MsgPlayLmts`、`repeated MsgHuEx`；其后追加已广播阶段级 `MsgXxxS`；`OnResult` 再加结算袋；禁现场 S；吃碰杠胡听不另开壳 |
| `OnTake` / `MsgTake` | 只约束 Relink；会焊摸牌三座共用一只；嵌 `MsgPlayLmts` + 发牌后牌面；本阶段已冻结有 `take` 才嵌 `MsgTake`，没有就按已有字段组包（缺字段回 2-arch，禁止假设 `turn_data` 存在）；已入行牌补出牌区；禁止嵌 Action 的 `MsgPower` / `HuEx` |
| `PlayStep` / `HuStep` / `ResultStep` / `ZhuangStep` | 类名去 `Step`；禁止 `OnSub*` / `OnPlayEnd` / `OnEnd` / `OnBanker` |
| `OnZhuang` / `MsgJuData` | 定庄及更后必须嵌局数据；`OnStart` 可不嵌；禁止抄开局包漏掉 |
| Idle 消息 | 字段按当前系列 proto（`flag` 及是否带 `men_feng`）；禁止 `config` / 牌面 |
| `kGameExState*` 去前缀 | 只给焊装表里自建那一行起三跳 / Relink 名；不决定 Relink 只数；禁止拿 `kGameState*` 顶 |
| `MsgXxxRec` / `MsgXxxC` / `MsgXxxS` | `Rec`=候选或提示，是否推荐按需求；选牌前桌级方向落 Rec；`C`=提交；`S`=主结果 |
| `score_type` / 过程方向 / `end_type` | 字段 `int32`；号源在 define；`end_type` 复用 `kEt*`；禁止在 proto 另开业务 enum |
| 花色 `suit` | `kMSNone` / `kMSWan` / `kMSTiao` / `kMSTong`；禁数字对照注 |
| `game_config` / `<playtoken>_config` | Relink 嵌配置袋字段名；系列袋固定 `game_config`。系列未定型只嵌系列袋。系列已定型且有增量 key 时，玩法增量袋 `<playtoken>_config` 紧随其后；Idle 不嵌；禁止用增量袋替换系列袋 |
| 计分变化通知袋 | 需求写了才开；嵌 ①`MsgPlayerScore` + ①`WinLost` + `LiuShuiType`；不算流水 / 局终袋；焊上的 Step Relink 都嵌；Idle 不嵌 |
| `mah_frame/protocol/lml_protocol.proto` | 有 payload 的唯一 import 路径；禁止短路径 `lml_protocol.proto` |
| 既有 `Msg*` | 只增不削；仍被兄弟玩法使用的禁止删除 / 改名；删除或改名要有已冻结 proto 与本轮授权 |
| `*.pb.cc` / `*.pb.h` | 生成物；只改 `.proto` 并用仓库脚本生成；protoc 版本与参数固定；禁止手改 |
| 门禁 baseline | 只能用目标玩法冻结 proto；参考全量含兄弟玩法消息，不能直接当只增基线，否则把未纳入范围的消息误报成删除 |

## 4. 反例

1. Relink 插进普通业务段，或文件里声明顺序与枚举 XYID 顺序不一致。
2. 吃碰杠胡听另开 `OnWait` / `OnChow` / `OnPung` / `On*Kong` / `OnHu` / `OnSub*`；没焊还留空壳；只抄 common 七只骨架；把摸 / 出 / 选路也收成 `OnAction`；拆 `OnNextTake` / `OnSelfTake` / `OnZhuangSelf`；为选牌 / 结果各开 `OnXxxResult`；或整只嵌入 `RelinkSceneBase` 后又把基类字段平铺一遍；或逐字段核对时 `OnAction` / 出 / `OnHuChoose` / `OnResult` 缺 11 型或削掉 `start_game`；或这些壳嵌 `MsgTake` / `MsgPlayS` / `MsgPungS` / `MsgKongS`；或 `OnTake` Relink 本只没有 `take` 却嵌 `MsgTake`、漏 `MsgPlayLmts`、抄上 `MsgPower` / `HuEx`；或 `OnTakeFirst` 本只没有 `men_feng` 却另开；或 11 型齐了却不嵌已广播的阶段级 `MsgXxxS` / 无 Rec/C 的阶段级通知。
3. 三跳任一只丢掉 `askid`，或三只不同值；或 `Rec` 只有推荐，本跳要展示且复算不唯一的字段用近义 ① 交差；或选牌前桌级方向只写在 `S` / 用 `ThrowChip` 交差 / 另开第四只方向消息。
4. `*Item` / `SettleItem` 嵌 `MSGID` 或占独立 XYID；或结算袋无 `end_type`、另起 `MsgJuSettle`、`SettleItem` 写成对向座四标量、袋上再开当局/整场种类、另开整场分项行。；配置袋按中文另拼 key，或用 `StartGame` / JSON 顶配置袋；或花色字段用数字对照注，不用 `kMS*`；或在 proto 另开过程整数 enum。
5. 把复用闭集 Step 的别名 / 变体当自建阶段套「`Rec` 不过 `MsgPower`」另开权限口，或反过来当框架吃碰杠胡听、删掉它本该有的 `Rec`/`C`/`S` 展示细节。
6. 本阶段 Relink 嫌字段多省掉 `C` 但 `S` 只有聚合值逐座算不出，或反过来 `S` 已逐座覆盖却多余嵌一份 `C`。
7. 需求写了行中全桌计分变化通知却只给触发类型、不嵌 ①`WinLost`；或另造增量 / 总分结构体；或拿这只袋顶流水袋 / 局终袋；或开了袋却不嵌进 Relink。
8. 把兄弟玩法仍在用的系列消息整批删除，只留本次新增三跳；或手改 `*.pb.cc` / `*.pb.h`，或用不同 protoc 版本重生成导致整文件 diff。

## 5. RC-*

一类：`RC-PROTO-LAYER`。一类：`RC-PROTO-SHELL`。一类：`RC-PROTO-FREEZE-ID`。一类：`RC-PROTO-STAGE-HOP`。一类：`RC-PROTO-MSGID-NEST`。一类：`RC-PROTO-XYID-WINDOW`。一类：`RC-PROTO-STAGE-TRIPLET`。一类：`RC-PROTO-SETTLE-BAG`。一类：`RC-PROTO-SCORE-SNAPSHOT`。一类：`RC-PROTO-ONE-TO-ONE`。一类：`RC-PROTO-RELINK-PRIOR`。一类：`RC-PROTO-RELINK-DEDUP`。一类：`RC-PROTO-RELINK-CONFIG`。一类：`RC-PROTO-RELINK-SKEL`。一类：`RC-PROTO-STEM`。
### 硬卡：存量优先与 helper 命名

- 新增消息前必须对照 `code_root` 现有 proto；同职责已有消息则沿用名字与号，只追加字段，禁止平行消息。
- helper 行消息统一 `*Item` / `*Record` 结尾；禁止 `Msg` 前缀且无独立 `MSGID` 的 helper（会被脚本误判为对外消息）。
- 同一 helper 只定义一次；禁止改名既有 helper 造成兄弟玩法回归。

### 6. 玩法层消息与系列层的分层规范（隶属 §5）

- 下面玩法增量袋和玩法 Relink 只用于已有系列。系列未定型时不启用，新增落 ②，③ 只留空壳。
- 系列层（②）是共用基线：现有消息名、号、字段一律不改、不删、不重定义，新玩法只引用。
- 玩法层（③）所有顶层消息统一带玩法 token 前缀 `Msg<玩法Token><业务名>`，禁止复用系列顶层消息名：
  - 配置袋 `Msg<玩法Token>Config`（层内至多一只，只装系列没有的增量 key，不改写系列袋）
  - 重连 `Msg<玩法Token>RelinkOn<阶段>`
  - 通知 / 计分 / 结算 / 行牌等其余顶层消息同理，不得裸用系列名
- 被嵌套引用、无 `MSGID` 的 helper 用 `*Item` / `*Record` 结尾，不带 `Msg` 前缀。
- 号段：玩法普通消息从 `play_first+1` 起；玩法 Relink 取 `play_relink_begin..play_last`；系列 Relink 仍用 `relink_begin..series_last`。
- 配置袋：系列、玩法各至多一只；系列袋装基类全量，玩法袋只装系列没有的新增/调整 key；`hld_config` 的每个 key 只落继承链最深的一层，同 key 双登记视为冲突。
- Relink 按继承链嵌配置袋：系列未定型只嵌系列袋。系列已定型且有增量 key 时，系列袋与玩法增量袋成对并存。除此之外不允许再嵌其它层同名消息；跨层同 key 一律判冲突，按 `registry` 的 `layer` 判归属与号段。

- 结算袋优先复用系列结算消息（如 `Msg<系列>ResultHu` / `SettleItem`）；系列已含结束类型、得失分、分项与明细时，玩法层不得再起同名或平行结算袋，Relink 直接嵌系列结算消息。

### 可修改范围（唯一判据）

| 范围 | 可写 | 约束 |
| --- | --- | --- |
| 框架 */mah_frame/** | 否 | 只引用 ① |
| 系列 */common_game/**（含系列 proto） | 否 | 名/号/字段一律只读，新玩法只引用 |
| 玩法 <game>_server/** | 是 | 新增文件；协议用 Msg<玩法Token>* |
| 本轮 xtemp/<module>/** | 是 | 设计与报告产物 |

基类不够时的决策顺序（不许跳级）：
1. 复用基类现有字段 / 消息；
2. 玩法层开差异消息（Msg<玩法Token><业务名>），先发差异再发基类消息；
3. 仅当「下一款也会发」且经授权，才允许对系列做**只增**（记 waiver）。

分层 / 编号 / 复用判定只允许**一处实现**（规划产物
untime/proto_plan.yaml）；闸门只读规划，禁止各自重判。
