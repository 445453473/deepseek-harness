<!--
@xc.asset id: fw-step-protocol
@layer: fw
@stage: 3-design,4-code
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/step/fw-step-protocol.md
@delta: override
@source: assets/42320/script/protocol/**, assets/42320/base_mahjong/protocol/**, assets/42320/script/control/HangzhouMahjongController.ts, assets/42320/base_mahjong/control/BaseMahController.ts
@purpose: 杭州麻将协议分层、XYID 表、Cmd 注册、重连与发包封装
@consumers: client 3-design/4-code
-->

# 客户端协议（杭州麻将 42320）

> 当前 42320 的 Cmd 是 `BaseMahCmdBase` 三段式 + `addXYCmd` / `addRecoverCmd`。
> 协议真源分为：框架 `lml_protocol.ts`、杭麻 `hzmj_protocol.ts`、公共 `common_protocol.ts`（当前未注册）。

## 1. 协议三层架构

| 层 | 文件 | 枚举 | 段 | 42320 说明 |
|---|---|---|---|---|
| ① lml 框架 | `base_mahjong/protocol/lml_protocol.ts` | `LML_XYID` | 768–901 | protobuf 生成，所有玩法共用；26 个 Cmd 由 `initBaseXYListen` 注册 |
| ② {series} 系列 | `script/protocol/hzmj_protocol.ts` | `HZMJ_XYID` | 1280–1536 | 42320 的玩法消息与重连都在这一层；11 个普通 Cmd + 6 个重连 Cmd |
| ③ {game} 玩法 | `script/protocol/{game}_protocol.ts` | `{GAME}_XYID` | 1936–2136 | 42320 **没有独立 game 层**；玩法消息由 hzmj series 直接承载，不要为套模板新建空壳 |

补充：

- `common_protocol.ts`（`COMMON_XYID`，1280–1536）当前**未注册**；仅 `COMMON_SETTLE=1282` 在回放合并中被引用。
- `HZMJ_EXT_XYID`（2336–2536）预留，无消息。
- 42320 的玩法私有协议在系列段 1280–1536，不在 10001 模板的 1936–2136。
- `common_protocol.ts` 与杭麻号段重叠：`COMMON_SETTLE/GAME_CONFIG/SCORE_NOTIFY/MIX_CARD/PLAY_INFO = 1282/1283/1284/1285`，`COMMON_RELINK_* = 1400–1409`。当前只注册 HZMJ 一侧。
- 协议号必须是生成文件里的常量；不要手写数字。

## 2. 杭麻协议表（HZMJ_XYID）

| XYID | 枚举 | 方向 | 消息体 | 处理 |
|---:|---|---|---|---|
| 1282 | `HZMJ_TAN_UPDATE` | S→C | `MsgTanUpdate` | `HangzhouMahjongTanUpdateCmd` |
| 1283 | `HZMJ_PIAO` | S→C | `MsgPiao` | `HangzhouMahjongPiaoCmd` |
| 1285 | `HZMJ_GAME_CONFIG` | S→C | `MsgGameConfig` | `HangzhouMahjongGameConfigCmd` |
| 1286 | `HZMJ_RESULT_HU` | S→C | `MsgResultHu` | `HangzhouMahjongResultHuCmd` |
| 1287 | `HZMJ_DOUBLE` | **C→S** | `MsgDouble` | `HangzhouMahjongController.sendDouble` |
| 1288 | `HZMJ_DOUBLE_UPDATE` | S→C | `MsgDoubleUpdate` | `HangzhouMahjongDoubleUpdateCmd` |
| 1289 | `HZMJ_MIX_CARD` | S→C | `MsgMixCard` | `HangzhouMahjongMixCardCmd` |
| 1292 | `HZMJ_VS_PLAYER_INFO` | S→C | `MsgVsPlayerInfo` | `HangzhouMahjongVsPlayerInfoCmd` |
| 1293 | `HZMJ_ROBOT_GANYU_CONFIG` | S→C | `MsgRobotGanYuConfig` | `HangzhouMahjongRobotGanYuConfigCmd` |
| 1294 | `HZMJ_FOLLOW_BANKER_CHIP` | S→C | `MsgFollowBankerChip` | `HangzhouMahjongFollowBankerChipCmd` |
| 1295 | `HZMJ_BANKER_LEVEL_UP` | S→C | `MsgBankerLevelUp` | `HangzhouMahjongBankerLevelUpCmd`（只写数据，无事件） |
| 1400 | `HZMJ_RELINK_ON_START` | S→C | `MsgRelinkOnStart` | `HangzhouMahjongMsgRelinkOnStartCmd`（state 2） |
| 1401 | `HZMJ_RELINK_ON_ACTION` | S→C | `MsgRelinkOnAction` | `HangzhouMahjongMsgRelinkOnActionCmd`（state 10） |
| 1402 | `HZMJ_RELINK_ON_RESULT` | S→C | `MsgRelinkOnResult` | `HangzhouMahjongMsgRelinkOnResultCmd`（state 23） |
| 1403 | `HZMJ_RELINK_ON_SPECF` | S→C | `MsgRelinkOnSpecf` | `HangzhouMahjongMsgRelinkOnSpecfCmd`（state 5） |
| 1404 | `HZMJ_RELINK_ON_DOUBLE` | S→C | `MsgRelinkOnDouble` | `HangzhouMahjongMsgRelinkOnDoubleCmd`（state 26） |
| 1405 | `HZMJ_JU_DATA` | S→C | `MsgJuData` | `HangzhouMahjongJuDataCmd` |
| 1408 | `HZMJ_RELINK_ON_MIX_CARD` | S→C | `MsgRelinkOnMixCard` | `HangzhouMahjongMsgRelinkOnMixCardCmd`（state 27） |

> `HZMJ_FIRST=1280` / `HZMJ_LAST=1536` 是段哨兵；1295 在 `HZMJ_XYID` 枚举中。`HZMJ_EXT_XYID` 2336–2536 无消息。

## 3. 框架协议使用表（LML_XYID）

| XYID | 枚举 | 方向 | 消息体 | Cmd / send |
|---:|---|---|---|---|
| 769 | `MLXY_START_GAME` | S→C | `MsgStartGame` | `BaseMahStartGameCmd` |
| 770 | `MLXY_END_GAME` | S→C | `MsgEndGame` | `BaseMahEndGame` |
| 772 | `MLXY_JU_DATA` | S→C | `MsgJuData` | `BaseMahJuDataCmd`（被 1405 替代，仍注册） |
| 773 | `MLXY_WALL_MAH` | S→C | `MsgWallMah` | `BaseMahWallMahCmd` |
| 774 | `MLXY_THROW_CHIP` | S→C | `MsgThrowChip` | `BaseMahThrowChipCmd` |
| 775 | `MLXY_TAKE_FIRST` | S→C | `MsgTakeFirst` | `BaseMahTakeFirstCmd` |
| 776 | `MLXY_END_WAIT` | C↔S | `MsgEndWait` | `BaseMahEndWaitCmd` / `sendEndWait` |
| 777 | `MLXY_JOKER` | S→C | `MsgJoker` | `BaseMahJokerCmd` |
| 778 | `MLXY_DRAWN` | S→C | `MsgDrawn` | `BaseMahDrawnCmd`（空实现） |
| 779 | `MLXY_POWER` | S→C | `MsgPower` | `BaseMahPowerCmd` |
| 781 | `MLXY_TAKE` | S→C | `MsgTake` | `BaseMahTakeCmd` |
| 782 | `MLXY_PLAY_C` | C→S | `MsgPlayC` | `sendPlay` |
| 783 | `MLXY_PLAY_S` | S→C | `MsgPlayS` | `BaseMahPlayCmd` |
| 784 | `MLXY_CANCEL` | C→S | `MsgCancel` | `sendCancel` |
| 785 | `MLXY_HU_C` | C→S | `MsgHuC` | `sendHu` |
| 787 | `MLXY_HU_EX` | S→C | `MsgHuEx` | `BaseMahHuExCmd`（杭麻停发） |
| 788 | `MLXY_CHOW_C` | C→S | `MsgChowC` | `sendChow` |
| 789 | `MLXY_CHOW_S` | S→C | `MsgChowS` | `BaseMahChowCmd` |
| 790 | `MLXY_PUNG_C` | C→S | `MsgPungC` | `sendPung` |
| 791 | `MLXY_PUNG_S` | S→C | `MsgPungS` | `BaseMahPungCmd` |
| 792 | `MLXY_KONG_C` | C→S | `MsgKongC` | `sendKong` |
| 793 | `MLXY_KONG_S` | S→C | `MsgKongS` | `BaseMahKongCmd` |
| 795 | `MLXY_PLAY_LMTS` | S→C | `MsgPlayLmts` | `BaseMahPlayLmtsCmd` |
| 797 | `MLXY_WAIT_C` | C→S | `MsgWaitC` | `sendTing` |
| 798 | `MLXY_WAIT_S` | S→C | `MsgWaitS` | `BaseMahTingCmd`（**未注册**） |
| 801 | `MLXY_PLAYER_MAH` | S→C | `MsgPlayerMah` | `BaseMahPlayerMahCmd`（重连快照） |
| 803 | `MLXY_OUT_MAH` | S→C | `MsgOutMah` | `BaseMahOutMahCmd`（重连快照） |
| 804 | `MLXY_TURN_DATA` | S→C | `MsgTurnData` | `BaseMahTurnDataCmd` |
| 807 | `MLXY_SPECF_POWER` | S→C | `MsgSpecfPower` | `BaseMahSpecfPowerCmd` |
| 808 | `MLXY_SPECF_DATA` | S→C | `MsgSpecfData` | `BaseMahSpecfCmd` |
| 809 | `MLXY_SPECF_HAND` | C→S | `MsgSpecfHand` | `sendSpecfHand` |
| 810 | `MLXY_SPECF_TAKE` | C→S | `MsgSpecfTake` | `sendSpecfTake` |
| 812 | `MLXY_WAIT_INFOS` | S→C | `MsgWaitInfos` | `BaseMahWaitInfoCmd` |
| 813 | `MLXY_NOTIFY_INFO` | S→C | `MsgNotifyInfo` | `BaseMah91NotifyInfoCmd` |
| 814 | `MLXY_PLAYER_SCORE` | S→C | `MsgPlayerScore` | `BaseMah92PlayerScoreCmd` |
| 815 | `MLXY_ACTION_NOTIFY` | S→C | `MsgActionNotify` | `BaseMahActionNotIfyCmd` |
| 816 | `MLXY_SPECF_WALL` | C→S | `MsgSpecfWall` | `sendSpecfWall` |

未注册 / 未使用：`MLXY_RELINK_ENTER(771)`、`MLXY_REPLACE(780)`、`MLXY_REPLACE_FIRST(796)`、`MLXY_FLOWER(800)`、`MLXY_SPECF_JOKER(811)`、`MLXY_RELINK_ON_IDLE(900)`。

## 4. 重连协议与 state

| state | 枚举 | Cmd | 协议 | 快照内容 |
|---:|---|---|---:|---|
| 2 | `START` | `HangzhouMahjongMsgRelinkOnStartCmd` | 1400 | `end_wait` / `start_game` / `game_config` / `vs_player_info` / `men_feng` |
| 5 | `SPECF` | `HangzhouMahjongMsgRelinkOnSpecfCmd` | 1403 | 776/769/773/774/807/808 + 1405/1285/1292 + `double_items` |
| 10 | `ACTION` | `HangzhouMahjongMsgRelinkOnActionCmd` | 1401 | 776/769/773/801/803/795/777/779 + 1405/1285/1292/1294 + 摊 / 飘 / 加倍 / 牢庄 |
| 23 | `RESULT` | `HangzhouMahjongMsgRelinkOnResultCmd` | 1402 | 只包含 1292/`player_score`/`win_losts`/`double_items` |
| 26 | `DOUBLE` | `HangzhouMahjongMsgRelinkOnDoubleCmd` | 1404 | 776/769/1405/1285/1288/1292 |
| 27 | `MIX_CARD` | `HangzhouMahjongMsgRelinkOnMixCardCmd` | 1408 | 776/769/773/774/1405/1289/1285/1292 |

其余标准状态（BANKER/CHIP/JOKER/TAKE_FIRST/ACTION 细粒度等）没有注册处理器；服务端若下发这些 state，`gameSceneBack` 会 warn 并跳过。重连入口：

```
tableController.respSceneData
  → BaseMahController.gameSceneBack(state, data)
  → isGameStart / isRelink / gameState
  → _RecoverDealFun[state]()
  → dispatch(BaseMahGameGPEvent.gameScene)
```

## 5. Cmd 注册与执行

### 5.1 基类

`BaseMahCmdBase`：

| 成员 | 说明 |
|---|---|
| `xyid` | 协议号 |
| `states` | 重连状态数组；有值走 `addRecoverCmd` 的状态路由 |
| `dealXY(buffer, justUpdateData?)` | 入口：`dealData(decodeData(buffer), justUpdateData)` |
| `decodeData(buffer)` | 每个 Cmd 自己 decode 消息 |
| `dealData(data, justUpdateData?)` | 唯一写数据 + dispatch 入口 |
| `dispatch(event, ...args)` | 事件派发 |

### 5.2 注册

```ts
// HangzhouMahjongController
initOtherXYListen(): void {
    this.addXYCmd(new HangzhouMahjongResultHuCmd(this));
    // ...
}
initRecoverListen(): void {
    this.addRecoverCmd(new HangzhouMahjongMsgRelinkOnActionCmd(this));
    // ...
}
```

- `addXYCmd`：`cmdList[xyid] = cmd`；`_xyDealFun[xyid] = (buffer, justUpdateData) => cmd.dealXY(...)`。
- `addRecoverCmd`：有 `states` → `_RecoverDealFun[state]`；无 `states` → 按 `xyid`；同时写入 `cmdList[xyid]`。
- 基类构造器顺序：`initBaseXYListen` → `initOtherXYListen` → `initRecoverListen`。

### 5.3 下行

`tableController` → `GameController.svrPushToClient(tableid, xyid, data, justUpdateData)` → `_xyDealFun[xyid]`。未命中打印 `gameXY miss deal Fun`。

## 6. 发包 API（C→S）

| 方法 | XYID | 关键参数 |
|---|---|---:|
| `sendEndWait()` | 776 | `askid = endWaitAskid`；重连 / 复盘由调用方（2DView / AniView）先判断 |
| `sendPlay(mah)` | 782 | `seat = 自己`，`askid = curPowerAskid` |
| `sendCancel()` | 784 | `seat = 自己`，`askid` |
| `sendHu()` | 785 | `seat = 自己`，`askid` |
| `sendChow(comb)` | 788 | `comb` 不能为空 |
| `sendPung(comb)` | 790 | `comb` 不能为空 |
| `sendKong(comb)` | 792 | `comb` 不能为空 |
| `sendTing()` | 797 | 杭麻不下发报听权限，接口保留 |
| `sendSpecfHand(handMahs, localSeat, finish)` | 809 | 内部 `localToSeat` |
| `sendSpecfTake(mahs, localSeat, takeDir)` | 810 | 内部 `localToSeat` |
| `sendSpecfWall(mahs)` | 816 | 无 seat / askid |
| `sendDouble(seat, isDouble)` | 1287 | `HangzhouMahjongController` |
| `send(xyid, req)` | — | 唯一底层发送点：`tableController.sendMsgToServer` |

统一模式：`MsgXxx.encode(obj).finish()`；禁止 `.create()` / `.fromJSON()`。

## 7. 真相源

- `assets/42320/script/protocol/hzmj_protocol.ts`
- `assets/42320/script/protocol/common_protocol.ts`
- `assets/42320/base_mahjong/protocol/lml_protocol.ts`
- `assets/42320/base_mahjong/protocol/BaseMahCmdBase.ts`
- `assets/42320/base_mahjong/control/BaseMahController.ts`
- `assets/42320/script/control/HangzhouMahjongController.ts`
- `assets/42320/script/protocol/gameCmd/`、`recoverCmd/`

## 8. 生成协议 TS 的 protobuf 类型

`*_protocol.ts` 由 ts-proto 生成，产物使用全局 `protobuf`：

```ts
type Long = number;
const _m0 = protobuf;
```

它要求项目提供**类型-only** 的全局声明，而不是在生成物里写运行时 import：

```ts
// dts/protobuf-global.d.ts
import type * as protobufTypes from "./protoc/node_modules/protobufjs";

declare global {
  const protobuf: typeof protobufTypes;
}
```

- 不要在 `*_protocol.ts` 写 `import * as protobuf from ".../protobufjs"`：
  Cocos 运行时会报“不支持目录导入”；写 `from "protobufjs"` 又可能解析不到。
- `4-code` 的 `tool-proto-ts.py` 会在生成后确保 `dts/protobuf-global.d.ts` 存在。
- 编译出现 `TS2304 Cannot find name 'protobuf'` 或 `TS2686 'protobuf' refers to a UMD global` 时，先查这个 shim，不要改生成物。
- 运行时全局 `protobuf` 由游戏框架注入；type shim 只参与 tsc，不产生运行时代码。
