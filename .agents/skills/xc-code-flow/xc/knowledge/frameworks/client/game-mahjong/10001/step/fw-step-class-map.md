<!--
@xc.asset id: fw-step-class-map
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: client class map
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 客户端基类地图（弱模型 · ①用父类）

> 全模块总则：①优先用父类 → ②继承重写 → ③最后自建。
> 路径相对 `assets/<gameId>/`。本表只列**职责与落点**，不贴源码。
> 真实锚点以 `xcodeDev/game/client/assets/10001` 为准。

## 1. 四层架构

| 层 | 路径 | 角色 | 复用方式 |
| --- | --- | --- | --- |
| 平台/大厅公共 | `assets/common_game/`、`assets/biz_modules/gameBaseModule/` | 桌面中枢 `TableData`、房间规则 `BoxRoomData`、收发桥 `tableController`、通用基类 `BaseGameController`、层序枚举 `FuiCommonGameViewSorting`、结算 View | npm 包 / 共享目录 |
| 麻将品类公共 | `assets/biz_modules/mahModule/` | 牌定义 `MahDefine`、2D 牌控件 `Mah2D*_Box`、手牌基类 `TouchHandCardsBase_Box` | `import from "mahModule"` |
| 麻将局内公共 | `assets/<gameId>/base_mahjong/` | 局内流程/数据/协议/控件控制器（`Base*` 前缀） | **整份拷贝进各玩法** |
| 玩法专属 | `assets/<gameId>/script/` | 入口/视图/音效/听牌算法/状态枚举/私有协议段（`{PlayKey}*` 前缀） | 每玩法一套 |

## 2. 局内公共层核心类（`base_mahjong/`）

| 文件 | 类名 | 职责 | ①/②/③ |
| --- | --- | --- | --- |
| `control/BaseMahController.ts` | `BaseMahController` | 总控：`implements BaseGameController`，网络收发/协议注册/结算组装/复盘 | ① |
| `control/BaseMah2DViewController.ts` | `BaseMah2DViewController` | 2D 控件控制器：`@gf.bean()`，`@gf.listen` 驱动手牌/出牌/牌墙/组合牌控件 | ① |
| `data/BaseMahGameData.ts` | `BaseMahGameData` | 局内数据模型（字段全表见 `data/fw-data-model.md`） | ① + ② |
| `config/BaseMahDefine.ts` | 事件常量 + 类型 + 工具 | 三组事件 + `TingType`/`EndType`/`HuType2String`/`IBoxRoomMahResult`/工具函数 | ① |
| `protocol/BaseMahCmdBase.ts` | `BaseMahCmdBase` | 协议处理器基类（abstract）：`xyid`/`states`/`_gameData`，抽象 `dealXY`/`decodeData`/`dealData` + `dispatch` | ① |
| `protocol/gameCmd/BaseMah{NN}*Cmd.ts` | `BaseMah*Cmd`（类名不带 NN） | 25 个局内协议处理器（`initBaseXYListen` 注册 24 个） | ① |
| `protocol/lml_protocol.ts` | `LML_XYID` + Msg | protobuf 生成的框架协议枚举与消息 | ① |
| `component/BaseMahDeskCenter.ts` | `BaseMahDeskCenter` | 牌桌中心控件：计时器、骰子动画、方位灯光 | ①（`setDongFengSeat` ② 覆写实例） |

### 2.1 BaseMahController 方法清单（真相源 `BaseMahController.ts`）

> `implements BaseGameController`，非 bean。**协议注册入参是 Cmd 对象**（`addXYCmd(xycmd)`），不是 `(xyid, cmd)`。

| 方法 | 签名意图 | ①/②/③ |
| --- | --- | --- |
| `addXYCmd(xycmd)` | 注册局内协议处理器（入参 Cmd 对象，写 `cmdList` + `_xyDealFun`） | ① |
| `addXYListen(xyid, dealFun)` | 底层注册：按协议号挂处理函数 | ① |
| `addRecoverCmd(xycmd)` | 按 `cmd.states` 注册重连处理器（入参 Cmd 对象） | ① |
| `addRecoverListen(stateId\|[], dealFun)` | 底层注册：按状态号/数组挂重连处理函数 | ① |
| `initBaseXYListen()` | 批量注册 25 个局内 Cmd（`addXYCmd(new BaseMahXxxCmd(...))`） | ① |
| `initOtherXYListen()` | 玩法扩展 Cmd 注册入口（基类空，③ 覆写） | ③ |
| `initRecoverListen()` | 重连 Cmd 注册入口（基类空，Controller 子类重写） | ③ |
| `svrPushToClient(tableid, xyid, playData, justUpdateData?)` | 收包路由：`_xyDealFun[xyid]` | ① |
| `gameSceneBack(state, sceneData)` | 重连收包路由：设 `isRelink`/`gameState`，`state<=0` 直接返回 | ① |
| `send(xyid, req)` | 发包：`tableController.sendMsgToServer(boxid, xyid, req)` | ① |
| `sendEndWait()` | 等待结束 `MLXY_END_WAIT`（askid=`endWaitAskid`） | ① |
| `sendPlay(mah, seat?)` | 出牌 `MLXY_PLAY_C` | ① |
| `sendCancel(seat?)` | 过/取消 `MLXY_CANCEL` | ① |
| `sendHu(seat?)` | 胡牌 `MLXY_HU_C`（**无 mah 参数**） | ① |
| `sendChow(comb: ICombInfo, seat?)` | 吃 `MLXY_CHOW_C` | ① |
| `sendPung(comb: ICombInfo, seat?)` | 碰 `MLXY_PUNG_C` | ① |
| `sendKong(comb: ICombInfo, seat?)` | 杠 `MLXY_KONG_C` | ① |
| `sendTing(seat?)` | 听 `MLXY_WAIT_C`（**无 mah 参数**） | ① |
| `sendSpecfHand(handMahs, localSeat, finish?)` | 做手牌 `MLXY_SPECF_HAND` | ① |
| `sendSpecfTake(mahs, localSeat, takeDir?)` | 做手牌抓牌 `MLXY_SPECF_TAKE` | ① |
| `gameResult(dataMsg)` | 小结算（`ScoreNotify` → `BoxRoomMahResultViewData`）→ dispatch `UserResult` | ① |
| `gameTotalResult(dataMsg)` | 总结算（`BoxScoreNotify` → `onTotalResult` 弹窗） | ① |
| `dealMultipleFupanData(step)` / `dealBatchFupanData(msgs, headSign)` | 复盘数据批量重放 | ① |
| `updatePlayerEnter/ReadyState/Leave/ChangeSeat` | 玩家进房/准备/离开/换座 → dispatch `PlayerUpdata` | ① |
| `playerReadyBack(readyData)` | 准备回包 → `resetForNextRound()` | ① |
| `sendGameSpeak(talkID)` | 说话（BaseGameController 接口） | ① |
| `sendReqUseProp(propId, toSeat)` | 使用道具（BaseGameController 接口） | ① |
| `resetForNextRound()` | 清桌 + 隐藏结算窗 + dispatch `ResetUI` | ① |
| `clear()` | 退出清理（清字典、置空 gameData） | ① |
| `dispatch(eventName, ...args)` | 派发全局事件 | ① |

### 2.2 BaseMah2DViewController 方法清单（真相源 `BaseMah2DViewController.ts`）

| 方法 | 签名意图 | ①/② |
| --- | --- | --- |
| `initController(mahController)` | 绑定 `BaseMahController` 和 `gameData` | ① |
| `initSelfHand(hand)` | 绑定自己手牌控件，注入 `playMahCb` | ① |
| `resetUI()` | `@gf.listen(ResetUI)` 清理所有牌控件 | ① |
| `onStartGame()` | `@gf.listen(StartGame)` 开局（内部 resetUI） | ① |
| `onJuData()` | `@gf.listen(JuData)` 设置东风位 | ① |
| `onThrowChip(dice, diceSeat)` | `@gf.listen(ThrowChip)` 骰子动画 | ① |
| `onWallMah()` | `@gf.listen(WallMah)` 牌墙渲染 + 剩余数文本 | ① |
| `onTakeFirst(localSeat, missWall)` | `@gf.listen(TakeFirst)` 发牌动画 | ① |
| `onTakeMah(localSeat, mahValue, missWall, isTakeFirst)` | `@gf.listen(TakeMah)` 摸牌动画 + 凑牌动画 | ① |
| `onPlayMah(localSeat, mahValue)` | `@gf.listen(PlayMah)` 出牌动画 + dispatch `PlayOutStart/Down` | ① |
| `onPower(localSeat)` | `@gf.listen(Power)` 出牌开关 + 倒计时 | ① |
| `onComboMah(localSeat, comb)` | `@gf.listen(ComboMah)` 吃碰杠展示（补杠走 `addComboBuGang`） | ① |
| `onWaitInfo()` | `@gf.listen(WaitInfo)` 听牌箭头 | ① |
| `onHuMah(localSeat, data, huDan_fang, isPopOut, fromSeat)` | `@gf.listen(HuMah)` 胡牌展示 + dispatch `PlayHuMah` | ① |
| `onMahDrawn()` | `@gf.listen(Drawn)` 结束摊牌 | ① |
| `onPlayerMah(localSeat)` | `@gf.listen(PlayerMah)` 重连手牌快照 | ① |
| `onOutMah(localSeat)` | `@gf.listen(OutMah)` 重连出牌区快照 | ① |
| `onJustOut(localSeat)` | `@gf.listen(JustOut)` 重连出牌箭头 | ① |
| `onFupanRecover()` | `@gf.listen(FupanRecover)` 复盘重建 | ① |
| `onShowCouPaiAni()` | 摸牌后凑牌动画（顺子/刻子/杠） | ① |

> `BaseMah2DViewController` **全部 ①**，玩法不重写。差异在 2DView 的 `initUI` 中通过覆写 `BaseMahDeskCenter` 实例方法实现。

### 2.3 BaseMahDeskCenter 方法清单（真相源 `BaseMahDeskCenter.ts`）

| 方法 | 职责 | ①/② |
| --- | --- | --- |
| `constructor(centerNode)` | 初始化中心节点、计时器文字、4 方向灯光 | ① |
| `clear()` | 清理计时器和骰子 | ① |
| `throwChip(chip, diceSeat, isAct)` | 骰子 Spine 动画 | ① |
| `hideChip()` | 隐藏骰子 | ① |
| `setDongFengSeat(dongFengSeat)` | 设置东风位灯光（空方法，② 玩法在 2DView 中覆写实例） | ② |
| `setClock(localSeat, time)` | 倒计时 + 灯光闪烁 | ① |

### 2.4 BaseMahDefine 其余导出（`base_mahjong/config/BaseMahDefine.ts`）

| 导出 | 类型 | 说明 | ①/② |
| --- | --- | --- | --- |
| `TingType` | 枚举 | `TYPE_COMMON=0`/`TYPE_DA=1`/`TYPE_DUO=2`/`TYPE_YOU=3`（听牌大/多/优标记）。**BaseMahDefine 与 mahModule/MahDefine 各定义一份，值一致**；GameData/Cmd 实际 import 自 mahModule | ① |
| `EndType` | 枚举 | `ET_NONE`/`ET_HU`/`ET_DRAWN`/`ET_PASSIVE`/`ET_QUICK` | ① |
| `HuType2String` | 常量 | `{0:无, 1:自摸, 2:点炮, 3:抢杠胡}` | ① |
| `IBoxRoomMahResult` | 接口 | 小结算数据（seat/hu_index/hu_type/walls/combs/hands/hu_df） | ① |
| `TingMahInfos` / `TingMahInfoType` | 类型 | 听牌信息结构 | ① |
| `SC_PLAYER_LOCAL_SEAT_MAP2` | 常量 | 2/3/4 人方位盘索引映射 | ① |
| `PlaySpineAni` / `DelayCall` | 函数 | spine 动画播放 / 延迟调用 | ① |
| `RemoveMah` / `RemoveMahs` / `RemoveMahForce` / `RemoveMahsForce` | 函数 | 移除麻将工具 | ① |

## 3. 玩法层标准模块（`script/`）

> 路径相对 `assets/<gameId>/script/`。**目录已存在，无需新建**——只需在对应目录下新增文件。

| 文件 | 类名 | 职责 | ③ |
| --- | --- | --- | --- |
| `Game{gameId}.ts` | `{PlayKey}View extends gf.ModuleBase` | 入口：`@gf.module({name:"Game{PlayKey}"})`，`init` 创建 `new XxxController(gamedata)` 挂 `GameInstController`，`initUI` 加载视图 | ③ |
| `config/{PlayKey}GameDefine.ts` | — | `GameID`/`ResBundle`/`{PlayKey}MahGameState`/`HuFanId2String`/`SC_PLAYER_LOCAL_SEAT_MAP3`。没有 `{PlayKey}GameDefine` 类，事件写 `{PlayKey}GameEvent.Member`。入口 `Game{gameId}.ts` 的类名以 `export class` 为准 | ③ |
| `data/{PlayKey}GameData.ts` | `{PlayKey}GameData extends BaseMahGameData` | 玩法数据扩展 | ②/③ |
| `control/{PlayKey}Controller.ts` | `{PlayKey}Controller extends BaseMahController` | 玩法主控制器：重写 `initOtherXYListen`/`initRecoverListen` 注册玩法 Cmd 与重连 Cmd | ③ |
| `control/{PlayKey}SoundController.ts` | `{PlayKey}SoundController extends gf.Bean` | 音效控制 | ③ |
| `layer/{PlayKey}Mah{View}View.ts` | `{PlayKey}Mah{View}View` | 各层 View（Back/2D/Player/Main/Ani/Specf） | ②/③ |
| `component/{PlayKey}PlayerHandCards.ts` | `{PlayKey}PlayerHandCards extends TouchHandCardsBase_Box` | 自己手牌控件：覆盖 `playMah`/`showTingArrow`；音效方法置空，统一走 SoundController | ②/③ |
| `protocol/gameCmd/{PlayKey}GameCmd.ts` | `{PlayKey}GameCmd extends BaseMahCmdBase` | 玩法专属游戏 Cmd | ③ |
| `protocol/recoverCmd/{PlayKey}MsgRelinkOn*Cmd.ts` | `{PlayKey}MsgRelinkOn{Xxx}Cmd extends BaseMahCmdBase` | 重连处理器 | ③ |
| `protocol/{PlayKey}_protocol.ts` | — | 私有协议段（proto→TS 归第 6 步） | ③ |

### 3.1 `{PlayKey}SoundController` 方法清单（10001 参考）

| 方法 | 职责 |
| --- | --- |
| `playBg()` | 停旧音乐，循环播 `GameSoundConfig.bgMusic` |
| `stopMusic()` | 停音乐 |
| `playActionSound(action, mahValue?, sex?)` | 配音开关检查 → 方言×性别选表（读 `GameActionSoundConfig[dialect]`）→ PLAY 按牌值取音、其余按 action 取 → 多候选随机 1 个 |
| `playEffectSound(name)` | 直接播特效音 |

### 3.2 Controller 注册模式（标准：继承重写）

| 实现 | 说明 |
| --- | --- |
| **标准**：`{PlayKey}Controller` 继承 `BaseMahController`，重写 `initOtherXYListen()`（玩法专属 Cmd）/ `initRecoverListen()`（重连 Cmd） | `BaseMahController` 构造器自动调用这两个方法（多态），子类重写即生效 |
| 模板遗留（不推荐）：Game 入口内联覆写 `controller.initRecoverListen` | 10001 模板 `Game10001.ts` 的做法，注册逻辑与 Controller 分离；新玩法应走标准继承重写 |

> **标准做法**：Cmd 注册统一放在玩法 Controller 里（重写 `initOtherXYListen`/`initRecoverListen`），Game 入口只负责 `new XxxController(gamedata)` 并挂到 `GameInstController`。完整步骤见 `rules/fw-rules-cmd.md` Step4。

## 4. 弱模型判定口诀

| 问题 | 答案落在 |
| --- | --- |
| 这个功能父类有吗？ | 上表 §2 → ① 直接复用 |
| 父类有签名但行为不同？ | 上表 §2 → ② 继承重写 |
| 框架完全没有？ | 上表 §3 → ③ 自建 |
| 类写哪一层？ | §1 四层架构：能放品类公共不放局内，能放局内公共不放玩法 |
| 该用哪个事件？ | [fw-step-event.md](fw-step-event.md) |
| 该用哪个 XYID？ | [fw-step-protocol.md](fw-step-protocol.md) |
