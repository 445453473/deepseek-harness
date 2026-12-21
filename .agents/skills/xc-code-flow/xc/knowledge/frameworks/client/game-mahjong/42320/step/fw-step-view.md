<!--
@xc.asset id: fw-step-view
@layer: fw
@stage: 3-design,4-code
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/step/fw-step-view.md
@delta: override
@source: assets/42320/script/Game42320.ts, assets/42320/script/layer/**, assets/42320/script/config/HangzhouMahjongGameDefine.ts, fgui_game/fgui_game_42320/**
@purpose: 杭州麻将 View 层序、加载时机、装饰器、生命周期、元件与跨 View 协作
@consumers: client 3-design/4-code
-->

# View 层契约（杭州麻将 42320）

> 当前 42320 有 9 个 `@FguiView` View + 2 个结算子组件 + 1 个手牌控件。2D 牌桌复用 `fgui_lobby` 的 `game_mah`，结算壳复用公共 `box_room_mah_result_new`。
> View 类统一 `extends gf.mvc.UIController<FGUI_..._Declare>`；只有结算 View 继承公共基类 `BoxRoomMahResultNewViewBase`。

## 1. View 分层与命名

| 层 | 类名 | 常量/包 | 职责 |
|---|---|---|---|
| Back | `HangzhouMahjongMahBackView` | `hangzhoumahjong_mah_back` | 背景、房间、底分 |
| Card | `HangzhouMahjongMah2DView` | `game_mah`（bundle `fgui_lobby`） | 牌桌、四座手牌 / 河牌 / 副露 / 胡牌、骰子、方位盘 |
| Player | `HangzhouMahjongMahPlayerView` | `hangzhoumahjong_mah_player` | 头像、庄标、准备、权限光、洗牌预约、聊天 |
| Main | `HangzhouMahjongMahMainView` | `hangzhoumahjong_mah_main` | 操作条、放大牌、听牌入口、财神 / 牌数 |
| Ani | `HangzhouMahjongMahTipAniView`（文件 `HangzhouMahjongMahAniView.ts`） | `hangzhoumahjong_mah_tipAni` | 开局、碰杠、胡、分数、洗牌、三摊、飘 |
| Pop | `HangzhouMahjongMahTingPaiView` | `hangzhoumahjong_mah_tingPai` | 听牌 / 爆头 / 封顶 / 余牌 |
| Pop | `HangzhouMahjongMahSpecfView` | `hangzhoumahjong_mah_specf` | 做牌 |
| Pop | `HangzhouMahjongMahTestView` | `hangzhoumahjong_mah_test` | GM / 测试 |
| Result | `HangzhouMahjongMahResultView` | 公共壳 + `hangzhoumahjong_mah_result` | 小结算 |
| Base | `HangzhouMahjongMahResultMidInfoComp` | `hangzhoumahjong_mah_result` | 结算玩家行 |
| Base | `HangzhouMahjongMahResultLeftInfoComp` | `hangzhoumahjong_mah_result` | 结算左下财神 |
| 控件 | `HangzhouMahjongPlayerHandCards` | `game_mah` + common | 自己手牌 |

## 2. 加载与层序

### 2.1 加载批次

`Game42320.initUI()`：

| 批次 | View |
|---|---|
| 首批 | `Mah2D`、`Main`、`Player`、`TipAni` |
| 好友房非复盘首批追加 | `GameBaseBoxMenuView`、`GameBaseBackButtonsView` |
| 好友房复盘首批追加 | `BoxRoomFupanView` |
| 延迟 | `GameBackPhoneInfoView`、`GameCharmPropView`、`GameHeadLuckyView`、`GamePlayerMysticView`；好友房再加 `GameBackButtonsView`，非好友房加 `GameBackButtonsMatchView`；非复盘加 `GameMenuView` |
| 按需 | `Back`（backView 由加载器最先加载）、`TingPai`、`Specf`、`Test`（T）、`Result`（结算） |

### 2.2 层序

`FuiCommonGameViewSorting` 实际值：

| 值 | 常量 | 42320 View |
|---:|---|---|
| 1 | `Back` | Back |
| 4 | `Card` | 2D |
| 6 | `Player` | Player |
| 8 | `Main` | Main |
| 10 | `Ani` | TipAni |
| 13 | `Result` | Result |

`TingPai` / `Specf` / `Test` 使用 `gf.ViewLayer.Pop`（默认 100），不是 `Top`。

### 2.3 新界面登记

基线和资源目录都没有的 View，除该类 `initUI` 外还要登记。父层规则见 `10001/step/fw-step-view.md` §10，本层落点如下：

- `HangzhouMahjongMahViewName` 增加成员，`@FguiView` 的 `name` 用这个成员。
- 进局就要出现的放进 `Game42320.initUI` 的首批；延后出现的放进延迟批次。点开才出现的不进这两批，由打开方按 ViewName 打开。
- `notLoading` 不代替登记。

## 3. @FguiView 参数

| 参数 | 42320 用法 |
|---|---|
| `name` | `HangzhouMahjongMahViewName.*`；Result 用 `HangzhouMahjongMahResultView` |
| `layer` | 多数 `gf.ViewLayer.Base`；TingPai/Specf/Test `gf.ViewLayer.Pop` |
| `bundle` | `"42320"`；2D 用 `"fgui_lobby"`；Result 用 `PackageCommonGame.FguiPackageGame` |
| `packages` | 依赖包数组，本 View 包放最后 |
| `exPkgs` | Result 挂 42320 的 Common / Result；Player 挂 `game_player_mystic` |
| `fguiObject` | 2D=`BoxScmjMah2DView`；Result=`BoxRoomMahResultNewView`；ResultMid/Left 显式指定 |
| `sortingOrder` | `FuiCommonGameViewSorting.*` |
| `safeArea` | Player/TipAni/Specf/Test/TingPai true；Back/2D/Main/Result false |
| `cachable/notLoading` | TingPai 使用 |

## 4. 生命周期

| 阶段 | 用途 |
|---|---|
| `initUI()` | 创建控件、绑定列表 / 触摸、初始化数据 |
| `onUIBinded()` | 手动 `addClick`、控制器事件；只有 Test 覆写 |
| `onUnUIBinded()` | 解绑；2D 为空实现 |
| `onDestroy()` | 清定时器 / 全局缓存；2D 覆写 |

按钮绑定：

- 静态按钮 `KW_BTN_Foo` → 框架自动绑定 `onBtnFoo`（`FguiView.processBtnEvent`）。
- 动态节点 / 列表行 → `this.addClick(node, handler)`，复用前 `clearClick()`。
- 有自动绑定时不要再 `addClick`。

## 5. View 总表

| View | 关键元件 | 交互 |
|---|---|---|
| Back | `C_Match`、`C_GameTxt`、`KW_Icon_Game`、`KW_Txt_Game_Name`、`KW_Txt_Match_Room_Name`、`KW_Txt_Match_Base_Score` | 无点击；`onVsPlayerInfo` 覆写房间 / 底分 |
| 2D | `KW_WallNode`（隐藏）、`KW_HandMah_0..3`、`KW_ComboMah_0..3`、`KW_HuMah_0..3`、`KW_OutNode.KW_Out_i`、`KW_DeskCent.KW_Light_i/KW_Clock_Num/KW_ANI_DICE_i`、`KW_Desk_Image` | 触摸出牌 / 提牌 / 点桌面收起；无 `KW_BTN_*` |
| Main | `KW_Handler.C_BtnState`、`KW_BTN_Chi/Peng/Gang/Hu/Bao_Ting/Guo/Guo2/Cancel`、`KW_GangGrps`、`KW_CompTing`、`KW_ShowCard0..3`、`KW_Comp_Joker`、`KW_Comp_Wall_Mah_Left` | 吃碰杠胡过、多选、听牌、自动胡 |
| Player | `C_PlayCnt`、`KW_BTNS_PLAYER_0..3`、`PlayerPanel`（`C_Bank`/`C_ZHUANG_POS`/`stateHost`/`C_Trustee`/`C_Offline`）、`KW_XiPai`、`KW_MYSTIC_HEAD`、`KW_MYSTIC_SIDE` | VIP、准备、换座、洗牌预约 |
| TipAni | `ScmjTipAniComponent`（`C_GameEnd`）、`KW_Start`、`KW_Ani_CPG_i`、`KW_Ani_PengGang_i`、`KW_ResultScore_i`、`KW_MixCard_i`、`KW_Text_Tips`、`KW_RandomSeatTip` | 无点击 |
| TingPai | `KW_Main`（`C_Count`/`C_BaoTou`）、`KW_PaiGrp`、`KW_BaoTou`、`KW_FengDing`、`KW_HuNum` | 列表展示；关闭由打开方控制 |
| Specf | `C_SpecfType`、`KW_List`、`KW_TxtSeat`、`KW_TxtSelect`、`KW_TxtTakeSeat`、`KW_BTN_Commit_Next/End`、`KW_BTN_Take_For_Seat/Wall_Asc/Desc`、`KW_BTN_Del_Wall` | 拖选、做牌、抓牌、删墙 |
| Test | `KW_ComboAni`、`KW_BTN_Specf/End/Copy/Copy0..2`、`KW_Hand0..2`、`KW_TxtAppid/Boxid/Roundid/SelfSeat` | 协议模拟、打开做牌 |
| Result | 公共壳 `KW_MID_COMP` / `KW_LEFT_BOTTOM`、`KW_BTN_GOON/CLOSE/PRESS_SHOW` | 壳按钮由基类处理；Mid/Left 动态挂载 |
| ResultMid | `KW_ListPlayers`、`ResultItem`（`KW_Click_Head`、`KW_Nickname`、`KW_Score`、`KW_Comp0..7`、`KW_Mah_List`、`KW_Mah_Hu`、`KW_Flow`） | 头像点击、流水展开 |
| ResultLeft | `KW_mah` | 无点击 |
| HandCards | `KW_Value/KW_Back/KW_Corner/KW_QS`（基类牌节点） | 触摸、出牌、摸牌、听牌箭头 |

## 6. 2D 牌桌与手牌控件

### 6.1 2DView 初始化

`HangzhouMahjongMah2DView.initUI()`：

1. `Mah2DBase_Box.setMahImagePacket("game_mah")`；隐藏 `KW_WallNode`（只显示剩余张数）。
2. 按“对家 → 上家 → 下家 → 自己”创建 `Mah2DHand_Box` / `Mah2DCombo_Box` / `Mah2DHu_Box` / `Mah2DOut_Box`。
3. 自己 0 号位替换为 `new HangzhouMahjongPlayerHandCards(...)`。
4. 绑定 `KW_Desk_Image` 触摸区；把 `hands_original[0]` 注入 MainView。
5. `initWithPlayCnt` 按人数重排；`DynamicController.addView`。

### 6.2 手牌控件

`HangzhouMahjongPlayerHandCards extends TouchHandCardsBase_Box`：

| 能力 | 方法 |
|---|---|
| 禁打灰化 | `applyPlayLmtsGray` / `clearPlayLmtsGray` |
| 财神染色 | `_applyJokerColor` / `resetCard` |
| 发牌 | `takeFirst` / `playDropDealCards` / `disruptDealCards` |
| 出牌 | `playMah`（本地点击只理牌，托管走基类） |
| 摸牌 | `moMah` |
| 听牌箭头 | `showTingArrow` |

约束：

- 不能用 `hands.length % 3 === 2` 判断摸牌位；用 `mopais[SELF_LOCAL_SEAT]`。
- `isTouchDanFang` 必须在基类清空触摸前调用。
- 四个音效方法是空实现，音效由 View 层播。

## 7. 跨 View 协作

| 方式 | 现状 | 适用 |
|---|---|---|
| 全局事件 | 主流：Cmd 派发，View `@gf.listen` | 数据变化、动画、结算 |
| `FguiCompBind` | Result 挂 Mid/Left | 父 View 持有子组件控制器 |
| 直接引用 | Main ↔ 2D 双向 `getViewController`；Main 直接开关 TingPai/Test/Result | 现状；新代码不要扩散 |
| Controller | View 直接调 `HangzhouMahjongController` / `BaseMahController.sendXxx` | 现状；协议入口仍建议走 Controller |

## 8. 特殊面板

### 8.1 听牌面板

- `HangzhouMahjongMahTingPaiView`，`Pop`，`cachable/notLoading`。
- 数据：`initUI(data)` 取传入或 `gameData.curTingVaule`；为空直接 `close()`。
- `C_Count` 页：`0:1个 / 1:2个 / 2:3个 / 4:4个 / 5:2行 / 6:3行及以上 / 7:baotou`；**pageId 缺 3，代码用 selectedIndex，爆头用 selectedPage "baotou"**。
- 普通态 `KW_PaiGrp`；爆头 / 财飘用 `KW_BaoTou`。
- 任意牌哨兵：0 / 0x7f / 114 / 0xff；或条目 ≥27 全爆头档。

### 8.2 做牌面板

- `HangzhouMahjongMahSpecfView`，`Pop`。
- `C_SpecfType`：0 hand（做发牌）/ 1 take（做牌墙）。
- `KW_List` 触摸拖选；`KW_BTN_Commit_Next/End`、`Take_For_Seat/Wall_Asc/Desc`、`Del_Wall`。
- 座位口径：`initUI` 二次 `seatToLocal`，`_refreshSpecf` 用 `localToSeat` 存回；改动前统一。

### 8.3 测试面板

- `HangzhouMahjongMahTestView`，`Pop`，键盘 T。
- 直接 `cmd.dealData(...)` 模拟协议；测试项含清桌、开局、庄、倒计时、牌墙、财神、发牌、摸打、吃碰杠胡、结算、人数等。
- 只有 `KW_Hand0..2`（缺第 4 座）；`KW_BTN_Close` 同时有手动绑定和继承的 `onBtnClose`，注意覆盖。

## 9. ResetUI 统一清理约定

`BaseMahGameEvent.ResetUI` 是下一局开始前的统一界面清理事件；`BaseMahController.resetForNextRound` 在 `gameData.init()` 后派发。

- **入口层**：`Game42320` 打开的独立二级页面由入口关闭（幂等，先 `pfbm.isShowFgui`）。
- **View 层**：各 View 只清自己拥有的临时节点、按钮组、提示层、放大牌、动画状态、交互状态。
- **不跨 View**：不在一个 View 的 `resetUI` 里关闭另一个 View，不直接改其它模块状态。
- **不清业务数据**：`ResetUI` 只清 UI / 本地交互；`HangzhouMahjongGameData.init()` 负责数据。
- **可重复调用**：页面未打开、节点不存在时不得报错。
- **二级页面清理表**：TingPai / Specf / Test / Result 由打开方关闭；新增独立页面时同步补入口清理。

> **禁止客户端本地终局裁决**：结算分项、封顶、可胡集合、胡牌结果以服务端为准；`ResetUI` 不得清除已收到的业务数据，也不得在客户端重算输赢。

## 10. 真相源

- `assets/42320/script/Game42320.ts`
- `assets/42320/script/layer/**`
- `assets/42320/script/config/HangzhouMahjongGameDefine.ts`
- `fgui_game/fgui_game_42320/assets/**`
- `assets/42320/fgui/**`、`assets/42320/fgui_uideclare/**`
- `assets/common_game/layer/boxRoom/BoxRoomMahResultNewView.ts`
