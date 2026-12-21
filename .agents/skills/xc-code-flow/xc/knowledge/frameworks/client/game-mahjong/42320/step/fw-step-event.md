<!--
@xc.asset id: fw-step-event
@layer: fw
@stage: 3-design,4-code
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/step/fw-step-event.md
@delta: override
@source: assets/42320/base_mahjong/config/BaseMahDefine.ts, assets/42320/script/config/HangzhouMahjongGameDefine.ts, assets/42320/script/layer/**
@purpose: 杭州麻将客户端事件总线、事件分组、核心事件矩阵与监听约束
@consumers: client 3-design/4-code
-->

# 客户端事件系统（杭州麻将 42320）

> 事件分三组：基座 `BaseMahGameEvent/BaseMahGameActEvent/BaseMahGameGPEvent`、玩法 `HangzhouMahjongGameEvent`、View 间指令 `HangzhouMahjongMahUIEvent`；另有平台 `GameCommonUIEventDefine`。
> 派发：`this.dispatch(event, ...args)`（Cmd / Controller）或 `gf.emit`；监听：`@gf.listen(Event)` / `@gf.listen("字面量")`。

## 1. 事件分组

| 组 | 定义文件 | 数量 | 用途 |
|---|---|---:|---|
| `BaseMahGameEvent` | `base_mahjong/config/BaseMahDefine.ts` | 34 | 局内流程 / 数据更新 |
| `BaseMahGameActEvent` | 同上 | 4 | 表现 / 动画通告 |
| `BaseMahGameGPEvent` | 同上 | 7 | 玩家 / 场景 / 结算 |
| `HangzhouMahjongGameEvent` | `script/config/HangzhouMahjongGameDefine.ts` | 18 | 杭麻协议事件（42332 扩展含 `HangzhouMahjongBankerLevelUp` / `HangzhouMahjongXsScoreNotify`） |
| `HangzhouMahjongMahUIEvent` | 同上 | 54 | View 间 UI 指令 |
| `NotifyInfoFlagEx` | 同上 | 8 | 813 通知扩展 flag（不是事件） |
| `GameCommonUIEventDefine` | `common_game/config/EventDefine.ts` | — | 玩家 / 聊天 / 结算 / 换座 / 洗牌等平台事件 |

## 2. 基座事件（BaseMah）

### 2.1 BaseMahGameEvent

| 常量 | 值 | 典型派发 | 42320 监听 |
|---|---|---|---|
| `StartGame` | `BaseMahGameEvent_StartGame` | `BaseMahStartGameCmd` | 2D / Player / TipAni |
| `StartAniEnd` | `BaseMahGameEvent_StartAniEnd` | TipAni | Player |
| `ResetUI` | `BaseMahGameEvent_ResetUI` | Controller `resetForNextRound` / 回放 | 2D / Main / Player / TipAni |
| `EndWait` | `BaseMahGameEvent_EndWait` | `BaseMahEndWaitCmd` | TipAni |
| `SpecfData` / `SpecfPower` | `BaseMahGameEvent_SpecfData/Power` | `BaseMahSpecfCmd` / `BaseMahSpecfPowerCmd` | Specf |
| `JuData` | `BaseMahGameEvent_JuData` | `BaseMahJuDataCmd` | 2D |
| `ThrowChip` | `BaseMahGameEvent_ThrowChip` | `BaseMahThrowChipCmd` | 2D |
| `Joker` | `BaseMahGameEvent_Joker` | `BaseMahJokerCmd` | Main |
| `WallMah` | `BaseMahGameEvent_WallMah` | `BaseMahWallMahCmd` | 2D |
| `TakeFirst` | `BaseMahGameEvent_TakeFirst` | `BaseMahTakeFirstCmd` | 2D |
| `TakeMah` | `BaseMahGameEvent_TakeMah` | `BaseMahTakeCmd` | 2D / Main |
| `Power` | `BaseMahGameEvent_Power` | `BaseMahPowerCmd` | 2D / Main / TipAni |
| `PlayLmts` | `BaseMahGameEvent_PlayLmts` | `BaseMahPlayLmtsCmd` | 2D |
| `PlayMah` | `BaseMahGameEvent_PlayMah` | `BaseMahPlayCmd` | 2D / Main / TipAni |
| `ComboMah` | `BaseMahGameEvent_ComboMah` | `BaseMahChow/Pung/Kong` | 2D / Main / TipAni |
| `TingState` | `BaseMahGameEvent_TingState` | `BaseMahTingCmd`（未注册） | — |
| `HuMah` | `BaseMahGameEvent_HuMah` | `BaseMahHuExCmd` / `HangzhouMahjongResultHuCmd._playHuAni` | 2D / Main / TipAni |
| `WaitInfo` | `BaseMahGameEvent_WaitInfo` | `BaseMahWaitInfoCmd` | 2D / Main |
| `WaitUpata` | `BaseMahGameEvent_WaitUpata` | Play / Chow / Pung / Kong | 2D |
| `CheckShowTingPaiAni` | `BaseMahGameEvent_CheckShowTingPaiAni` | `BaseMahPowerCmd` | 2D |
| `ShowTingPaiAni` | `BaseMahGameEvent_ShowTingPaiAni` | `BaseMahPlayCmd` | 2D |
| `ActionNotify` | `BaseMahGameEvent_ActionNotify` | `BaseMahActionNotIfyCmd` | TipAni |
| `NotifyInfo` / `NotifyInfoEx` | `BaseMahGameEvent_NotifyInfo/Ex` | `BaseMah91NotifyInfoCmd` | TipAni |
| `PlayerScore` | `BaseMahGameEvent_PlayerScore` | `BaseMah92PlayerScoreCmd` | Player |
| `Drawn` | `BaseMahGameEvent_Drawn` | `BaseMahDrawnCmd`（空） / 回放 | 2D / Main |
| `PlayerMah` / `OutMah` / `JustOut` | `BaseMahGameEvent_*` | 重连快照 Cmd | 2D |
| `EndGame` | `BaseMahGameEvent_EndGame` | `BaseMahEndGame` | 2D / Player |
| `RelinkStart` / `RelinkEnd` | `BaseMahGameEvent_RelinkStart/End` | 重连 Cmd | — |
| `FupanRecover` | `BaseMahGameEvent_FupanRecover` | 回放 | — |

### 2.2 BaseMahGameActEvent

| 常量 | 值 | 用途 |
|---|---|---|
| `SelfPlayMah` | `BaseMahGameActEvent_selfPlayMah` | 自己出牌动作 |
| `PlayOutStart` | `BaseMahGameActEvent_PlayOutStart` | 出牌开始（放大牌 / 音效） |
| `PlayOutDown` | `BaseMahGameActEvent_PlayOutDown` | 出牌落地 |
| `PlayHuMah` | `BaseMahGameActEvent_PlayHuMah` | 胡牌动作 |

### 2.3 BaseMahGameGPEvent

| 常量 | 值 | 用途 |
|---|---|---|
| `PlayerEnter` / `PlayerLeave` | `BaseMahGameGPEvent_PlayerEnter/Leave` | 玩家进出 |
| `PlayerStatusChange` | `BaseMahGameGPEvent_PlayerStatusChange` | 状态变化 |
| `PlayerSelfReady` | `BaseMahGameGPEvent_PlayerSelfReady` | 自己准备 |
| `UserResult` | `BaseMahGameGPEvent_UserResult` | 框架结算入口（42320 小结算不走它） |
| `gameScene` | `BaseMahGameGPEvent_GameScene` | 重连场景 |
| `PlayerUpdata` | `BaseMahGameGPEvent_PlayerUpdata` | 玩家数据刷新 |

## 3. 杭麻协议事件（HangzhouMahjongGameEvent）

| 常量 | 值 | 派发 | 监听 |
|---|---|---|---|
| `HangzhouMahjongJuData` | `HangzhouMahjongJuData` | `HangzhouMahjongJuDataCmd` | 2D / Player |
| `HangzhouMahjongTanUpdate` | `HangzhouMahjongTanUpdate` | `HangzhouMahjongTanUpdateCmd` | TipAni |
| `HangzhouMahjongPiao` | `HangzhouMahjongPiao` | `HangzhouMahjongPiaoCmd` | 2D / TipAni |
| `HangzhouMahjongGameConfig` | `HangzhouMahjongGameConfig` | `HangzhouMahjongGameConfigCmd` | Player |
| `HangzhouMahjongResultHu` | `HangzhouMahjongResultHu` | `HangzhouMahjongResultHuCmd` / `MsgRelinkOnResultCmd` | 2D / Main / TipAni |
| `HangzhouMahjongDoubleUpdate` | `HangzhouMahjongDoubleUpdate` | `HangzhouMahjongDoubleUpdateCmd` | 2D / Player |
| `HangzhouMahjongMixCard` | `HangzhouMahjongMixCard` | `HangzhouMahjongMixCardCmd` | TipAni |
| `HangzhouMahjongVsPlayerInfo` | `HangzhouMahjongVsPlayerInfo` | `HangzhouMahjongVsPlayerInfoCmd` | Back |
| `HangzhouMahjongRobotGanYuConfig` | `HangzhouMahjongRobotGanYuConfig` | `HangzhouMahjongRobotGanYuConfigCmd` | Main（空实现） |
| `HangzhouMahjongFollowBankerChip` | `HangzhouMahjongFollowBankerChip` | `HangzhouMahjongFollowBankerChipCmd` | 2D |
| `HangzhouMahjongBankerLevelUp` | `HangzhouMahjongBankerLevelUp` | `HangzhouMahjongBankerLevelUpCmd`（42332 守卫） | TipAni |
| `HangzhouMahjongXsScoreNotify` | `HangzhouMahjongXsScoreNotify` | `HangzhouMahjongXsScoreNotifyCmd`（type=2） | TipAni |
| `HangzhouMahjongRelinkOnStart` | `HangzhouMahjongRelinkOnStart` | Start Cmd | 2D |
| `HangzhouMahjongRelinkOnAction` | `HangzhouMahjongRelinkOnAction` | Action Cmd | 2D |
| `HangzhouMahjongRelinkOnResult` | `HangzhouMahjongRelinkOnResult` | Result Cmd | — |
| `HangzhouMahjongRelinkOnSpecf` | `HangzhouMahjongRelinkOnSpecf` | Specf Cmd | — |
| `HangzhouMahjongRelinkOnDouble` | `HangzhouMahjongRelinkOnDouble` | Double Cmd | — |
| `HangzhouMahjongRelinkOnMixCard` | `HangzhouMahjongRelinkOnMixCard` | MixCard Cmd | — |

## 4. View 间 UI 指令（HangzhouMahjongMahUIEvent）

值统一为 `HZMJ_<key>`。按用途分组：

| 组 | 键 |
|---|---|
| 牌桌 / 手牌 | `deskSetMahsUp`、`deskPutDownMahAll`、`deskRemoveMahs`、`deskAddMahs`、`deskSetTakeMah`、`deskRelinkSetTakeMah`、`deskSetPlayMah`、`deskRelinkSetArrowPos`、`deskChangeOutMah`、`deskResetCombo`、`deskSetComboBuGang`、`deskRemoveOutLastMah`、`deskSetHandCard`、`deskPlayHuEnd`、`deskSetOutCard`、`deskSetHuMah`、`deskShowSpecialMah` |
| 主界面 | `mainSetPutCardUi`、`mainHidePutCardUi`、`mainSetTakeMah`、`mainMarkTakeMahEffect`、`mainSetPlayMah`、`mainAddMahs`、`mainSetHandCard`、`mainShowSpecialMah` |
| 玩家 / 听牌 | `playerUpdateInfo`、`playerUpdateSelfHead`、`tingRefresh`、`tipPlayHuLight`、`onShowPlayer`、`onShowPlayerAni`、`onHidePlayer`、`onShowZhuang`、`onHideZhuang`、`onShowPowerAni`、`onShowSelfPlayer`、`clearAllActionSign`、`onUpdateScore`、`setClock`、`setClockHide` |
| 桌面 / 动作 / 结算 | `onShowDeskCentLight`、`onSetComboComp`、`onSetHu`、`onPlayHuLight`、`onSendEndWaitDelay`、`onShowDice`、`onHideDice`、`onShowCouPaiAni`、`onShowTingPaiAni`、`onCheckShowTingPaiAni`、`onUpdateWallNum`、`onUpdateJoker`、`onShowTextTips`、`onShowTextTimeTips` |

> 这些是 View 间指令，不是服务端协议事件。部分键当前只有监听、没有派发方（如 `deskRelinkSetTakeMah`、`mainAddMahs`、`onShowTextTips`），改动前先搜两端。

## 5. 平台事件（GameCommonUIEventDefine）

42320 实际使用的公共事件：

| 事件 | 用途 |
|---|---|
| `onPlayerCntChange` | 2/3/4 人布局 |
| `onPlayerEnter` / `onNotifyPlayerDataChange` / `onPlayerForceRefresh` | 玩家区刷新 |
| `onPlayerStateChange` | 托管 / 自动胡按钮 |
| `onChatShow` / `onDialectChatShow` | 聊天气泡 |
| `onRandomSeat` | 换座动画 |
| `onOtherXipaiNotify` / `onPlayerReserveShuffle` / `onUpdateReserveShuffle` | 洗牌预约 |
| `onShowGameResult` | 结算展示 |
| `onSecurityUpdate` / `onGameStartSecurityCheck` | 安全中心 |
| `onTotalResult` | 总结算 |
| `onOpViewView` | 看桌 / 结算显隐 |
| `onGetAllPropsInfo` | 道具 |
| `onWechatAuthRedPoint` | 微信授权红点 |
| `onPlayAgain` | 再来一局 |
| `onTriggerPlayerVipShowTip` | VIP 气泡 |

## 6. 核心链路

| 链路 | 事件顺序 |
|---|---|
| 开局 | `StartGame` → `JuData` → `ThrowChip` → `Joker` → `WallMah` → `TakeFirst` → `TakeMah` → `StartAniEnd` |
| 行牌 | `Power` → `PlayLmts` → `TakeMah` → `PlayMah` / `ComboMah` → `WaitInfo` / `WaitUpata` |
| 胡牌 | `HuMah`（逐条）→ `HangzhouMahjongResultHu` → 3 秒 → Result View |
| 重连 | `RelinkStart` → 各 Cmd 重放 → `HangzhouMahjongRelinkOn<State>` → `RelinkEnd` |
| 回放 | `ResetUI` → 静默数据 → `RecoverController.recover` → `HuMah` / `HangzhouMahjongResultHu` |

## 7. 落点与步骤

### 7.1 新增玩法事件

1. 在 `HangzhouMahjongGameEvent` 加 `HangzhouMahjongXxx = "HangzhouMahjongXxx"`。
2. 在 Cmd 内**先写完整数据**，再 `this.dispatch(HangzhouMahjongGameEvent.HangzhouMahjongXxx, ...)`。
3. 在 View 加 `@gf.listen(HangzhouMahjongGameEvent.HangzhouMahjongXxx)`，方法内只读 GameData 刷 UI。
4. 至少确认一个真实监听方；无监听方不要加。
5. 仅单 View 内部的交互不要进全局事件。

### 7.2 新增 UI 指令

1. 在 `HangzhouMahjongMahUIEvent` 加 `key: "HZMJ_key"`。
2. 派发方 / 监听方成对出现；用常量，不写字面量。
3. 需要跨 View 传参时把参数放在 payload 中，不直接引用另一个 View。

### 7.3 新增基座事件

1. 加在 `BaseMahDefine.ts`，值 `BaseMahGameEvent_<Key>`。
2. 同步 Cmd 派发与 View 监听；`base_mahjong` 是 copy-in，改 42320 的这一份。
3. 需要 10001 也同步时单独确认，不要假设共享。

## 8. 监听时序

进局后收到服务端消息才触发的步骤，监听必须是解析这条消息的 Cmd 派发出的事件，派发点与消息时序一致。`WallMah` 在收到牌墙消息时派发。发牌后的消息不对发牌前的 `Joker`。

触发是玩家点击，或时序是开局、重置、重连：监听可以是点击、`ResetUI`、`RelinkEnd`。不要求事件名和参数消息名相同，只要求执行时参数字段已经在本地。

同一事项同时有实时和重连时，保留两个监听。

## 9. 真相源

- `assets/42320/base_mahjong/config/BaseMahDefine.ts`
- `assets/42320/script/config/HangzhouMahjongGameDefine.ts`
- `assets/42320/script/protocol/gameCmd/**`、`recoverCmd/**`
- `assets/42320/script/control/HangzhouMahjongController.ts`
- `assets/42320/script/layer/**`
- `assets/common_game/config/EventDefine.ts`
