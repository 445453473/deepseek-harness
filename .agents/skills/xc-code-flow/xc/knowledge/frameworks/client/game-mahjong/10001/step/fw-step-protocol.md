# 客户端协议注册

> 协议分三段：① lml 框架协议 → ② common 系列 → ③ 玩法私有。
> 注册入口：`BaseMahController.addXYCmd` / `initBaseXYListen` / `addRecoverCmd`。

## 1. 协议三层

| 层 | 文件 | 枚举 | 标记 |
| --- | --- | --- | --- |
| ① lml 框架 | `base_mahjong/protocol/lml_protocol.ts` | `LML_XYID` | protobuf 生成，所有玩法共用 |
| ② {series} 系列 | `script/protocol/{series}_protocol.ts` | `{SERIES}_XYID` | 重连协议号 + `MsgRelinkOn*` 消息（段 1280–1536） |
| ③ 玩法私有 | `script/protocol/{game}_protocol.ts` | `{GAME}_XYID` | protobufPackage `{game}_protocol`；**段 1936–2136**（`{GAME}_FIRST=1936`/`{GAME}_LAST=2136`） |

### 1.1 lml_protocol.ts 关键枚举（真相源，`LML_XYID` 部分）

| XYID | 数值 | 方向 | 说明 |
| --- | --- | --- | --- |
| `MLXY_FIRST` | 768 | — | 框架协议起始 |
| `MLXY_START_GAME` | 769 | S→C | 开始游戏 |
| `MLXY_END_GAME` | 770 | S→C | 结束游戏 |
| `MLXY_RELINK_ENTER` | 771 | S→C | 重连 |
| `MLXY_JU_DATA` | 772 | S→C | 局数据 |
| `MLXY_WALL_MAH` | 773 | S→C | 牌墙 |
| `MLXY_THROW_CHIP` | 774 | S→C | 骰子 |
| `MLXY_TAKE_FIRST` | 775 | S→C | 发牌 |
| `MLXY_END_WAIT` | 776 | C↔S | 等待结束 |
| `MLXY_JOKER` | 777 | S→C | 财神数据 |
| `MLXY_DRAWN` | 778 | S→C | 流局 |
| `MLXY_POWER` | 779 | S→C | 权限 |
| `MLXY_TAKE` | 781 | S→C | 抓牌 |
| `MLXY_PLAY_C` | 782 | C→S | 出牌 |
| `MLXY_PLAY_S` | 783 | S→C | 出牌 |
| `MLXY_CANCEL` | 784 | C→S | 过 |
| `MLXY_HU_C` | 785 | C→S | 胡 |
| `MLXY_HU_EX` | 787 | S→C | 和牌协议 |
| `MLXY_CHOW_C` | 788 | C→S | 吃 |
| `MLXY_CHOW_S` | 789 | S→C | 吃 |
| `MLXY_PUNG_C` | 790 | C→S | 碰 |
| `MLXY_PUNG_S` | 791 | S→C | 碰 |
| `MLXY_KONG_C` | 792 | C→S | 杠 |
| `MLXY_KONG_S` | 793 | S→C | 杠 |
| `MLXY_PLAY_LMTS` | 795 | S→C | 出牌限制 |
| `MLXY_WAIT_C` | 797 | C→S | 报听 |
| `MLXY_WAIT_S` | 798 | S→C | 报听 |
| `MLXY_PLAYER_MAH` | 801 | S→C | 玩家牌（重连/旁观） |
| `MLXY_OUT_MAH` | 803 | S→C | 出的牌（重连/旁观） |
| `MLXY_TURN_DATA` | 804 | S→C | 巡数据（重连/旁观） |
| `MLXY_SPECF_POWER` | 807 | S→C | 做牌权限 |
| `MLXY_SPECF_DATA` | 808 | S→C | 做牌数据 |
| `MLXY_SPECF_HAND` | 809 | C→S | 做手牌 |
| `MLXY_SPECF_TAKE` | 810 | C→S | 做抓牌 |
| `MLXY_WAIT_INFOS` | 812 | S→C | 听牌信息 |
| `MLXY_ACTION_NOTIFY` | 815 | S→C | 动作通知 |
| `MLXY_RELINK_ON_IDLE` | 900 | S→C | 空闲重连（默认重连） |
| `MLXY_LAST` | 901 | — | 框架协议结尾 |

> 另有框架预留枚举：`MLXY_REPLACE=780`/`MLXY_REPLACE_FIRST=796`/`MLXY_FLOWER=800`/`MLXY_NOTIFY_INFO=813`/`MLXY_PLAYER_SCORE=814`/`MLXY_SPECF_WALL=816`（无对应局内 Cmd 处理类，供玩法按需扩展）。

## 2. 局内协议处理器（① lml，25 个文件）

> 文件名带两位阶段号（`BaseMah{NN}{语义}Cmd.ts`），**类名不带阶段号**（`BaseMah{语义}Cmd`）。
> 25 个局内 Cmd 由 `BaseMahController.initBaseXYListen()` 统一注册（`addXYCmd(new BaseMahXxxCmd(this))`）。
> **硬约束：每个 S→C（服务端→客户端）协议必须有一个对应 Cmd 文件**（如 `MLXY_PLAY_S=783` → `BaseMahPlayCmd`）；C→S 协议走 Controller `send{Action}` 封装，不需要 Cmd。方向判定看协议注释 `S-->C`/`C-->S`（清单来源与筛选见 `rules/fw-rules-cmd.md` §0）。框架里 `MLXY_RELINK_ENTER`/`MLXY_PLAYER_SCORE`/`MLXY_NOTIFY_INFO` 等枚举存在但无处理类，属框架预留，玩法新增 S→C 协议时须同步配套 Cmd。

| 文件（NN） | 类名 | XYID | 职责 |
| --- | --- | --- | --- |
| `BaseMah01StartGameCmd.ts` | `BaseMahStartGameCmd` | `MLXY_START_GAME=769` | 开局：写 maxWallNum/base_score/bot_time，派发 `StartGame` |
| `BaseMah02EndWaitCmd.ts` | `BaseMahEndWaitCmd` | `MLXY_END_WAIT=776` | 结束等待：写 endWaitAskid，派发 `EndWait` |
| `BaseMah02JuDataCmd.ts` | `BaseMahJuDataCmd` | `MLXY_JU_DATA=772` | 局数据：写 zhuangSeat/dongFengSeat，派发 `JuData` |
| `BaseMah02SpecfCmd.ts` | `BaseMahSpecfCmd` | `MLXY_SPECF_DATA=808` | 做牌数据：写 specfMah，派发 `SpecfData` |
| `BaseMah02SpecfPowerCmd.ts` | `BaseMahSpecfPowerCmd` | `MLXY_SPECF_POWER=807` | 做牌权限：写 specfPower/specfLoaclSeat，派发 `SpecfPower` |
| `BaseMah02ThrowChipCmd.ts` | `BaseMahThrowChipCmd` | `MLXY_THROW_CHIP=774` | 扔骰子：写 dice/diceSeat，派发 `ThrowChip` |
| `BaseMah02WallMahCmd.ts` | `BaseMahWallMahCmd` | `MLXY_WALL_MAH=773` | 牌墙：写 wallLeftNum/resetWall，派发 `WallMah` |
| `BaseMah04JokerCmd.ts` | `BaseMahJokerCmd` | `MLXY_JOKER=777` | 财神：写 jokerPos/jokerValues/sortRule，派发 `Joker` |
| `BaseMah04TakeFirstCmd.ts` | `BaseMahTakeFirstCmd` | `MLXY_TAKE_FIRST=775` | 发牌：写 hands/takeWalls，派发 `TakeFirst` |
| `BaseMah06TakeCmd.ts` | `BaseMahTakeCmd` | `MLXY_TAKE=781` | 摸牌：写 hands/mopais，派发 `TakeMah` |
| `BaseMah07PlayLmtsCmd.ts` | `BaseMahPlayLmtsCmd` | `MLXY_PLAY_LMTS=795` | 出牌限制：写 playLmtsValueMap，派发 `PlayLmts` |
| `BaseMah07PowerCmd.ts` | `BaseMahPowerCmd` | `MLXY_POWER=779` | 权限：写 curPowerSeat/curPower/curPowerAskid + 供选列表，派发 `Power` |
| `BaseMah08PlayCmd.ts` | `BaseMahPlayCmd` | `MLXY_PLAY_S=783` | 出牌（S→C）：写 outs/hands，派发 `PlayMah` |
| `BaseMah09ChowCmd.ts` | `BaseMahChowCmd` | `MLXY_CHOW_S=789` | 吃：写 combos，派发 `ComboMah` |
| `BaseMah09PungCmd.ts` | `BaseMahPungCmd` | `MLXY_PUNG_S=791` | 碰：写 combos，派发 `ComboMah` |
| `BaseMah09KongCmd.ts` | `BaseMahKongCmd` | `MLXY_KONG_S=793` | 杠：写 combos，派发 `ComboMah` |
| `BaseMah09TingCmd.ts` | `BaseMahTingCmd` | `MLXY_WAIT_S=798` | 报听（S→C）：算 tingSeat（局部变量，未写 gameData），派发 `TingState` |
| `BaseMah10HuExCmd.ts` | `BaseMahHuExCmd` | `MLXY_HU_EX=787` | 和牌：写 huFanIds/huFanPoints/huIdx/huTypes/hands/mopais/combos，点炮移除 fromSeat 出牌，派发 `HuMah`（带 isPopOut/fromSeat） |
| `BaseMah10WaitInfoCmd.ts` | `BaseMahWaitInfoCmd` | `MLXY_WAIT_INFOS=812` | 听牌信息：写 canTingVaule/curTingVaule，派发 `WaitInfo` |
| `BaseMah11DrawnCmd.ts` | `BaseMahDrawnCmd` | `MLXY_DRAWN=778` | 结束后摊牌/流局：写 endType/hands，派发 `Drawn` |
| `BaseMah21PlayerMahCmd.ts` | `BaseMahPlayerMahCmd` | `MLXY_PLAYER_MAH=801` | 手牌快照（重连/旁观），派发 `PlayerMah` |
| `BaseMah22OutMahCmd.ts` | `BaseMahOutMahCmd` | `MLXY_OUT_MAH=803` | 出牌区快照（重连/旁观），派发 `OutMah` |
| `BaseMah23TurnDataCmd.ts` | `BaseMahTurnDataCmd` | `MLXY_TURN_DATA=804` | 回合快照（重连/旁观），派发 `JustOut` |
| `BaseMah90ActionNotIfyCmd.ts` | `BaseMahActionNotIfyCmd` | `MLXY_ACTION_NOTIFY=815` | 动作通知（调试用，仅 console.warn） |
| `BaseMah99EndGameCmd.ts` | `BaseMahEndGame` | `MLXY_END_GAME=770` | 结束：派发 `EndGame` |

> 每个 Cmd：构造器赋值 `xyid`；`dealXY`(入口) → `decodeData`(解码) → `dealData`(写数据 + dispatch)。注册走 `BaseMahController.initBaseXYListen()`。

## 3. 重连协议

### 3.1 重连机制

| 步骤 | 说明 |
| --- | --- |
| 注册 | `addRecoverCmd(cmd)` → 按 `cmd.states` 数组注册到 `_RecoverDealFun[state]` |
| 触发 | `gameSceneBack(state, sceneData)` → 设 `isRelink`/`gameState`，`state<=0` 返回 → `_RecoverDealFun[state].dealData(sceneData)` |
| 流程 | `dispatch(RelinkStart)` → 复用局内 Cmd `dealData` 重放 → `isRelink=false` → `dispatch(RelinkEnd)` |
| states | `cmd.states` 用**游戏状态枚举** `{PlayKey}MahGameState` 成员（START/BANKER/CHIP/…），**不是** `{SERIES}_RELINK_ON_*` |
| xyid | `cmd.xyid` 用 `{SERIES}_XYID.{SERIES}_RELINK_ON_*`，决定收包路由 |

### 3.2 重连协议号（真相源 `{series}_protocol.ts`，`{SERIES}_XYID`，7 个）

| 协议号 | XYID | 消息体 | 说明 |
| --- | --- | --- | --- |
| 1400 | `{SERIES}_RELINK_GAME_IDLE` | `MsgRelinkOnGameIdle` | 空闲重连（`men_feng`） |
| 1401 | `{SERIES}_RELINK_ON_START` | `MsgRelinkOnStart` | 开始：end_wait/start_game/men_feng |
| 1402 | `{SERIES}_RELINK_ON_SPECF` | `MsgRelinkOnSpecf` | 做牌：+ju_data/wall_mah/throw_chip/specf_power/specf_data |
| 1403 | `{SERIES}_RELINK_ON_TAKEFIRST` | `MsgRelinkOnTakeFirst` | 发牌：+ju_data/wall_mah/throw_chip/player_mah |
| 1404 | `{SERIES}_RELINK_ON_ACTION` | `MsgRelinkOnAction` | 行牌：+out_mah/turn_data/power/play_lmts/hu_ex |
| 1405 | `{SERIES}_RELINK_ON_SUB_HU` | `MsgRelinkOnSubHu` | 胡中途：+out_mah/turn_data/hu_ex |
| 1406 | `{SERIES}_RELINK_PLAY_END` | `MsgRelinkOnPlayEnd` | 打牌结束：+out_mah/hu_ex |

> `{SERIES}_FIRST=1280`、`{SERIES}_LAST=1536` 为段边界。7 个重连协议号均为框架能力，玩法按需为每个状态实现 `{PlayKey}MsgRelinkOn*Cmd` 并 `addRecoverCmd` 注册。

### 3.3 10001 模板重连处理器（`script/protocol/recoverCmd/`）

| 处理器类 | xyid | states（`XxxMahGameState`） | 重放的局内 Cmd |
| --- | --- | --- | --- |
| `XxxMsgRelinkOnStartCmd` | `{SERIES}_RELINK_ON_START` | `[START]` | end_wait/start_game → `MLXY_START_GAME` |
| `XxxMsgRelinkOnSpecfCmd` | `{SERIES}_RELINK_ON_SPECF` | `[BANKER, CHIP, SPECF]` | +ju_data/throw_chip/wall_mah/specf_data/specf_power |
| `XxxMsgRelinkOnTakeFirstCmd` | `{SERIES}_RELINK_ON_TAKEFIRST` | `[JOKER, TAKE_FIRST]` | +ju_data/throw_chip/wall_mah/player_mah |
| `XxxMsgRelinkOnActionCmd` | `{SERIES}_RELINK_ON_ACTION` | `[ACTION, BANKER_TAKE, NEXT_TAKE, SELF_TAKE, SUB_WAIT, SUB_CHOW, SUB_PUNG, SUB_M_KONG, SUB_C_KONG, SUB_T_KONG, SUB_HU, SUB_PLAY, HU_CHOOSE]` | +out_mah/turn_data/play_lmts/power/hu_ex |

## 4. 发包封装（真相源 `BaseMahController.ts`）

| 方法 | 编码 | 说明 |
| --- | --- | --- |
| `sendEndWait()` | `MsgEndWait.encode({seat,type,askid})` | `MLXY_END_WAIT`，askid=`endWaitAskid` |
| `sendPlay(mah, seat?)` | `MsgPlayC.encode({flag,seat,mah,askid})` | `MLXY_PLAY_C` |
| `sendCancel(seat?)` | `MsgCancel.encode({flag,seat,askid})` | `MLXY_CANCEL` |
| `sendHu(seat?)` | `MsgHuC.encode({flag,seat,askid})` | `MLXY_HU_C`（**不带 mah**） |
| `sendChow(comb, seat?)` | `MsgChowC.encode({flag,seat,comb,askid})` | `MLXY_CHOW_C`（传 `ICombInfo`） |
| `sendPung(comb, seat?)` | `MsgPungC.encode({flag,seat,comb,askid})` | `MLXY_PUNG_C`（传 `ICombInfo`） |
| `sendKong(comb, seat?)` | `MsgKongC.encode({flag,seat,comb,askid})` | `MLXY_KONG_C`（传 `ICombInfo`） |
| `sendTing(seat?)` | `MsgWaitC.encode({flag,seat,askid})` | `MLXY_WAIT_C`（**不带 mah**） |
| `sendSpecfHand(handMahs, localSeat, finish?)` | `MsgSpecfHand.encode({seat,mahs,end_flag})` | `MLXY_SPECF_HAND`，seat 转服务端 |
| `sendSpecfTake(mahs, localSeat, takeDir?)` | `MsgSpecfTake.encode({seat,mahs,take_dir})` | `MLXY_SPECF_TAKE` |

> 出牌/胡/吃/碰/杠/听/过统一带 `askid = gameData.curPowerAskid`。吃碰杠传 `ICombInfo`（`flag`/`from_seat`/`mahs`/`in_mahs`），由 View 层 `curPowerCombosChi/Peng/Gang` 供选。

## 5. 禁止

- 禁止客户端私造与 hld/proto 不一致的 cmd 名
- 禁止绕过 `BaseMahController.send()` 直调 `tableController.sendMsgToServer`
- proto→TS 生成归 `4-code`，3-design-detail 不生成 `*_protocol.ts` 真内容
- 禁止绕 `addXYCmd` 私注册协议
