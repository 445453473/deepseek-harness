# 客户端 View 分层

> 每个 View 对应一个 `@FguiView` 装饰的类（**继承 `gf.mvc.UIController<FGUI_..._Declare>`**），按 `FuiCommonGameViewSorting` 层序渲染。
> View 之间通过 `gf.IEventDispatcher` 通信，不直接互相引用。
> View模版：BackView/2DView/PlayerView/MainView/AniView/SpecfView 六层（详见 `fgui/fw-fgui-guide.md`）。
> 命名派生：View 类名 = `{PlayKey}Mah{Role}View`；FGUI 包名 = `{game_key_lower}_mah_{role}`（2D/做牌共享 `game_mah`）。`{PlayKey}` / `{game_key_lower}` 走客户端身份（`play_key`，缺省才 `game_key`），服务端仍用 `game_key`。完整映射见 `../fgui/fw-fgui-guide.md` 的“包→View 映射（模板变量）”；组件名从交互步骤卡的「控件」「赋值」取。

## 1. 2D 牌控件 View（Card 层）

### 1.1 2DView 初始化代码模式（② 玩法实现）

`{PlayKey}Mah2DView` 继承 `gf.mvc.UIController`（`fguiObject:"BoxScmjMah2DView"`，bundle `"fgui_lobby"`，packages `["game_mah"]`），`initUI()` 中创建 mahModule 公共牌控件：

```
// 1. 创建牌墙控件（Mah2DWall_Box）+ 4 个墙节点
this.wall = new Mah2DWall_Box(view.KW_WallNode);

// 2. 创建 4 方向手牌控件（Mah2DHand_Box，各带方位 ui 资源）
this.hands_original[i] = new Mah2DHand_Box(view.KW_HandMah_i, i, "ui://game_mah/mahHandXxx");

// 3. 创建 4 方向出牌/组合/胡牌控件（mahModule 公共控件）
this.outs_original[i] = new Mah2DOut_Box(view.KW_OutNode.KW_Out_i, outArrow, "ui://game_mah/outXxxTier4", i);
this.combos_original[i] = new Mah2DCombo_Box(view.KW_ComboMah_i, "ui://game_mah/comboXxx", i);
this.hus_original[i] = new Mah2DHu_Box(view.KW_HuMah_i, outArrow, "ui://game_mah/huTierXxx", i);

// 4. 自己 0 号位替换为玩法手牌控件（含鬼牌/触摸区）
this.hands_original[0] = new {PlayKey}PlayerHandCards(this, 0);

// 5. 创建牌桌中心控件
this.deskCenter = new BaseMahDeskCenter(view.KW_DeskCent);

// 6. 覆写 setDongFengSeat 实例方法（② 特殊模式）
this.deskCenter.setDongFengSeat = (dongFengSeat) => {
    // 按 SC_PLAYER_LOCAL_SEAT_MAP3 点亮 KW_Light_i 方位灯光
};

// 7. 绑定 BaseMah2DViewController 并 initController/initSelfHand
this._viewController.initController(this._mahController);
this._viewController.initSelfHand(this.hands_original[0]);

// 8. 玩家数适配（2/3/4 人切换出牌位资源 + 重排 viewController 数组）
this.initWithPlayCnt(playerCount);
```

> 手牌/出牌/组合/胡牌/牌墙控件**全部来自 mahModule 品类公共库**（`Mah2DHand_Box`/`Mah2DOut_Box`/`Mah2DCombo_Box`/`Mah2DHu_Box`/`Mah2DWall_Box`），玩法**只自建自己手牌控件** `{PlayKey}PlayerHandCards`。`BaseMah2DViewController` 全部 ①，玩法不重写。

### 1.2 BaseMah2DViewController 事件监听（真相源 `BaseMah2DViewController.ts`）

| 事件 | 方法 | 职责 |
| --- | --- | --- |
| `ResetUI` | `resetUI` | 清理所有牌控件 |
| `StartGame` | `onStartGame` | 开局（内部 resetUI） |
| `JuData` | `onJuData` | 设置东风位 |
| `ThrowChip` | `onThrowChip` | 骰子动画（`deskCenter.throwChip`，重连/复盘跳过） |
| `WallMah` | `onWallMah` | 牌墙渲染 + 剩余数文本 |
| `TakeFirst` | `onTakeFirst` | 发牌：逐张渲染手牌 |
| `TakeMah` | `onTakeMah` | 摸牌：新手牌加入手牌区 + 凑牌动画 |
| `PlayMah` | `onPlayMah` | 出牌：从手牌区移除，加入出牌区 |
| `Power` | `onPower` | 权限：出牌开关 + 倒计时 |
| `ComboMah` | `onComboMah` | 组合牌：碰/杠/吃展示（补杠走 addComboBuGang） |
| `WaitInfo` | `onWaitInfo` | 听牌：听牌箭头 |
| `HuMah` | `onHuMah` | 胡牌：胡牌展示 |
| `Drawn` | `onMahDrawn` | 结束摊牌 |
| `PlayerMah` / `OutMah` / `JustOut` | 对应 onXxx | 重连快照重建 |
| `FupanRecover` | `onFupanRecover` | 复盘重建 |

> 2DViewController 不监听 `RelinkStart`/`RelinkEnd`（由 recoverCmd 自派发）。`OnShowCouPaiAni` 为凑牌动画非监听方法。

### 1.3 牌桌组件 ID

| 组件 | ID | 说明 |
| --- | --- | --- |
| 手牌区 | `KW_HandMah_i` | 4 座手牌 |
| 出牌区 | `KW_OutNode.KW_Out_i` | 4 座出牌 |
| 组合牌 | `KW_ComboMah_i` | 4 座碰/杠/吃 |
| 胡牌 | `KW_HuMah_i` | 4 座胡牌展示 |
| 牌墙 | `KW_WallNode`（wall0~3） | 剩余牌墙 |
| 牌桌中心 | `KW_DeskCent` | 计时器/骰子/方位灯光 |
| 墙剩余数 | `KW_Wall_Num` | 挂到 `BaseMah2DViewController.mahNumText` |

### 1.4 牌渲染要点

- 仅 3 门数牌（万/条/筒），无字/箭/花牌（玩法约定）
- 暗杠对非本人裁剪：渲染层 `Mah2D*_Box` 处理
- 手牌排序：按花色+数值，缺门花色不参与排序
- 刚摸的牌 `mopais` 单独高亮

## 2. 操作条 View（Main 层）

### 2.1 按钮显隐规则（10001 模板 `XxxMahMainView`）

> 按钮绑定规范见 `rules/fw-rules-view-bind.md`。`onPower` 控制显隐，`initBtnSkin` 配皮肤。

| 按钮 | 显隐条件 | 说明 |
| --- | --- | --- |
| 胡 `KW_BTN_Hu` | `curPower` 含 `POWER_ID_HU` | 显示倍数 `KW_HuInfo` + 可胡牌 `KW_HuMah` |
| 碰 `KW_BTN_Peng` | `curPower` 含 `POWER_ID_PONG` | → `changeToGangGrps`（多选弹层） |
| 杠 `KW_BTN_Gang` | `curPower` 含 `POWER_ID_KONG \| POWER_ID_REPLACE` | → `changeToGangGrps` |
| 吃 `KW_BTN_Chi` | `curPower` 含 `POWER_ID_CHOW` | → `changeToGangGrps` |
| 过 `KW_BTN_Guo` | `curPower` 含 `POWER_ID_CANCEL_S` | 需发回服务端 |
| 过 `KW_BTN_Guo2` | `curPower` 含 `POWER_ID_CANCEL_C` 且非特殊情况 | 无需发回服务端 |
| 听 `KW_BTN_Ting` | — | 10001 模板默认隐藏（注释"屏蔽听"） |
| 取消 `KW_BTN_Cancle` | 吃碰杠多选时 | 返回主按钮组 |

### 2.2 MainView 附加结构

| 组件 | ID | 说明 |
| --- | --- | --- |
| 听牌弹层 | `KW_Ting_Node`（`KW_HuNum` + `KW_Ting_List`） | 提牌时显示可听牌列表 |
| 杠多选弹层 | `KW_Handler.KW_GangGrpList` | 吃/碰/杠多选时弹出 |
| 放大牌 | `KW_ShowCard_i` | 出牌后显示 1s 放大牌（`PlayOutStart`） |
| 按钮皮肤 | `KW_Handler.KW_BTN_*.KW_Ani.skinName` | chi/peng/gan/guo/hu/baotin/quxiao |

- 事件监听：`ResetUI` / `onPlayerCntChange` / `Power` / `PlayOutStart` / `PlayOutDown` / `UserResult`
- 出牌音效：`PlayOutStart` → `playActionSound(PLAY, mahValue, sex)`；`PlayOutDown` → `playEffectSound(chuPai)`
- 托管：`cancelAuto()` → `tableController.reqTrustee(boxid, kInvalid)`

## 3. 玩家头像 View（Player 层）

### 3.1 事件监听（10001 模板 `XxxMahPlayerView`）

| 事件 | 方法 | 职责 |
| --- | --- | --- |
| `BaseMahGameGPEvent.PlayerUpdata` | `onPlayerUpdata` | 刷新玩家名/分数/头像 |
| `BaseMahGameEvent.JuData` | `onJuData` | 庄家图标 |
| `BaseMahGameEvent.Power` | `onPower` | 倒计时时钟动画 |
| `GameCommonUIEventDefine.onChatShow` | `showChat` | 聊天（表情/快捷语） |
| `GameCommonUIEventDefine.onDialectChatShow` | `showDialectChat` | 方言快捷语 |
| `BaseMahGameEvent.ResetUI` | `resetUI` | 清理庄家/时钟图标 |

### 3.2 UI 结构

| 组件 | ID | 说明 |
| --- | --- | --- |
| 头像区 | `KW_Player_0~3` | 4 座头像，座次用 `SC_PLAYER_LOCAL_SEAT_MAP[playCnt]` 映射 |
| 名字/分数 | `KW_Name_Str` / `KW_Money_Str` | 昵称/分数 |
| 庄标 | `KW_Zhuang_Icon` | 庄家图标 |
| 时钟 | `KW_Clock_Ani` | 倒计时动画 |
| 聊天气泡 | `KW_Chat`（`KW_Chat_Text`/`KW_Chat_Ani`） | 表情/文字气泡，1.5s 自动隐藏 |

## 4. 动画 View（Ani 层）

### 4.1 事件监听（10001 模板 `XxxMahAniView`）

| 事件 | 方法 | 职责 |
| --- | --- | --- |
| `GameCommonUIEventDefine.onPlayerCntChange` | `initWithPlayCnt` | 按玩家数缓存特效数组 |
| `BaseMahGameEvent.StartGame` | `onStartGame` | 播 `KW_GameStart_Ani` 开局 spine（重连/回放跳过） |
| `BaseMahGameEvent.ComboMah` | `onComboMah` | 按 CombType 切 chi/peng/gang skin 播组合特效 |
| `BaseMahGameEvent.HuMah` | `onHuMah` | 按 `hu_seat == df_from` 切 zimo/hu skin 播胡特效 |

### 4.2 UI 结构

| 组件 | ID | 说明 |
| --- | --- | --- |
| 开局动画 | `KW_GameStart_Ani` | 开局 spine |
| 组合特效 | `KW_Combo_Ani_0~3` | 吃/碰/杠特效 |
| 胡特效 | `KW_Hu_Ani_0~3` | 胡/自摸特效（GLoader3D，播完自动隐藏） |

> 番型飘字、杠分飘字、呼叫转移飘字是玩法在 AniView 的扩展（`HuMah` 处理 `MsgHuEx.hu_items[].fan_ids`）。10001 模板仅含基础 spine 特效。

## 5. 特殊面板 View（Top 层）

### 5.1 做牌面板（10001 模板 `XxxMahSpecfView`）

- 继承 `gf.mvc.UIController`，`fguiObject:"Mah2DCheat"`，bundle `"fgui_lobby"`，packages `["game_mah"]`，Top 层
- 监听 `BaseMahGameEvent.SpecfData` → `onSpecfData`（刷新可做牌列表）
- 打开时机：Game 入口 `onSpecfPower`（收到 `SpecfPower`）时 `uiFgui("XxxMahSpecfView").showFgui()`
- 交互：可选牌 `KW_Mahs`（点击移入 `KW_Mahs_Send`）；`_onClear` 重选；`_onSend` 收集牌值调 `_mahController.sendSpecfHand(mahValues, specfLoaclSeat)` 后关闭

## 6. 背景 View（Back 层）

- `{PlayKey}MahBackView`：纯静态背景层（`xxx_mah_back` 包），`initUI()` 空实现，**无事件监听**

## 7. 结算列表（Result 层）

- 内容组件是 `{PlayKey}MahResultListComp`，包 `{game_key_lower}_mah_result`，`fguiObject` 为 `ListView`
- Game 入口把该脚本设到 `BoxRoomMahResultFrameView`。壳按钮在公共结算框，不在这个包里
- 列表只渲染传入的结算快照和本家流水，不监听结算事件
- 组件与控制器见 [fgui/fw-fgui-view-result.md](../fgui/fw-fgui-view-result.md)

## 8. 2DView 附加逻辑（10001 模板 `XxxMah2DView`）

| 方法 | 职责 |
| --- | --- |
| `onChangeMahWall(bShow)` | 切换牌墙 4 个 wallbg 显隐（监听字符串事件 `"BOX_SCMJ_onChangeMahWall"`） |
| `initWithPlayCnt(cnt)` | 2/3/4 人切出牌位资源并重排 viewController 数组（监听 `onPlayerCntChange`） |
| `resetUI()` | 隐藏 `KW_Out_Arrow`（监听 `ResetUI`） |
| `_registerAbnormalMahValueCallback()` | 异常牌检测：打印玩家信息 + 打点上报 `SCMJ_ALL_ANIM_ERROR` |
| `onDestroy()` | `(gf.App.inst.context.getBeanByName("Game{PlayKey}") as any).clear()` 退出清理 |

## 9. ResetUI 统一清理约定

`BaseMahGameEvent.ResetUI` 是下一局开始前的统一界面清理事件。Controller 完成本局数据重置和结算关闭后派发；具体页面清单由本玩法详细设计确定。

### 9.1 玩法入口层

- `Game{game_id}.ts` 监听 `ResetUI`。
- 负责关闭本玩法入口打开的独立二级 FGUI 页面。
- 关闭前使用 `pfbm.isShowFgui()` 判断，关闭操作必须幂等。
- 新增独立二级页面时，必须同步补充入口层的 `ResetUI` 关闭逻辑。

### 9.2 View 层

- Main、2D、Player、Ani、Specf 等已有 View 按需监听 `ResetUI`。
- 只清理自身拥有的临时节点、按钮组、提示层、放大牌、动画状态和交互状态。
- 不在 View 中关闭其他 View，不直接修改其他模块状态。
- 当前 View 内部的二级面板由所属 View 在 `resetUI()` 中隐藏；独立 FGUI 页面由其打开方关闭，不能只依赖父 View 的清理。

### 9.3 数据与清理边界

- `ResetUI` 负责界面和本地临时交互状态清理，不负责清空 `GameData`。
- `GameData` 的清理由 Controller/GameData 的生命周期方法负责。
- 清理 UI 不得默认清除已经收到的业务数据。
- 处理必须可重复调用；页面未打开、节点已隐藏或可选节点不存在时不得报错。
- 玩法详设应维护独立二级页面清理表，至少记录页面、打开方、打开条件和 `ResetUI` 关闭位置。

## 10. 新界面加载登记

基线和 `assets/<client_res_id>` 里都没有的 View，只写界面类的 `initUI` 不够。入口不加载它，进局不会出现。

入口文件是 `assets/<client_res_id>/script/Game<client_res_id>.ts`。类名用该文件 `export class` 的名字，不用文件名。加载在这个类的 `initUI`，调用 `pfbm.loadGameResourceProcess`。

| 参数 | 何时写入 |
| --- | --- |
| `strViewList` | 进局就要出现 |
| `strDelayViewList` | 进局后延后出现 |
| `backView` | 背景层，由加载器最先加载 |
| 不写入以上名单 | 点开才出现 |

链路写这些新增行：

1. 分类 `define`：`{PlayKey}MahViewName` 增加成员，值是 View 类名字符串。`@FguiView` 的 `name` 用这个成员。
2. 进局就要出现或延后出现的界面，再写一行分类 `interaction`：入口类的 `initUI`，把该成员放进上表对应参数。点开才出现的界面不写这一行；打开它的步骤按这个成员调用。

`notLoading` 只表示不走加载条，不代替名单登记。独立二级页面还要按 §9.1 在入口的 `ResetUI` 里关闭。

## 11. 禁止

- 禁止 View 之间直接互相引用（只能通过事件通信）
- 禁止在 View 里直调 `send()`（必须通过 `BaseMahController`）
- 禁止客户端本地终局裁决
- 禁止新 View 只建类文件、不按 §10 登记界面名和加载名单
