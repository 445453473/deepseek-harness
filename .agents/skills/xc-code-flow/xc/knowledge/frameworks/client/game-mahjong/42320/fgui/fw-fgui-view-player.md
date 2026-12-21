<!--
@xc.asset id: fw-fgui-view-player
@layer: fw
@stage: 3-design,4-code
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/fgui/fw-fgui-view-player.md
@delta: override
@source: assets/42320/script/layer/HangzhouMahjongMahPlayerView.ts, fgui_game/fgui_game_42320/assets/hangzhoumahjong_mah_player/**, fgui_game/fgui_game_42320/assets/hangzhoumahjong_mah_common/**
@purpose: 杭州麻将玩家头像区、庄标三档、四座向复用与程序接口
@consumers: client 3-design/4-code
-->

# hangzhoumahjong_mah_player（杭州麻将玩家区）

> 当前 `HangzhouMahjongMahPlayerView` 覆盖好友房 / 匹配场 / 金币场；四个座向组件共用 `PlayerPanel`。
> 庄标三档（平庄 / 庄×2 / 庄×3）由 `C_Bank` + `gearIcon` 驱动；加倍角标当前未接线。

## 1. View 与包

| 项 | 内容 |
|---|---|
| 类 | `HangzhouMahjongMahPlayerView extends gf.mvc.UIController<...PlayerView_Declare>` |
| 层序 | `FuiCommonGameViewSorting.Player`（6） |
| bundle | `"42320"` |
| packages | `hangzhoumahjong_mah_common`、`hangzhoumahjong_mah_player` |
| exPkgs | `{module:"fgui_game", pkg:"game_player_mystic"}` |
| `safeArea` | true |

## 2. 结构

| 节点 | 用途 |
|---|---|
| `C_PlayCnt` | 2 / 3 / 4 人布局；页面名称是 `"2"/"3"/"4"` |
| `KW_BTNS_PLAYER_0` | 自己（`PlayerSelf`） |
| `KW_BTNS_PLAYER_1` | 右家（`PlayerRight`） |
| `KW_BTNS_PLAYER_2` | 对家（`PlayerTop`） |
| `KW_BTNS_PLAYER_3` | 左家（`PlayerLeft`） |
| `KW_POS_FREE` / `KW_POS_GAME` | 自己头像空闲 / 游戏位 |

`PlayerPanel` 关键节点：

| 节点 / 控制器 | 规则 |
|---|---|
| `C_Bank` | `0 不显示 / 1 平庄 / 2 庄二 / 3 庄三` |
| `KW_Img_zhuang` | Loader；`gearDisplay pages="1,2,3"`；`gearIcon pages="2,3"` |
| `C_ZHUANG_POS` | `0 右 / 1 左` |
| `stateHost` | `0 普通 / 1 房主` |
| `C_Trustee` / `C_Offline` / `C_Empty` | 托管 / 离线 / 空位 |
| `KW_ANI_POWER` | 当前操作者头像光圈 |
| `KW_MYSTIC_HEAD` / `KW_MYSTIC_SIDE` | 玄学头像 / 边 |
| `C_Mult` | 页 ID 2/3/4；当前无 gear，界面不显示 |

`PlayerSelf/Top/Left/RightBase`：`C_Ready`、`C_XiPai`、`C_ShowVipTip`、`KW_Icon_Ready`、`KW_XiPai`、`KW_Vip_Show_Btn`、`KW_Red_Point`（仅 Self）。

## 3. 程序接口

| 接口 | 说明 |
|---|---|
| `C_Bank.selectedIndex` | 0 / 1 / 2 / 3（不显示 / 平庄 / 庄二 / 庄三） |
| `C_ZHUANG_POS.selectedIndex` | 0 / 1（右 / 左） |
| `stateHost.selectedIndex` | 0 / 1（普通 / 房主） |
| `onShowZhuang(seat, page)` | 用 `bankerMarkPage(bankerLevel)`；若 page ≥ pageCount 回落到 1 |
| `onHideZhuang(seat)` | `C_Bank = 0` |
| `onShowPower` / `onShowPowerAni` | 头像光圈 |
| `onUpdateScore` / `onPlayerUpdata` | 分数刷新（服务端座位转本地） |
| `onPlayerCntChange` | 按人数重排 + 刷新玩家 |

## 4. 事件

| 事件 | 行为 |
|---|---|
| `GameCommonEvent_onPlayerEnter` | 刷新玩家 |
| `GameCommonEvent_onNotifyPlayerDataChange` | 玩家数据变化 |
| `GameCommonEvent_onPlayerCntChange` | 2/3/4 人布局 |
| `GameCommonEvent_onChatShow` | 聊天气泡 |
| `GameCommonEvent_onDialectChatShow` | 空实现 |
| `GameCommonEvent_onTriggerPlayerVipShowTip` | VIP 气泡 |
| `GameCommonEvent_onOtherXipaiNotify` / `onPlayerReserveShuffle` | 洗牌预约 |
| `GameCommonEvent_onRandomSeat` | 换座动画 |
| `GameCommonEvent_onShowGameResult` | 结算显示 |
| `BaseMahGameEvent.StartGame` / `StartAniEnd` / `EndGame` | 开局 / 结束位置 |
| `BaseMahGameEvent.PlayerScore` | 分数 |
| `HangzhouMahjongGameEvent.HangzhouMahjongJuData` | 庄 / 局数据 |
| `HangzhouMahjongGameEvent.HangzhouMahjongDoubleUpdate` | 加倍状态 |
| `HangzhouMahjongGameEvent.HangzhouMahjongGameConfig` | 清准备标 |
| `HangzhouMahjongGameEvent.HangzhouMahjongVsPlayerInfo` | 金币场主人信息 |
| `HangzhouMahjongMahUIEvent.onShowZhuang` / `onHideZhuang` / `onShowPowerAni` / `onUpdateScore` | 庄 / 权限光 / 分数 |

## 5. 落点与步骤

1. **改庄标**：改 `PlayerPanel.xml` 的 `C_Bank` / `KW_Img_zhuang` / `gearIcon`。
2. **改切图**：改 common 包 `img_bs_zhuang_x2/x3` 登记与 atlas。
3. **改左右换位**：改 `C_ZHUANG_POS`，不要改节点坐标。
4. **改房主标记**：改 `stateHost`，不要复用 `C_Bank`。
5. **改加倍角标**：先补 `KW_Mult` / `gearIcon`，再决定用 selectedIndex 还是 pageId；当前无 UI。
6. **验证**：4 座位 × 4 页逐项检查；左右换位；房主 / 普通。

## 6. 真相源

- `assets/42320/script/layer/HangzhouMahjongMahPlayerView.ts`
- `fgui_game/fgui_game_42320/assets/hangzhoumahjong_mah_player/component/PlayerPanel.xml`
- `.../PlayerSelf.xml` / `PlayerTop.xml` / `PlayerLeft.xml` / `PlayerRight.xml`
- `fgui_game/fgui_game_42320/assets/hangzhoumahjong_mah_common/package.xml`
- `assets/42320/fgui_uideclare/hangzhoumahjong_mah_player/**`
