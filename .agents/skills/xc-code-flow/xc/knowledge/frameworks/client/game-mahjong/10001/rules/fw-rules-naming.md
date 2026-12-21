<!--
@xc.asset id: fw-rules-naming
@layer: meta
@stage: -
@profile: game-mahjong
@purpose: client naming conventions
@consumers: design-detail-skill, task-skill, code-implement-skill
-->

# 客户端命名口径（通用麻将）

> 约束客户端常用命名，避免不同玩法各自发明名字。
> `{PlayKey}` = 玩法 key 首字母大写（PascalCase）；麻将局内公共层前缀 = `BaseMah`。
> FGUI 包/元件、协议名、事件名、数据字段的**完整事实**分别在 `fgui/`、`step/fw-step-protocol.md`、`step/fw-step-event.md`、`data/` 分册，本文件只讲命名规则本身。

## 1. 玩法目录与类名

- 玩法key：小驼峰，= module 名（如 `xueZhanMahjong`）；类名派生 `{PlayKey}`（如 `XueZhan`）
- 目录：以真实工程 `xcodeDev/game/client` 约定为准；玩法根 `assets/<gameId>/`，`gameId` = 数字
- **目录已存在，无需新建**——只需在对应目录下新增 `.ts` 文件

| 层 | 玩法专属命名 | 公共层命名 |
| --- | --- | --- |
| 入口 Module | `{PlayKey}View`，`@gf.module({name:"Game{PlayKey}"})` | 品类入口 `common_game/Game.ts` |
| 主控制器 | `{PlayKey}Controller extends BaseMahController` | `BaseMahController`（`base_mahjong/control/`） |
| 数据模型 | `{PlayKey}GameData extends BaseMahGameData` | `BaseMahGameData`（`base_mahjong/data/`） |
| 控件控制器 | （复用公共，`@gf.bean()`） | `BaseMah2DViewController`（`base_mahjong/control/`，`@gf.bean()`） |
| 音效控制器 | `{PlayKey}SoundController extends gf.Bean`（`@gf.bean()`） | — |
| 视图 View | `{PlayKey}Mah{Xxx}View`（`@FguiView`，继承 `gf.mvc.UIController`） | — |
| 玩法控件 | `{PlayKey}PlayerHandCards extends TouchHandCardsBase_Box`（`import from "gamePlatformModule"`，定义在 `mahModule`） | `TouchHandCardsBase_Box` 等 |
| 配置常量 | `{PlayKey}GameDefine` / `{PlayKey}GameSoundConfig` | `BaseMahDefine`（`base_mahjong/config/`） |
| 状态枚举 | `{PlayKey}MahGameState` | — |
| 游戏 Cmd | `{PlayKey}GameCmd extends BaseMahCmdBase` | `BaseMahCmdBase`（`base_mahjong/protocol/`） |
| 重连 Cmd | `{PlayKey}MsgRelinkOn{Xxx}Cmd extends BaseMahCmdBase` | — |

## 2. 资源 bundle

- `ResBundle` = `gameId` 字符串（`XxxGameDefine.ts`: `GameID = 10001; ResBundle = "10001"`）
- 音效包名复用玩法 bundle：`GameSoundConfig.bundleName = ResBundle`
- 共享 UI 包 bundle：`"fgui_lobby"`（做牌/2D 牌控件）；公共音效路径 `"scmj_sound/..."`（跨玩法共享）

## 3. 牌桌组件 ID（建议稳定）

| 组件语义 | 建议 ID | 说明 |
| --- | --- | --- |
| 手牌区 | `KW_HandMah_i` | 本家手牌 |
| 出牌区 | `KW_OutNode.KW_Out_i` | 出牌展示 |
| 操作条 | `KW_Handler.KW_BTN_*` | 吃/碰/杠/胡/过/听 |
| 倒计时 | `KW_Clock_Ani` | 出牌/响应倒计时 |
| 做牌面板 | `KW_Mahs` / `KW_Mahs_Send` | 做牌可选/发送区（Mah2DCheat） |
| 结算弹窗 | `BoxRoomMahResultView` | 局末结算（公共复用） |

## 4. 命名规则速记

- **事件名**：`{事件组前缀}_{语义}`（如 `BaseMahGameEvent_ResetUI`），**不用** `ON_UPDATE_*` 前缀；集中定义在 `BaseMahDefine.ts` / `{PlayKey}GameDefine.ts`（完整清单见 `step/fw-step-event.md`）
- **协议枚举**：框架 `LML_XYID` / 重连 `COMMON_XYID` / 玩法私有 `SIMPLE_XYID`（段 1936~2136，见 `step/fw-step-protocol.md`）
- **局内 Cmd**：文件名 `BaseMah{NN}{语义}Cmd.ts`，类名不带 NN（`BaseMah{语义}Cmd`）
- **发包封装**：总控 `send{Action}`（`sendEndWait`/`sendPlay`/`sendCancel`/`sendHu`/`sendChow`/`sendPung`/`sendKong`/`sendTing`/`sendSpecfHand`/`sendSpecfTake`）
- **协议字段**：snake_case 转 camelCase 时保留每个词根。`recommended_mahs` → `recommendedMahs`，`is_timeout_submit` → `isTimeoutSubmit`。不要把 `recommended` 收成 `recommend`，不要丢掉 `Submit`
- **文件名不是类名**：`{PlayKey}GameDefine.ts` 没有名为 `{PlayKey}GameDefine` 的类，事件枚举写 `{PlayKey}GameEvent.Member`。入口文件 `Game<client_res_id>.ts` 的类名以 `export class` 为准

## 5. 禁止

- 禁止同一语义多套组件 ID
- 禁止用活动域命名（`act_` 前缀）命名牌桌组件
- 禁止玩法层本地终局裁决；结算/可操作集合以服务端为准
- 禁止把服务端 Step/Algorithm 类路径抄进客户端命名
- 禁止私造与 hld/proto 不一致的 cmd/XYID 名
