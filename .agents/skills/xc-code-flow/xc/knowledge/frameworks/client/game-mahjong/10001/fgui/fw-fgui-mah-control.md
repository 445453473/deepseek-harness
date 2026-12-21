<!--
@xc.asset id: fw-fgui-mah-control
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: client interaction call catalog
@consumers: design-detail-skill, design-detail-client-interaction-skill
-->

# 客户端交互可调用入口

> 牌控件导出名以 `assets/biz_modules/mahModule/index.ts` 为准。源码类名不带 `_Box`，详设写导出名。
> 桌面、头像、操作条、动画、结算以 `assets/10001` 为准。玩法类名把 `Xxx` 换成自己的 PlayKey，检查认可以对应后缀结尾的类名。
> 本表只列公开方法，不贴源码。事件短名以 [fw-step-event.md](../step/fw-step-event.md) 为准。

## 1. 类

| 导出名 | 源码类 | 文件 |
| --- | --- | --- |
| `TouchHandCardsBase_Box` | `TouchHandCardsBase` | `TouchHandCardsBaseBox.ts` |
| `Mah2DHand_Box` | `Mah2DHand` | `Mah2DHandBox.ts` |
| `Mah2DOut_Box` | `Mah2DOut` | `Mah2DOutBox.ts` |
| `Mah2DList_Box` | `Mah2DList` | `Mah2DListBox.ts` |
| `Mah2DCombo_Box` | `Mah2DCombo` | `Mah2DComboBox.ts` |
| `Mah2DHu_Box` | `Mah2DHu` | `Mah2DHuBox.ts` |
| `Mah2DWall_Box` | `Mah2DWall` | `Mah2DWallBox.ts` |
| `Mah2DBase_Box` | `Mah2DBase` | `Mah2DBaseBox.ts` |
| `BaseMahDeskCenter` | `BaseMahDeskCenter` | `base_mahjong/component/BaseMahDeskCenter.ts` |
| `BaseMah2DViewController` | `BaseMah2DViewController` | `base_mahjong/control/BaseMah2DViewController.ts` |
| `XxxMahPlayerView` | `XxxMahPlayerView` | `script/layer/XxxMahPlayerView.ts` |
| `XxxMahMainView` | `XxxMahMainView` | `script/layer/XxxMahMainView.ts` |
| `XxxMahAniView` | `XxxMahAniView` | `script/layer/XxxMahAniView.ts` |
| `XxxMahResultListComp` | `ListView` | `script/layer/comp/XxxMahResultListComp.ts` |

本家手牌是玩法 `PlayerHandCards`，继承 `TouchHandCardsBase_Box`。他家手牌是 `Mah2DHand_Box`。`Mah2DOut_Box` / `Mah2DHu_Box` 继承 `Mah2DList_Box`。玩家、主界面、动画的玩法类名以 `MahPlayerView`、`MahMainView`、`MahAniView` 结尾。小结算列表类名以 `MahResultListComp` 结尾，`fguiObject` 是 `ListView`。

## 2. 方法

| 方法 | 所在类 | 作用 |
| --- | --- | --- |
| `setGrayValuesLocked` | `TouchHandCardsBase_Box` | 按牌值置灰并 `touchable=false`；空表恢复颜色与点击 |
| `setGrayValues` | `TouchHandCardsBase_Box` | 按牌值只改颜色，不锁点击 |
| `setHandsGray` | `TouchHandCardsBase_Box` | 整手置灰或恢复；`false` 清空灰表 |
| `setUnTouchValues` | `TouchHandCardsBase_Box` | 只写入不可点牌值表，不改颜色、不改 `touchable` |
| `setYellowValues` | `TouchHandCardsBase_Box` | 写入黄牌牌值表 |
| `setLaiziValues` | `TouchHandCardsBase_Box` | 写入癞子牌值表 |
| `setUpMahsDownByValue` | `TouchHandCardsBase_Box` | 按牌值放下已提起的牌 |
| `setUpMahDownByValue` | `TouchHandCardsBase_Box` | 按单牌值放下 |
| `putDownMahAll` | `TouchHandCardsBase_Box` | 放下全部提起的牌 |
| `putDownMahByOrder` | `TouchHandCardsBase_Box` | 按序放下 |
| `upDownCard` | `TouchHandCardsBase_Box` | 切换提起与放下 |
| `getMahsUp` | `TouchHandCardsBase_Box` | 读已提起的牌值 |
| `liPai` | `TouchHandCardsBase_Box` | 理牌动画后重绘 |
| `showLightAni` | `TouchHandCardsBase_Box` | 亮牌动画 |
| `showCouPaiAni` | `TouchHandCardsBase_Box` | 按索引凑牌动画 |
| `showCouPaiAniByValue` | `TouchHandCardsBase_Box` | 按牌值凑牌动画 |
| `showCouPaiAnim` | `TouchHandCardsBase_Box` | 单节点凑牌动画 |
| `findLastItem` | `TouchHandCardsBase_Box` | 按牌值找最后一张 |
| `findFirstItem` | `TouchHandCardsBase_Box` | 按牌值找第一张 |
| `setTouchArea` | `TouchHandCardsBase_Box` | 绑定触摸热区 |
| `onTouchBegin` | `TouchHandCardsBase_Box` | 基类内部：按下 |
| `onTouchMove` | `TouchHandCardsBase_Box` | 基类内部：滑动 |
| `onTouchEnd` | `TouchHandCardsBase_Box` | 基类内部：抬起并判定出牌 |
| `canPutCard` | `TouchHandCardsBase_Box` | 能否出牌 |
| `canTouch` | `TouchHandCardsBase_Box` | 能否点牌 |
| `maxUpNum` | `TouchHandCardsBase_Box` | 最多提起张数 |
| `curPlayMah` | `TouchHandCardsBase_Box` | 当前打出的牌值 |
| `touchedMah` | `TouchHandCardsBase_Box` | 当前摸到的牌节点 |
| `mahValues` | `TouchHandCardsBase_Box` | 当前手牌牌值 |
| `showTingArrow` | `{PlayKey}PlayerHandCards` | 听牌箭头；基类没有，玩法手牌已实现 |
| `playEffectTakeFirst` | `{PlayKey}PlayerHandCards` | 基类抽象，玩法实现发牌音效 |
| `playEffectOutCard` | `{PlayKey}PlayerHandCards` | 基类抽象，玩法实现出牌音效 |
| `playEffectClickCard` | `{PlayKey}PlayerHandCards` | 基类抽象，玩法实现点牌音效 |
| `playActionPlaySound` | `{PlayKey}PlayerHandCards` | 基类抽象，玩法实现牌值语音 |
| `setCardGrayAt` | `Mah2DHand_Box` | 按索引置灰或还原 |
| `setCardCornerAt` | `Mah2DHand_Box` | 按索引贴或清角标 |
| `markHandCorner` | `Mah2DHand_Box` | 按牌值贴角标，可顺带置灰 |
| `grayAndLockByValue` | `Mah2DHand_Box` | 按牌值置灰；最后一张按 `drawnPlayable` 单独判定。亮倒摸打用 |
| `lockHandExceptDrawn` | `Mah2DHand_Box` | 除最后一张外置灰，不锁点击 |
| `unlockHand` | `Mah2DHand_Box` | 整手恢复颜色并打开点击 |
| `setHandDisplayState` | `Mah2DHand_Box` | 只改显示状态，不重绘 |
| `resetCards` | `Mah2DHand_Box` | 按牌值重绘手牌 |
| `sortMah` | `Mah2DHand_Box` | 排序后重绘 |
| `playMah` | `Mah2DHand_Box` | 从手牌打出一张并返回起点 |
| `getDanFangMah` | `Mah2DHand_Box` | 取单放那张 |
| `setHuFromSeat` | `Mah2DHand_Box` | 设置胡牌来源座位 |
| `clear` | `Mah2DHand_Box` | 清空手牌显示 |
| `updataMahBack` | `Mah2DHand_Box` | 刷新牌背。源码方法名即此拼写 |
| `addMah` | `Mah2DList_Box` | 出牌区或胡牌区加一张 |
| `removeMah` | `Mah2DList_Box` | 按牌值删一张 |
| `removeLastMah` | `Mah2DList_Box` | 删最后一张 |
| `getAllMahNodes` | `Mah2DList_Box` | 取全部牌节点 |
| `setArrowPos` | `Mah2DList_Box` | 箭头移到最后一张 |
| `showSpecialMah` | `Mah2DList_Box` | 按牌值高亮 |
| `showSpecialMahLaizi` | `Mah2DList_Box` | 按牌值标癞子 |
| `changeMah` | `Mah2DOut_Box` | 改最后一张出牌的牌值 |
| `changeRes` | `Mah2DOut_Box` | 换出牌区资源 |
| `getLastMah` | `Mah2DOut_Box` | 读最后一张出牌牌值 |
| `addCombo` | `Mah2DCombo_Box` | 加一副吃碰杠 |
| `addComboBuGang` | `Mah2DCombo_Box` | 补杠 |
| `resetMahs` | `Mah2DWall_Box` | 按剩余张数重绘牌墙 |
| `setMahColor` | `Mah2DBase_Box` | 底层着色。抬起态且未 `force` 时会改回正常色 |
| `throwChip` | `BaseMahDeskCenter` | 按两颗点数播骰子。`isAct` 为假时直接停在点数 |
| `hideChip` | `BaseMahDeskCenter` | 隐藏两颗骰子 |
| `setClock` | `BaseMahDeskCenter` | 中央倒计时数字，并让 `localSeat` 对应边闪烁。不改数字颜色 |
| `setDongFengSeat` | `BaseMahDeskCenter` | 基类方法体为空。2D 视图覆盖该实例方法后点亮风位 |
| `onThrowChip` | `BaseMah2DViewController` | 听 `ThrowChip`，调用 `deskCenter.throwChip` |
| `onJuData` | `BaseMah2DViewController` | 听 `JuData`，调用 `deskCenter.setDongFengSeat` |
| `onWallMah` | `BaseMah2DViewController` | 听 `WallMah`，把 `wallLeftNum` 写入 `mahNumText` |
| `onTakeFirst` | `BaseMah2DViewController` | 听 `TakeFirst`，逐张渲染手牌 |
| `onTakeMah` | `BaseMah2DViewController` | 听 `TakeMah`，新手牌入手牌区 |
| `onPlayMah` | `BaseMah2DViewController` | 听 `PlayMah`，手牌移除并加入出牌区 |
| `onComboMah` | `BaseMah2DViewController` | 听 `ComboMah`，刷新副露 |
| `onHuMah` | `BaseMah2DViewController` | 听 `HuMah`，胡牌展示 |
| `onWaitInfo` | `BaseMah2DViewController` | 听 `WaitInfo`，调用本家 `showTingArrow` |
| `onPower` | `BaseMah2DViewController` | 听 `Power`。本家有出牌权时打开 `canPutCard`、`canTouch`，并 `deskCenter.setClock` |
| `onPlayerUpdata` | `XxxMahPlayerView` | 听 `PlayerUpdata`，写 `KW_Name_Str`、`KW_Money_Str` 与头像 |
| `onJuData` | `XxxMahPlayerView` | 听 `JuData`，只切换 `KW_Zhuang_Icon` 显隐，不写「庄×N」 |
| `onPower` | `XxxMahPlayerView` | 听 `Power`，只显示当前操作者的 `KW_Clock_Ani` |
| `showChat` | `XxxMahPlayerView` | 听 `onChatShow`，表情或文字气泡，1.5 秒后隐藏 |
| `showDialectChat` | `XxxMahPlayerView` | 听 `onDialectChatShow`，方言气泡 |
| `showTingMahs` | `XxxMahMainView` | 打开 `KW_Ting_Node` 并填可听牌 |
| `hideTingMahs` | `XxxMahMainView` | 隐藏听牌面板 |
| `updataTingMahs` | `XxxMahMainView` | 听牌面板已开时按当前提起牌重填。源码方法名即此拼写 |
| `onUpDownMah` | `XxxMahMainView` | 提牌时打开听牌面板，放下时关闭 |
| `onPower` | `XxxMahMainView` | 听 `Power`，按 `curPower` 显隐 `KW_BTN_Chi`、`KW_BTN_Peng`、`KW_BTN_Gang`、`KW_BTN_Hu`、`KW_BTN_Guo`、`KW_BTN_Guo2` |
| `onPlayOutStart` | `XxxMahMainView` | 听 `PlayOutStart`，放大牌显示约 1 秒 |
| `onPlayOutDown` | `XxxMahMainView` | 听 `PlayOutDown`，出牌落桌音效 |
| `changeToGangGrps` | `XxxMahMainView` | 吃碰杠只有一组时直接发送，多组时打开 `KW_GangGrps` |
| `onStartGame` | `XxxMahAniView` | 听 `StartGame`，播 `KW_GameStart_Ani`。重连与复盘不播 |
| `onComboMah` | `XxxMahAniView` | 听 `ComboMah`，按吃碰杠切 `KW_Combo_Ani_i` 的 skin |
| `onHuMah` | `XxxMahAniView` | 听 `HuMah`，自摸切 zimo，点炮切 hu |
| `initUI` | `XxxMahResultListComp` | 按人数切 `CPlayerCount`，逐行渲染并播入场动画 |
| `renderPlayer` | `XxxMahResultListComp` | 写一行的方位、胡型、胡序、输赢分和牌 |
| `renderCards` | `XxxMahResultListComp` | 填 `KW_CompList_1`–`4`、`KW_Mah_List`、`KW_Mah_XZ_Hu` |
| `renderFlow` | `XxxMahResultListComp` | 填本家 `SelfLiuShui` |
| `onBtnDetail` | `XxxMahResultListComp` | 切换 `CDetail` 与 `KW_BTN_Detail.COpen` |
| `resetUI` | `XxxMahPlayerView` | 隐藏庄标与头像时钟。Main、Ani 各有同名方法，控件类写实际那一个。结算列表没有 `resetUI` |

`clear`、`resetCards`、`updataMahBack`、`showSpecialMah`、`showSpecialMahLaizi` 在组合牌、胡牌、牌墙的对应类上同样存在，调用时控件类写实际那一个。

## 3. 选用

- 原位压暗且不能打出：`TouchHandCardsBase_Box.setGrayValuesLocked`。牌值来自 `playLmtsValueMap`。解除再调一次并传入空表。
- 只压暗、仍可点：`setGrayValues`。整手：`setHandsGray`。
- 亮倒后只能打刚摸到的那张：`grayAndLockByValue` 或 `lockHandExceptDrawn`，解除用 `unlockHand`。不要拿这组做吃碰禁手。
- `PlayLmts` 在 10001 的 `BaseMah2DViewController` 上没有监听。要压暗时，由本玩法 2D 视图补听这个事件，再调上面的方法。
- 提牌、横滑出牌已在 `onTouchBegin` / `onTouchMove` / `onTouchEnd` 内完成。玩法不从外部再调。出牌开关用 `canPutCard`、`canTouch`，`BaseMah2DViewController.onPower` 已这么做。
- 源码没有 `setGray`。闭集里没有的方法，详设写「框架无此接口」。
- 骰子：`throwChip`，收起 `hideChip`。倒计时与方位灯：`setClock`。它不把 03、02、01、00 改成黄色。
- 余牌数没有单独方法。`onWallMah`、`onTakeMah` 把 `wallLeftNum` 写入 `mahNumText`。
- 头像、昵称、分数走 `onPlayerUpdata`。庄标只做显隐，走头像视图的 `onJuData`。没有「庄×N」文字接口。头像上的时钟走头像视图的 `onPower`，牌桌中央倒计时走 `setClock`。
- 吃碰杠胡过的显隐走操作条 `onPower`，按 `curPower` 位开关 `KW_BTN_*`。听牌面板走 `showTingMahs` / `hideTingMahs`。
- 开局、吃碰、胡的整段特效走 `onStartGame`、动画视图的 `onComboMah`、`onHuMah`。色块、介绍卡、百分比锚点和逐毫秒时序没有接口。
- 小结算：本玩法 MainView 补听 `UserResult`，调用 `showFgui`，数据进入 `initUI`。界面填哪些节点以交互步骤卡为准。
- 准备文案、开始按钮、空座占位、离线覆盖、账号提示、三摊字效、点过才能出牌，10001 没有对应公开方法。
