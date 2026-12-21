# 客户端事件系统

> 事件常量定义在 `base_mahjong/config/BaseMahDefine.ts`，分三组。
> 事件系统：自研 `gf.IEventDispatcher`；发送 `dispatch(eventName, ...args)`；监听装饰器 `@gf.listen(EventName)`。

## 1. 事件常量三组

### 1.1 BaseMahGameEvent — 局内流程/数据更新（完整 27 个，真相源 `BaseMahDefine.ts` + 10001 监听扫描）

| 常量 | 值 | 派发方 | 10001 实际监听方 |
| --- | --- | --- | --- |
| `StartGame` | `"BaseMahGameEvent_StartGame"` | `BaseMahStartGameCmd` | BaseMah2DViewController / AniView |
| `ResetUI` | `"BaseMahGameEvent_ResetUI"` | Controller `resetForNextRound` | 2DViewController / Game 入口 / 2DView / MainView / PlayerView |
| `EndWait` | `"BaseMahGameEvent_EndWait"` | `BaseMahEndWaitCmd` | —（10001 无监听） |
| `SpecfData` | `"BaseMahGameEvent_SpecfData"` | `BaseMahSpecfCmd` | SpecfView |
| `SpecfPower` | `"BaseMahGameEvent_SpecfPower"` | `BaseMahSpecfPowerCmd` | Game 入口（打开 SpecfView） |
| `JuData` | `"BaseMahGameEvent_JuData"` | `BaseMahJuDataCmd` | 2DViewController / PlayerView |
| `ThrowChip` | `"BaseMahGameEvent_ThrowChip"` | `BaseMahThrowChipCmd` | 2DViewController（`deskCenter.throwChip`） |
| `Joker` | `"BaseMahGameEvent_Joker"` | `BaseMahJokerCmd` | —（10001 无监听） |
| `WallMah` | `"BaseMahGameEvent_WallMah"` | `BaseMahWallMahCmd` | 2DViewController |
| `TakeFirst` | `"BaseMahGameEvent_TakeFirst"` | `BaseMahTakeFirstCmd` | 2DViewController |
| `TakeMah` | `"BaseMahGameEvent_TakeMah"` | `BaseMahTakeCmd` | 2DViewController |
| `Power` | `"BaseMahGameEvent_Power"` | `BaseMahPowerCmd` | 2DViewController / MainView / PlayerView |
| `PlayLmts` | `"BaseMahGameEvent_PlayLmts"` | `BaseMahPlayLmtsCmd` | —（10001 无监听） |
| `PlayMah` | `"BaseMahGameEvent_PlayMah"` | `BaseMahPlayCmd` | 2DViewController |
| `ComboMah` | `"BaseMahGameEvent_ComboMah"` | `BaseMahChowCmd/PungCmd/KongCmd` | 2DViewController / AniView |
| `TingState` | `"BaseMahGameEvent_TingState"` | `BaseMahTingCmd` | —（10001 无监听，供玩法扩展） |
| `HuMah` | `"BaseMahGameEvent_HuMah"` | `BaseMahHuExCmd` | 2DViewController / AniView |
| `WaitInfo` | `"BaseMahGameEvent_WaitInfo"` | `BaseMahWaitInfoCmd` | 2DViewController（`showTingArrow`） |
| `WaitUpata` | `"BaseMahGameEvent_WaitUpata"` | Play/Chow/Kong/Pung Cmd | —（10001 无监听） |
| `Drawn` | `"BaseMahGameEvent_Drawn"` | `BaseMahDrawnCmd` | 2DViewController |
| `PlayerMah` | `"BaseMahGameEvent_PlayerMah"` | `BaseMahPlayerMahCmd` | 2DViewController |
| `OutMah` | `"BaseMahGameEvent_OutMah"` | `BaseMahOutMahCmd` | 2DViewController |
| `JustOut` | `"BaseMahGameEvent_JustOut"` | `BaseMahTurnDataCmd` | 2DViewController |
| `EndGame` | `"BaseMahGameEvent_EndGame"` | `BaseMahEndGame` | —（10001 无监听） |
| `RelinkStart` | `"BaseMahGameEvent_RelinkStart"` | recoverCmd | —（10001 无监听，recoverCmd 自派发自消费） |
| `RelinkEnd` | `"BaseMahGameEvent_RelinkEnd"` | recoverCmd | —（10001 无监听） |
| `FupanRecover` | `"BaseMahGameEvent_FupanRecover"` | Controller `dealBatchFupanData` | 2DViewController |

> 监听方以 10001 模板实际 `@gf.listen` 为准。`EndWait/Joker/PlayLmts/TingState/EndGame/WaitUpata/SelfPlayMah/PlayHuMah` 10001 无监听者，供玩法按需扩展。

### 1.2 BaseMahGameActEvent — 表现/动画通告

| 常量 | 值 | 派发方 | 10001 实际监听方 |
| --- | --- | --- | --- |
| `SelfPlayMah` | `"BaseMahGameActEvent_selfPlayMah"` | 2DViewController `_onPlayMah` | —（10001 无监听） |
| `PlayOutStart` | `"BaseMahGameActEvent_PlayOutStart"` | 2DViewController `onPlayMah` | MainView |
| `PlayOutDown` | `"BaseMahGameActEvent_PlayOutDown"` | 2DViewController `onPlayMah`（出牌落下回调） | MainView |
| `PlayHuMah` | `"BaseMahGameActEvent_PlayHuMah"` | 2DViewController `onHuMah` | —（10001 无监听） |

### 1.3 BaseMahGameGPEvent — 游戏服务（局外）

| 常量 | 值 | 派发方 | 10001 实际监听方 |
| --- | --- | --- | --- |
| `PlayerUpdata` | `"BaseMahGameGPEvent_PlayerUpdata"` | Controller `updatePlayer*` | PlayerView |
| `UserResult` | `"BaseMahGameGPEvent_UserResult"` | Controller `gameResult` | —（10001 无监听） |

### 1.4 GameCommonUIEvent — 通用界面

| 常量 | 值 | 派发方 | 10001 实际监听方 |
| --- | --- | --- | --- |
| `onPlayerCntChange` | `"GameCommonEvent_onPlayerCntChange"` | 人数变化 | MainView / AniView / PlayerView / 2DView |
| `onChatShow` | `"GameCommonEvent_onChatShow"` | 聊天 | PlayerView `showChat` |
| `onDialectChatShow` | `"GameCommonEvent_onDialectChatShow"` | 方言快捷语 | PlayerView `showDialectChat` |
| `onTotalResult` | `"GameCommonEvent_onTotalResult"` | 总结算 | ResultView `onTotalResult` |

## 2. 监听模式

```typescript
// 装饰器监听（推荐，用于 View / @gf.bean() 类）
@FguiView({...})
class XxxMahMainView extends gf.mvc.UIController<FGUI_..._Declare> {
    @gf.listen(BaseMahGameEvent.Power)
    onPower(data: any) { ... }
}
```

## 3. 事件命名规则

- 模式：`{事件组前缀}_{语义}`（如 `BaseMahGameEvent_ResetUI`）
- **不用** `ON_UPDATE_*` 前缀
- 玩法新增事件：放在 `{PlayKey}GameDefine.ts` 中，命名保持 `{PlayKey}GameEvent_{语义}` 模式

## 4. 监听时序

进局后收到服务端消息才触发的步骤，监听必须是解析这条消息的 Cmd 派发出的事件，派发点与消息时序一致。`WallMah` 由 `BaseMahWallMahCmd` 在收到牌墙消息时派发。发牌后的消息不对发牌前的 `Joker`（`Joker` 由 `BaseMahJokerCmd` 在发牌前派发）。

触发是玩家点击，或时序是开局、重置、重连：监听可以是点击、`ResetUI`、`RelinkEnd`。不要求事件名和参数消息名相同，只要求执行到这一步时，参数字段已经在本地数据里。

同一事项同时有实时和重连时，保留两个监听，不要并成一个事件。

## 5. 禁止

- 禁止绕过事件系统直接调 View 方法（只能通过 dispatch 驱动）
- 禁止在 View 里直接调协议收发（必须通过 Controller）
- 禁止私造事件名（必须定义在 `BaseMahDefine.ts` 或 `{PlayKey}GameDefine.ts`）
