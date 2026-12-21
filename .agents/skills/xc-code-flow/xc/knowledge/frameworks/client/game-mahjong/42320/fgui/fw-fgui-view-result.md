<!--
@xc.asset id: fw-fgui-view-result
@layer: fw
@stage: 3-design,4-code
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/fgui/fw-fgui-view-result.md
@delta: override
@source: assets/42320/script/layer/HangzhouMahjongMahResultView.ts, assets/42320/script/layer/comp/HangzhouMahjongMahResultMidInfoComp.ts, assets/42320/script/layer/comp/HangzhouMahjongMahResultLeftInfoComp.ts, assets/common_game/layer/boxRoom/BoxRoomMahResultNewView.ts
@purpose: 杭州麻将小结算壳、Mid/Left 子组件、控制器页值
@consumers: client 3-design/4-code
-->

# hangzhoumahjong_mah_result（杭州麻将小结算）

> 当前结算 = 公共壳 `BoxRoomMahResultNewViewBase` + 42320 的 Mid/Left 内容组件。
> 42320 **没有**独立 ResultView 根组件；`HangzhouMahjongMahResultView` 的 `fguiObject` 是公共壳 `BoxRoomMahResultNewView`。

## 1. 壳与包

| 项 | 内容 |
|---|---|
| 类 | `HangzhouMahjongMahResultView extends BoxRoomMahResultNewViewBase` |
| View 名 | `HangzhouMahjongMahResultView` |
| bundle | `PackageCommonGame.FguiPackageGame` |
| packages | `game_back_buttons`、`game_active_common`、`game_mystic`、`box_room_mah_result_new` |
| exPkgs | `{module:"42320", pkg:"hangzhoumahjong_mah_common"}`、`{module:"42320", pkg:"hangzhoumahjong_mah_result"}` |
| fguiObject | `BoxRoomMahResultNewView` |
| 层序 | `FuiCommonGameViewSorting.Result`（13） |
| 挂载点 | `KW_MID_COMP` → Mid；`KW_LEFT_BOTTOM` → Left |
| 挂载方式 | `midCompLoader.url = UIPackage.getItemURL(HangzhouMahjongViewPackage.Result, "HangzhouMahjongMahResultMid")` + `FguiCompBind`；Left 同理 |

## 2. 触发链路

```
MsgResultHu(1286)
  → HangzhouMahjongResultHuCmd.dealData
    → 写 GameData
    → _playHuAni()（逐条 dispatch HuMah）
    → dispatch HangzhouMahjongResultHu
  → HangzhouMahjongMahMainView.onResultHu
    → _buildResultPayload()
    → controller.storeFupanResult(payload)
    → controller.showResultAfterDelay()（3 秒）
  → HangzhouMahjongController.showResult()
    → pfbm.uiFgui(Result).showFgui(payload)
  → HangzhouMahjongMahResultView.initUI()
    → super.initUI()
    → onInitGameContent() → _bindResultMid / _bindResultLeft
```

回放：`HangzhouMahjongController.gameResult(ScoreNotify)` 在 `isHuiFang` 时直接弹已暂存的 payload；正常对局不走 `ScoreNotify`。

## 3. 数据接口（IhangzhoumahjongMahResultViewData）

| 字段 | 来源 | 说明 |
|---|---|---|
| `banker` / `bankerLevel` | `HangzhouMahjongGameData.zhuangSeat` / `bankerLevel` | 庄 / 牢庄档位 |
| `win_lost` | `winLosts` | 各座输赢 |
| `hands` | `playerHands` | 亮牌（`player_hands`） |
| `hu_items` | `huItems` | 胡牌明细 |
| `jokerMahs` | `jokerValues` | 财神牌值 |
| `walls` | `remainingWallCards` | 剩余牌墙 |
| `fanDetails` / `baoSettles` | `fanDetails` / `baoSettles` | 番型 / 承包 |
| `extraScores` | `extraScore` | 跟庄等额外分 |
| `doubleItems` | `doubleItems` | 加倍状态 |
| `enableThreeTanBao` | `enableThreeTanBao` | 三摊承包开关 |
| `end_type` / `selfScore` / `selfWinLost` | `endType` / `winLosts` | 结束类型 / 自己分 / 输赢态 |

## 4. Mid（玩家行）

类：`HangzhouMahjongMahResultMidInfoComp`，`fguiObject = HangzhouMahjongMahResultMid`。

| 区域 | 元件 / 控制器 | 规则 |
|---|---|---|
| 列表 | `KW_ListPlayers`（`ResultItem`） | 行数 = `getAllPlayers()`；下标 ≠ 本地座位 |
| 玩家 | `KW_Click_Head`、`KW_Nickname`、`KW_Seat_Name` | 头像点击打开用户信息 |
| 分数 | `KW_Score`、`C_WinLost`、`C_IsSelf`、`C_IsBank`、`C_State`、`C_RoomType`、`C_SelfWin` | 净分 / 赢输 / 封顶 / 破产 |
| 副露 | `KW_Comp0..7`、`C_ShowComp`（0..8）、`comboSefl`（`C_ComboType`、`C_IsAnGan`） | 最多 8 组；暗杠盖牌 |
| 手牌 | `KW_Mah_List`、`KW_Mah_Hu`、`C_ShowHu` | 优先 `hu_items`，未胡 / 流局用 `hands` |
| 胡型 | `C_HuType` | 页 ID 9/10/11/12；代码用 selectedIndex 0/1/2/3 |
| 流水 | `KW_Flow` | 番型 / 抢杠胡 / 承包 / 跟庄 / 加倍文案 |
| 财神 | `mahHandSelf.C_ShowPink` | 财神牌染红 |

### 4.1 控制器页值

| 控制器 | 页值 | 代码用法 |
|---|---|---|
| `C_ShowComp` | 0..8 | `selectedIndex = 组数` |
| `C_ShowHu` | 0/1 | `selectedIndex = 0/1` |
| `C_HuType` | `9 不参与 / 10 点炮 / 11 吃胡 / 12 自摸` | `selectedIndex = 0/1/2/3`（**pageId 跳号**） |
| `C_IsBank` | `0 no / 5 yes` | `selectedIndex = 1` 表示庄（**pageId 跳号**） |
| `C_State` | 0 none / 1 top / 2 pc | `selectedIndex` |
| `C_RoomType` | 0 friend / 1 match | `selectedIndex` |
| `C_SelfWin` | 0 lose / 1 win | `selectedIndex` |
| `C_ComboType` | `9 1mah / 0 2mah / 1 3mah / 7 4mah` | `setSelectedPage("1mah"/...)` |
| `mahHandSelf.state` | `0 Default / 1 Down / 4 Stand / 5 Up` | `selectedIndex = CardState` |

## 5. Left（左下财神）

类：`HangzhouMahjongMahResultLeftInfoComp`，`fguiObject = HangzhouMahjongMahResultLeft`。

- 读 `data.jokerMahs` 的 value，过滤 `>0`。
- 为空则整块隐藏。
- 取第一张，`Mah2DBase_Box.setCard(mah, CardState.Up)` + 红色。
- 只展示第一张财神；多财神不展开。

## 6. 壳（BoxRoomMahResultNewViewBase）

| 成员 | 说明 |
|---|---|
| `midCompLoader` / `leftBottomLoader` | `KW_MAIN_LAYER.KW_MID_COMP` / `KW_LEFT_BOTTOM` |
| `initUI(data)` | 初始化壳；内部调用 `onInitGameContent(data)` |
| `onInitGameContent(data)` | 子类挂 Mid/Left |
| `onBtnClose` / `onBtnGoon` / `onBtnShare` / `onBtnSafe` / `onBtnLastmahs` / `onBtnTotal` | 壳按钮 |
| `onTouchBeginTable` / `onTouchEndTable` / `showTable` | 长按看桌 |
| `onTotalResult` | 总结算切末局态 |
| `updateSafeButton` / `onGetXiPaiPropInfo` / `onUpdateReserveShuffle` | 安全中心 / 洗牌 / 好运来 |

42320 子类覆写：

- `onBtnGoon`：末局 `GameEndController.boxRoomBackHall()`，否则 `super.onBtnGoon()`。
- `onTouchBeginTable`：长按阈值改为 0.5 秒。
- `_syncHallButton`：末局主按钮文案改为“返回大厅”。

## 7. 真相源

- `assets/42320/script/layer/HangzhouMahjongMahResultView.ts`
- `assets/42320/script/layer/comp/HangzhouMahjongMahResultMidInfoComp.ts`
- `assets/42320/script/layer/comp/HangzhouMahjongMahResultLeftInfoComp.ts`
- `assets/42320/script/control/HangzhouMahjongController.ts`
- `assets/42320/script/protocol/gameCmd/HangzhouMahjongResultHuCmd.ts`
- `assets/common_game/layer/boxRoom/BoxRoomMahResultNewView.ts`
- `fgui_game/fgui_game_42320/assets/hangzhoumahjong_mah_result/**`
