<!--
@xc.asset id: fw-step-class-map
@layer: fw
@stage: 2-arch,3-design,4-code
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/step/fw-step-class-map.md
@delta: override
@source: assets/42320/script/**, assets/42320/base_mahjong/**, assets/common_game/**, assets/biz_modules/**
@purpose: 杭州麻将客户端类地图、继承关系、职责边界与「新代码放哪一层」判定
@consumers: client 2-arch/3-design/4-code
-->

# 客户端类地图（杭州麻将 42320）

> 本卡描述当前 `assets/42320` 的类与目录。42320 在 `base_mahjong` 基座上扩展，实际类是 `HangzhouMahjong*`。
> 路径相对 `assets/42320/`；共享模块路径相对 `assets/`。

## 0. 继承关系

- Base 来源：`../../10001/step/fw-step-class-map.md`
- Delta：`override`
- 阅读方式：本卡自包含；§2 是通用四层，§3 是 42320 实际类地图。

## 1. 适用范围

- 2-arch / 3-design 判断「这个功能该改哪个类」。
- 4-code 新增文件前确认落点与依赖。
- 排查「为什么没有 BaseMah2DViewController / BoxHzmjController」。

## 2. 四层架构

| 层 | 路径 | 角色 | 复用方式 |
|---|---|---|---|
| 平台 / 大厅公共 | `assets/common_game/`、`assets/biz_modules/gameBaseModule/` | `TableData`、`BoxRoomData`、`BaseGameController`、层序、公共结算 | 直接 import |
| 麻将品类公共 | `assets/biz_modules/mahModule/` | `MahDefine`、`Mah2D*_Box`、`TouchHandCardsBase_Box` | `import from "mahModule"` |
| 麻将局内基座 | `assets/42320/base_mahjong/` | `BaseMahController`、`BaseMahGameData`、`BaseMahCmdBase`、`BaseMah*Cmd`、`BaseMahDefine` | **copy-in 到 42320** |
| 玩法专属 | `assets/42320/script/` | 入口、Controller、GameData、View、音效、协议、配置 | 每玩法一套 |

> `base_mahjong` 在当前 42320 中是真实父类目录，不是仅参考。`assets/10001/base_mahjong` 是模板来源；42320 已分叉，改动不要只改 10001。

## 3. 42320 类地图

### 3.1 目录布局

| 目录 / 文件 | 内容 |
|---|---|
| `script/Game42320.ts` | 模块入口 `HangzhouMahjongView` |
| `script/config/` | `HangzhouMahjongGameDefine`、`HangzhouMahjongGameSoundConfig` |
| `script/control/` | `HangzhouMahjongController`、`HangzhouMahjongRecoverController`、`HangzhouMahjongSoundController` |
| `script/data/` | `HangzhouMahjongGameData` |
| `script/layer/` | `HangzhouMahjongMah*View`、`comp/` |
| `script/protocol/` | `hzmj_protocol.ts`、`common_protocol.ts`、`gameCmd/`、`recoverCmd/` |
| `base_mahjong/` | `config/BaseMahDefine.ts`、`control/BaseMahController.ts`、`data/BaseMahGameData.ts`、`protocol/BaseMahCmdBase.ts` + `gameCmd/` + `lml_protocol.ts` |
| `fgui/`、`fgui_uideclare/` | FGUI 发布产物 / 生成声明 |
| `doc/` | 打牌阶段标记、重连、回放说明 |

### 3.2 入口层

| 文件 | 类 / 符号 | 职责 |
|---|---|---|
| `script/Game42320.ts` | `HangzhouMahjongView extends gf.ModuleBase` | `@gf.module({name:"GameHangzhouMahjong"})`；`start()` 创建 GameData / Controller；`initUI()` 加载 View；键盘 T 打开 Test |
| 同上 | `window.Game42320` | 对外导出入口类（浏览器全局） |
| 同上 | `preloadGameRes()` | `pl.triggerEnterGame("42320")` 预加载 |

加载顺序：`new HangzhouMahjongGameData()` → `new HangzhouMahjongController(gamedata)` → 挂 `GameInstController` → `MahDefine.setFguiPacket("game_mah")` → `initUI()`。

### 3.3 控制器层

| 文件 | 类 / 符号 | 职责 |
|---|---|---|
| `base_mahjong/control/BaseMahController.ts` | `BaseMahController implements BaseGameController` | 协议注册 / 分发、发包、重连入口、复盘、玩家事件、总结算 |
| `script/control/HangzhouMahjongController.ts` | `HangzhouMahjongController extends BaseMahController` | 注册 11 个 HZMJ Cmd + 6 个重连 Cmd；`sendDouble`；回放合并；3 秒小结算；总结算组装 |
| `script/control/HangzhouMahjongRecoverController.ts` | `HangzhouMahjongRecoverController implements IRecoverFupanScene` | 回放场景静态恢复（桌面 / 骰子 / 庄 / 财神 / 牌墙 / 权限 / 手牌 / 出牌限制 / 河牌 / 分数 / 结算） |
| `script/control/HangzhouMahjongSoundController.ts` | `HangzhouMahjongSoundController`（`@gf.bean`） | BGM、动作音、特效音 |

控制器**不负责**：数据存储（GameData）、View 渲染（事件驱动）。

### 3.4 命令层

| 目录 | 内容 |
|---|---|
| `base_mahjong/protocol/BaseMahCmdBase.ts` | 抽象基类：`xyid` / `states` / `dealXY` / `decodeData` / `dealData` / `dispatch` |
| `base_mahjong/protocol/gameCmd/` | 26 个基座 Cmd（`BaseMah01StartGameCmd` … `BaseMah99EndGameCmd`），`initBaseXYListen` 注册 |
| `script/protocol/gameCmd/` | 11 个杭麻 Cmd（`HangzhouMahjongTanUpdateCmd` 等），`initOtherXYListen` 注册 |
| `script/protocol/recoverCmd/` | 6 个重连 Cmd（`HangzhouMahjongMsgRelinkOn*Cmd`），`initRecoverListen` 注册 |

注册入口：`HangzhouMahjongController.initOtherXYListen()` / `initRecoverListen()`；基类构造器按 `initBaseXYListen → initOtherXYListen → initRecoverListen` 调用。

### 3.5 数据层

| 文件 | 类 | 职责 |
|---|---|---|
| `base_mahjong/data/BaseMahGameData.ts` | `BaseMahGameData` | 手牌 / 牌墙 / 权限 / 听牌 / 财神 / 出牌限制 / 胡牌基座数据；`sortHand`、`addCombo`、`resetWall`、`takeWalls`、`calcAllMahCount`、`calcCanTingInfo`、`calcTingInfo` |
| `script/data/HangzhouMahjongGameData.ts` | `HangzhouMahjongGameData extends BaseMahGameData` | 局数据、摊 / 承包、飘、加倍、洗牌、虚拟分、机器人干预、跟庄、结算明细；重写 `init` / `calcCanTingInfo` / `calcTingInfo` / `calcAllMahCount` |

字段全表见 [../data/fw-data-model.md](../data/fw-data-model.md)。

### 3.6 视图层

| 文件 | 类 | 职责 |
|---|---|---|
| `script/layer/HangzhouMahjongMahBackView.ts` | `HangzhouMahjongMahBackView` | 背景、房间名、底分 |
| `script/layer/HangzhouMahjongMah2DView.ts` | `HangzhouMahjongMah2DView` | 四座手牌 / 河牌 / 副露 / 胡牌、牌桌中心、骰子、方位盘 |
| `script/layer/HangzhouMahjongMahMainView.ts` | `HangzhouMahjongMahMainView` | 操作条、吃碰杠胡过、多选、听牌入口、放大牌、财神 / 牌数 |
| `script/layer/HangzhouMahjongMahPlayerView.ts` | `HangzhouMahjongMahPlayerView` | 头像、庄标、准备、权限光、洗牌预约、聊天、换座 |
| `script/layer/HangzhouMahjongMahAniView.ts` | `HangzhouMahjongMahTipAniView`（文件名为 `HangzhouMahjongMahAniView.ts`） | 开局、碰杠、胡、点炮、分数、洗牌、三摊、飘、匹配提示 |
| `script/layer/HangzhouMahjongMahTingPaiView.ts` | `HangzhouMahjongMahTingPaiView` | 听牌列表、爆头、封顶、余牌 |
| `script/layer/HangzhouMahjongMahSpecfView.ts` | `HangzhouMahjongMahSpecfView` | 做牌：做手牌 / 抓牌 / 删墙 |
| `script/layer/HangzhouMahjongMahTestView.ts` | `HangzhouMahjongMahTestView` | GM / 测试面板（T） |
| `script/layer/HangzhouMahjongMahResultView.ts` | `HangzhouMahjongMahResultView extends BoxRoomMahResultNewViewBase` | 小结算壳；挂 Mid / Left |
| `script/layer/comp/HangzhouMahjongMahResultMidInfoComp.ts` | `HangzhouMahjongMahResultMidInfoComp` | 结算玩家行 / 亮牌 / 副露 / 胡型 / 流水 |
| `script/layer/comp/HangzhouMahjongMahResultLeftInfoComp.ts` | `HangzhouMahjongMahResultLeftInfoComp` | 结算左下财神 |
| `script/layer/comp/HangzhouMahjongPlayerHandCards.ts` | `HangzhouMahjongPlayerHandCards extends TouchHandCardsBase_Box` | 自己手牌控件 |

### 3.7 配置层

| 文件 | 内容 |
|---|---|
| `script/config/HangzhouMahjongGameDefine.ts` | `GameID=42320`、`ResBundle="42320"`、`PlayKey="HangzhouMahjong"`、状态枚举、番型表、事件、通知 flag、界面名、包名、UI 事件、方位盘映射 |
| `script/config/HangzhouMahjongGameSoundConfig.ts` | 方言、动作 key、牌值 key、音效路径、配置表 |

### 3.8 协议层

| 文件 | 内容 |
|---|---|
| `base_mahjong/protocol/lml_protocol.ts` | 框架协议枚举 `LML_XYID` + 消息体 |
| `script/protocol/hzmj_protocol.ts` | 杭麻协议 `HZMJ_XYID` + 消息体（生成物） |
| `script/protocol/common_protocol.ts` | 公共重连 / 结算消息（当前未注册） |
| `script/protocol/gameCmd/`、`recoverCmd/` | Cmd 实现 |

### 3.9 外部依赖

| 模块 | 解析位置 | 用途 |
|---|---|---|
| `gamePlatformModule` | `assets/biz_modules/gamePlatformModule/index.ts` | re-export `gameBaseModule` + `mahModule` |
| `gameBaseModule` | `assets/biz_modules/gameBaseModule/index.ts` | `BaseGameController`、`GameInstController`、层序、`SELF_LOCAL_SEAT`、`CommonGameData` |
| `mahModule` | `assets/biz_modules/mahModule/index.ts` | `MahDefine`、`CardState`、`Mah2D*_Box`、`TouchHandCardsBase_Box` |
| `kiwi` | `assets/node_modules/kiwi/index.ts` | `gf`、`@FguiView`、`FguiCompBind`、`@gf.listen`、`pfbm` |
| `roomModule` | `assets/node_modules/roomModule/index.ts` | `RoomData`、`RoomPlayerData`、`RoomPlayerDataManager` |
| `protocolLogicModule` | `assets/node_modules/protocolLogicModule/index.ts` | `BoxLobbyProtocol`、`box_logic_cli` |
| `common_game/*` | `assets/common_game/*` | `TableData`、`BoxRoomData`、`tableController`、`FupanNewController`、`BoxRoomMahResultNewViewBase` |

> `assets/10001` 没有被 42320 import；它只是模板来源。不要把 10001 的类当成 42320 运行时父类。

## 4. 落点与步骤

| 需求 | 落点 | 判定 |
|---|---|---|
| 新 S→C 协议 | `script/protocol/gameCmd/HangzhouMahjongXxxCmd.ts` + `HangzhouMahjongController.initOtherXYListen` | 继承 `BaseMahCmdBase`，`addXYCmd` |
| 新重连场景 | `script/protocol/recoverCmd/HangzhouMahjongMsgRelinkOnXxxCmd.ts` + `initRecoverListen` | `states` 用 `HangzhouMahjongMahGameState` |
| 新局内字段 | `script/data/HangzhouMahjongGameData.ts` + `init()` | 业务字段不进 `BaseMahGameData` |
| 新手牌 / 副露行为 | `BaseMahGameData`（基座）或 `HangzhouMahjongPlayerHandCards`（表现） | 规则在数据层，表现在手牌控件 |
| 新 View | `script/layer/HangzhouMahjongMahXxxView.ts` | `@FguiView` + `gf.mvc.UIController` |
| 新子组件 | `script/layer/comp/` | `FguiCompBind` 挂载 |
| 新常量 / 状态 | `script/config/HangzhouMahjongGameDefine.ts` | 该文件没有同名类；事件写 `HangzhouMahjongGameEvent`。入口类名以 `Game42320.ts` 的 `export class` 为准 |
| 新协议号 | `hzmj_protocol.ts`（生成）+ `HZMJ_XYID` | 不手改生成物 |
| 新番型名称 | `HuFanId2String` | 只展示，不换算 |
| 新音效 | `HangzhouMahjongGameSoundConfig` + `HangzhouMahjongSoundController` | 不散落硬编码 |

## 5. 真相源

- `assets/42320/script/Game42320.ts`
- `assets/42320/script/control/**`
- `assets/42320/script/data/**`
- `assets/42320/script/layer/**`
- `assets/42320/script/config/**`
- `assets/42320/script/protocol/**`
- `assets/42320/base_mahjong/**`
- `assets/biz_modules/mahModule/`、`assets/biz_modules/gameBaseModule/`、`assets/common_game/`
