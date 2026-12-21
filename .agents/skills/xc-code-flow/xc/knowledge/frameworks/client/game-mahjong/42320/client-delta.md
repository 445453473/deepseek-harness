> 本文件是 `42320` 基座客户端代码内扩展内容的统一说明。
> 当前 `assets/42320` 代码同时包含杭州基座与其他玩法扩展；知识库不再为每个玩法单独建层。
> 下面的扩展能力、消息、View、缺口均按 42320 基座代码登记。

# 客户端扩展内容（42332，登记在 42320 基座）

> 本卡只放本游戏定制；公共规则在基线卡 `42320` / `10001` 与公共 skill。
> 3-design / 4-code 的 client skill 必须按「基线卡 + 本卡」顺序读取；本卡优先。

## 1. 身份与共享包

| 项 | 值 |
| --- | --- |
| `GameID` | `42332` |
| `ResBundle` | `42320` |
| `PlayKey` | `HangzhouMahjong` |
| `GameKey` | `xiaoshanmj` |
| `client_res_id` | `42320`（与 `baseline_game_id` 相同，共享包） |

- `GameID` 是共享包单例，必须从基线 `42320` 覆盖为 `42332`；覆盖标 `基座+新玩法`/`edit`，并注明杭州入口需按 `play_mode` 分支或确认不依赖 `GameID`。
- `ResBundle`/`PlayKey` 保持不变，客户端资产路径固定 `assets/42320`。

## 2. 协议

### 2.1 重连 Cmd 命名

- 重连 Cmd 统一 `{PlayKey}MsgRelinkOn{阶段}Cmd`，与基座同名族；共享包内由本玩法重连集合整体替代基线 6 条，基线 `Specf`/`Double` 两条不再存在。
- 13 个阶段：`GameIdle`/`Start`/`Zhuang`/`Chip`/`MixCard`/`BankerLevel`/`TakeFirst`/`Take`/`Action`/`Play`/`FollowBankerChip`/`HuChoose`/`Result`；对应消息 `MsgXsRelinkOn*`(2080–2092)。

### 2.2 `MsgXsConfig` 字段

只允许写以下字段（来自 `xiaoshanmj_protocol.MsgXsConfig`）：

`base_score`、`cai_shen_type`、`max_mult`、`follow_banker`、`first_banker_level_type`、`banker_continue_type`、`tuo_di`、`enable_banker_discard_hu`、`rob_kong`、`follow_banker_type`、`follow_pay_type`、`cai_min_two_fan`、`banker_mult_limit`。

`must_bao_tou_with_cai`、`enable_three_tan_bao`、`simple_mode`、`enable_double`、`guard_dealer` 属于 `MsgGameConfig`，**不得写进 `MsgXsConfig` Cmd**。

### 2.3 新玩法消息

- 局内：`MsgXsConfig`(1937)、`MsgXsFlow`(1938)、`MsgXsScoreNotify`(1939)、`MsgXsPlayInfo`(1940)。
- 重连：`MsgXsRelinkOn*`(2080–2092)，共 13 条；无字段，仅状态路由。
- 生成物使用全局 `protobuf`；项目通过 `dts/protobuf-global.d.ts` 提供 type-only 全局声明。禁止在 `*_protocol.ts` 写 `import * as protobuf from ".../protobufjs"`（Cocos 运行时报「不支持目录导入」）。

### 2.4 Controller 注册

- 基线局内 11 条**全部保留**。
- 基线重连 6 条中 `Specf`/`Double` 两条已由本玩法新重连集合替代，重连注册总数为 13 条，与 `HangzhouMahjongController.ts` 的 `initRecoverListen` 一致。
- 新增局内 4 条：`XsConfig`、`XsFlow`、`XsScoreNotify`、`XsPlayInfo`。
- 新增重连 13 条：`MsgRelinkOn*`（消息 `MsgXsRelinkOn*`）。

## 3. 番型

- 基线 `HuFanId2String` 覆盖 `2401–2420`。
- 本玩法新增 `2421–2438`（大对子/大吊车/清一色/天胡/地胡/乱风/正风/豪杠/豪杠开…豪飘杠），只追加，不改 `2401–2420`。
- hld_fan 的 `①` 只表示服务端番型复用，不代表客户端映射已存在。

## 4. GameData

新增字段：`xsConfig`、`xsFlow`、`xsScoreNotifies`、`roomLv`、`tax`、`xsIdleFlag`、`settleItems`、`followBankerCountItems`。

新增类型：`IXsFlow`、`IXsScoreNotify`、`ISettleItem`、`IFollowBankerCountItem`。

基线字段（`tanItems`、`followBankerChip`、`bankerLevelUp` 等）只引用，不重写。

## 5. View

新增/扩展：

- `HangzhouMahjongMahTipAniView.onResultHuHuSkin`：番型大字 skin。
- `HangzhouMahjongMahTipAniView.onBankerLevelUpAni`：加庄动效。
- `HangzhouMahjongMahTipAniView.onFollowBankerChip`：跟庄动效。
- `HangzhouMahjongMahResultMidInfoComp.onResultHuResultTag`：小结算跟庄/牢数标签。
- `HangzhouMahjongMahResultView.onResultHuResultTag`：转发到 MidInfoComp，必须单独计入 action plan。
- `HangzhouMahjongMahPlayerView.onJuData`：扩展庄标/牢数分支。
- `HangzhouMahjongMahCardDownView`：出牌落桌/胡牌底布层（`@FguiView` CardDown 包），`onPlayOutDown` 消费 `HangzhouMahjongMahUIEvent.PlayOutDown`；由基座同步 `321916955` 引入，42332 需求未单列。
- 基线 `HangzhouMahjongMah2DView.onBasePlayLmts` 与 `onFollowBankerChip` 保留。

## 6. 缺口

- 创房面板、背景游戏类型切换：无局内原子，不落 §1。
- 拖底 200 文本、跟庄重掷骰子、小结算番型文字、大结算拖底实赔：无 FGUI 交付，列缺口。

## 7. 其他符号

- `HangzhouMahjongMahCardDownView`：出牌动画/胡牌底布层，共享包既有 View；42332 复用，不改组件名。
- `IHangzhouTotalSpec`：大结算前的按座统计（胡/爆头/财飘/财神次数），只在 `HangzhouMahjongController` 内使用。
- `HuType`：`base_mahjong/config/BaseMahDefine.ts` 的胡牌类型枚举（自摸/点炮/抢杠），服务端 `MsgResultHu.hu_items.hu_type` 的映射来源。
- `SettleItem`（`common_protocol` 结算分项）与 `IFollowBankerCountItem`（`HangzhouMahjongGameData` 跟庄首出次数）：随 `MsgResultHu` 下发后映射。
