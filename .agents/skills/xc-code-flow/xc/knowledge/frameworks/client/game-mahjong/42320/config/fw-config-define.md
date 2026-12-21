<!--
@xc.asset id: fw-config-define
@layer: fw
@stage: 3-design,4-code
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/config/fw-config-define.md
@delta: override
@source: assets/42320/script/config/HangzhouMahjongGameDefine.ts, assets/42320/script/config/HangzhouMahjongGameSoundConfig.ts
@purpose: 杭州麻将客户端常量：GameID/ResBundle、状态枚举、番型、事件、界面/包名与映射
@consumers: client 3-design/4-code
-->

# 客户端玩法常量（HangzhouMahjongGameDefine）

> 落点：`script/config/HangzhouMahjongGameDefine.ts`；音效配置在 `HangzhouMahjongGameSoundConfig.ts`。
> 当前 42320 同时使用 `GameID` 与 `ResBundle`；`PlayKey = "HangzhouMahjong"`。

## 1. 必须包含

| 内容 | 当前值 / 形式 |
|---|---|
| `export const GameID` | `42320` |
| `export const ResBundle` | `"42320"`（必须等于 `GameID` 字符串） |
| `export const PlayKey` | `"HangzhouMahjong"`（命名口径；当前类名已固定为 `HangzhouMahjong*`） |
| `export enum HangzhouMahjongMahGameState` | 标准 25 项 + 5 个扩展，见 §3 |
| `export const HuFanId2String` | `{ [fanId: number]: "番名" }`，2401–2420，见 §4.1 |
| 玩法事件 | `HangzhouMahjongGameEvent`，见 §2 |
| 界面名 / 包名 | `HangzhouMahjongMahViewName` / `HangzhouMahjongViewPackage`，见 §4.3/§4.4 |
| UI 指令 | `HangzhouMahjongMahUIEvent`，见 §2.3 |
| 座位 / 方位映射 | `SC_PLAYER_LOCAL_SEAT_MAP3`，见 §4.6 |

规则：`GameID` 必须真实；`ResBundle` 与 `GameID` 对齐；业务枚举不进 `.proto`；牌值 / 花色引用 `MahDefine`。

## 2. Event 事件定义

### 2.1 HangzhouMahjongGameEvent（16）

| 成员 | 值 | 语义 |
|---|---|---|
| `HangzhouMahjongJuData` | `HangzhouMahjongJuData` | 定庄后全桌广播局数据 |
| `HangzhouMahjongTanUpdate` | `HangzhouMahjongTanUpdate` | 记摊 / 三摊承包增量 |
| `HangzhouMahjongPiao` | `HangzhouMahjongPiao` | 打出财神后开飘窗并累计 |
| `HangzhouMahjongGameConfig` | `HangzhouMahjongGameConfig` | 玩法配置 |
| `HangzhouMahjongResultHu` | `HangzhouMahjongResultHu` | 小结算胡牌 / 流局明细 |
| `HangzhouMahjongDoubleUpdate` | `HangzhouMahjongDoubleUpdate` | 加倍阶段状态 |
| `HangzhouMahjongMixCard` | `HangzhouMahjongMixCard` | 洗牌命中座位 |
| `HangzhouMahjongVsPlayerInfo` | `HangzhouMahjongVsPlayerInfo` | 金币场虚拟分 |
| `HangzhouMahjongRobotGanYuConfig` | `HangzhouMahjongRobotGanYuConfig` | 机器人干预配置 |
| `HangzhouMahjongFollowBankerChip` | `HangzhouMahjongFollowBankerChip` | 跟庄重丢骰子 |
| `HangzhouMahjongRelinkOnStart` | `HangzhouMahjongRelinkOnStart` | 开局重连 |
| `HangzhouMahjongRelinkOnAction` | `HangzhouMahjongRelinkOnAction` | 行牌重连 |
| `HangzhouMahjongRelinkOnResult` | `HangzhouMahjongRelinkOnResult` | 结算重连 |
| `HangzhouMahjongRelinkOnSpecf` | `HangzhouMahjongRelinkOnSpecf` | 做牌重连 |
| `HangzhouMahjongRelinkOnDouble` | `HangzhouMahjongRelinkOnDouble` | 加倍重连 |
| `HangzhouMahjongRelinkOnMixCard` | `HangzhouMahjongRelinkOnMixCard` | 洗牌重连 |

> 值 = 键名，不带前缀；不要写成 `HangzhouMahjongGameEvent_*`。

### 2.2 BaseMah 事件

`BaseMahGameEvent`（34）/ `BaseMahGameActEvent`（4）/ `BaseMahGameGPEvent`（7）定义在 `base_mahjong/config/BaseMahDefine.ts`；全表见 [../step/fw-step-event.md](../step/fw-step-event.md)。

### 2.3 HangzhouMahjongMahUIEvent（54）

值统一 `HZMJ_<key>`；用于 View 间通信，不是协议事件。分组：

- 牌桌 / 手牌：`deskSetMahsUp`、`deskPutDownMahAll`、`deskRemoveMahs`、`deskAddMahs`、`deskSetTakeMah`、`deskRelinkSetTakeMah`、`deskSetPlayMah`、`deskRelinkSetArrowPos`、`deskChangeOutMah`、`deskResetCombo`、`deskSetComboBuGang`、`deskRemoveOutLastMah`、`deskSetHandCard`、`deskPlayHuEnd`、`deskSetOutCard`、`deskSetHuMah`、`deskShowSpecialMah`
- 主界面：`mainSetPutCardUi`、`mainHidePutCardUi`、`mainSetTakeMah`、`mainMarkTakeMahEffect`、`mainSetPlayMah`、`mainAddMahs`、`mainSetHandCard`、`mainShowSpecialMah`
- 玩家 / 听牌：`playerUpdateInfo`、`playerUpdateSelfHead`、`tingRefresh`、`tipPlayHuLight`、`onShowPlayer`、`onShowPlayerAni`、`onHidePlayer`、`onShowZhuang`、`onHideZhuang`、`onShowPowerAni`、`onShowSelfPlayer`、`clearAllActionSign`、`onUpdateScore`、`setClock`、`setClockHide`
- 桌面 / 动作 / 结算：`onShowDeskCentLight`、`onSetComboComp`、`onSetHu`、`onPlayHuLight`、`onSendEndWaitDelay`、`onShowDice`、`onHideDice`、`onShowCouPaiAni`、`onShowTingPaiAni`、`onCheckShowTingPaiAni`、`onUpdateWallNum`、`onUpdateJoker`、`onShowTextTips`、`onShowTextTimeTips`

## 3. HangzhouMahjongMahGameState 完整枚举

标准 25 项数值固定；26 起为扩展，禁止重排。

```ts
NONE=1, START=2, BANKER=3, CHIP=4, SPECF=5, JOKER=6, TAKE_FIRST=7,
REPLACE_AFTER_TAKE_FIRST=8, REPLACE_FLOWER=9, ACTION=10, BANKER_TAKE=11,
NEXT_TAKE=12, SELF_TAKE=13, SUB_WAIT=14, SUB_CHOW=15, SUB_PUNG=16,
SUB_M_KONG=17, SUB_C_KONG=18, SUB_T_KONG=19, SUB_HU=20, SUB_PLAY=21,
HU_CHOOSE=22, RESULT=23, END=24, COUNT=25,
DOUBLE=26, MIX_CARD=27, FIRST_WAIT=28, FOLLOW_BANKER_CHIP=29, T_KONG_TALLY=30
```

| 扩展项 | 服务端状态 | 客户端处理器 |
|---|---|---|
| `DOUBLE=26` | `kGameExStateDouble` | 1404 |
| `MIX_CARD=27` | `kGameExStateMixCard` | 1408 |
| `FIRST_WAIT=28` | `kGameExStateFirstWait` | 无独立 Cmd |
| `FOLLOW_BANKER_CHIP=29` | `kGameExStateFollowBankerChip` | 无独立 Cmd |
| `T_KONG_TALLY=30` | 补杠收账 | 无独立 Cmd |

> 本玩法不进入 `REPLACE_AFTER_TAKE_FIRST` / `REPLACE_FLOWER` / `HU_CHOOSE`（无一炮多响）。重连只注册 2/5/10/23/26/27 六个状态。

## 4. 其他常量与映射

### 4.1 番型表（2401–2420）

| ID | 名称 | ID | 名称 |
|---:|---|---:|---|
| 2401 | 平胡 | 2411 | 豪华七对 |
| 2402 | 爆头 | 2412 | 双豪华七对 |
| 2403 | 财飘 | 2413 | 三豪华七对 |
| 2404 | 双财飘 | 2414 | 清七对 |
| 2405 | 三财飘 | 2415 | 豪华清七对 |
| 2406 | 杠上开花 | 2416 | 双豪华清七对 |
| 2407 | 二连杠 | 2417 | 三豪华清七对 |
| 2408 | 三连杠 | 2418 | 十风 |
| 2409 | 四连杠 | 2419 | 杠飘 |
| 2410 | 七对 | 2420 | 飘杠 |

> 当前客户端只支持 2401–2420；不要使用 2421–2428 或萧山专属番。

### 4.2 牢庄档位

`bankerMarkPage(level)`：`level >= 3 → 3`，`level === 2 → 2`，其余 `→ 1`；对应 `PlayerPanel.C_Bank` 的 1 平庄 / 2 庄×2 / 3 庄×3。

### 4.3 界面名（HangzhouMahjongMahViewName）

| key | 值 |
|---|---|
| `Mah2D` | `HangzhouMahjongMah2DView` |
| `Main` | `HangzhouMahjongMahMainView` |
| `Player` | `HangzhouMahjongMahPlayerView` |
| `TipAni` | `HangzhouMahjongMahTipAniView` |
| `TingPai` | `HangzhouMahjongMahTingPaiView` |
| `Specf` | `HangzhouMahjongMahSpecfView` |
| `Test` | `HangzhouMahjongMahTestView` |
| `Back` | `HangzhouMahjongMahBackView` |
| `Result` | `HangzhouMahjongMahResultView` |
| `ResultMid` | `HangzhouMahjongMahResultMidInfoComp` |
| `ResultLeft` | `HangzhouMahjongMahResultLeftInfoComp` |

### 4.4 资源包（HangzhouMahjongViewPackage）

| key | 包名 |
|---|---|
| `Back` | `hangzhoumahjong_mah_back` |
| `Common` | `hangzhoumahjong_mah_common` |
| `Main` | `hangzhoumahjong_mah_main` |
| `Player` | `hangzhoumahjong_mah_player` |
| `TipAni` | `hangzhoumahjong_mah_tipAni` |
| `TingPai` | `hangzhoumahjong_mah_tingPai` |
| `Specf` | `hangzhoumahjong_mah_specf` |
| `Test` | `hangzhoumahjong_mah_test` |
| `Result` | `hangzhoumahjong_mah_result` |

> 2D 牌桌复用 `fgui_lobby/game_mah`；结算壳复用公共 `box_room_mah_result_new`。

### 4.5 NotifyInfoFlagEx（813 扩展）

| 值 | 成员 | 语义 |
|---:|---|---|
| 6 | `NIF_EX_NONE` | 扩展段起点，不下发 |
| 7 | `NIF_EX_FOLLOW_BANKER_SUCCESS` | 跟庄成功 |
| 8 | `NIF_EX_GUARD_DEALER` | 守庄生效 |
| 9 | `NIF_EX_CHOW_FORBID_NO_PLAY` | 可吃但吃后无牌可打 |
| 10 | `NIF_EX_MUST_BAO_TOU_WITH_CAI` | 有财必拷响 |
| 11 | `NIF_EX_ONLY_PUNG_NO_CHOW` | 只碰不吃 |
| 12 | `NIF_EX_CANCEL_PASS` | 过牌广播（TipAni 不展示） |
| 13 | `NIF_EX_CAI_MIN_TWO_FAN` | 有财神 2 番起胡 |

### 4.6 方位盘映射

`SC_PLAYER_LOCAL_SEAT_MAP3[人数][东风位][本地座位] → desk_light_*`；2 人 `east/south`，3 人 `east/south/west`，4 人 `east/south/west/north`。用于 `HangzhouMahjongMah2DView` 的 `KW_DeskCent.KW_Light_i`。

### 4.7 身份

| 常量 | 值 | 说明 |
|---|---:|---|
| `GameID` | 42320 | 杭州麻将客户端 bundle |
| `ResBundle` | `"42320"` | FGUI / 音效 bundle |
| `PlayKey` | `"HangzhouMahjong"` | 命名口径（当前类名固定） |

> 服务端 `game_id` 可为变体（当前 42332 萧山），客户端资源取 `client_res_id=42320`；不要用 `game_id` 覆盖 `GameID`。

## 5. 落点与步骤

1. **新增游戏级常量 / 枚举**：加到 `HangzhouMahjongGameDefine.ts`，保持命名与值风格。
2. **影响结算展示**：同步 `HuFanId2String` / `NotifyInfoFlagEx` 的消费点。
3. **影响座位 / 人数**：同步 `SC_PLAYER_LOCAL_SEAT_MAP3` 与 2D / Player 的 `initWithPlayCnt`。
4. **影响按钮**：同步 `Handler.xml` 的 `C_BtnState` 页与 MainView 的显隐。
5. **影响界面**：同步 `HangzhouMahjongMahViewName` / `HangzhouMahjongViewPackage` + `@FguiView` + 加载列表。
6. **新增事件**：加 `HangzhouMahjongGameEvent` / `HangzhouMahjongMahUIEvent`，并补派发 / 监听。

## 6. 真相源

- `assets/42320/script/config/HangzhouMahjongGameDefine.ts`
- `assets/42320/script/config/HangzhouMahjongGameSoundConfig.ts`
- `assets/42320/script/layer/HangzhouMahjongMah2DView.ts`（方位盘）
- `fgui_game/fgui_game_42320/assets/**`（控制器页值）
