<!--
@xc.asset id: fw-client-guide
@layer: knowledge
@stage: -
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../10001/fw-client-guide.md
@delta: override
@source: assets/42320/**
@purpose: 杭州麻将客户端能力指南：能力域、代码落点、改动 playbook、约束与验证
@consumers: client 1-spec/2-arch/3-design/4-code/5-test
-->

# 客户端能力指南（杭州麻将 42320）

> 本卡描述**当前工作副本** `assets/42320` 的能力与落点。
> 客户端是 `base_mahjong` 局内基座 + `HangzhouMahjong*` 玩法层；协议、分数、番型、胡牌结果以服务端下发为准。
> 功能细节以各入口卡为准；本卡只负责“需求 → 能力域 → 文件 → 顺序 → 验证”。

## 0. 继承关系

- Base 来源：`../10001/fw-client-guide.md`（通用规则与模板结构）
- Delta：`override`
- 阅读方式：本卡自包含；10001 只用于对照通用约定，不作为 42320 运行时父类说明。
- 当前实现以 `assets/42320` 为准；`assets/10001` 的 `base_mahjong` 是模板来源，42320 已复制并分叉。

## 1. 怎么用这份指南

### 1.1 五步法

1. **归类**：用 §4.1 把需求归到 F01–F15；跨域时只选一个主域。
2. **读卡**：先读主域的入口卡，再按 §1.2 补数据 / 协议 / View 卡；不要先全量扫源码。
3. **定真相源**：按「服务端协议 → `HangzhouMahjongGameData` / `BaseMahGameData` → Cmd / 事件 → View / FGUI」确认数据来源。
4. **找落点**：用 §1.3 和 §3 的 playbook 落到具体文件 / 符号；新增前先搜同名 / 近义实现。
5. **改 + 验**：按「数据 → Cmd / Event → View → FGUI」顺序改；按 §5.2 验证。

### 1.2 按改动类型读卡

| 你要改什么 | 先读 | 再读 | 不要先读 |
|---|---|---|---|
| 先判断能力域 | [客户端类地图](step/fw-step-class-map.md) | 对应能力卡 | 全量源码 |
| 数据 / 排序 / 灰化 / 计数 | [data/fw-data-model.md](data/fw-data-model.md) | `BaseMahGameData` / `HangzhouMahjongGameData` | View |
| 协议 / Cmd / 重连 | [step/fw-step-protocol.md](step/fw-step-protocol.md) + [rules/fw-rules-cmd.md](rules/fw-rules-cmd.md) | `BaseMahController` / `HangzhouMahjongController` / `BaseMahCmdBase` | FGUI |
| 事件 / View 刷新 | [step/fw-step-event.md](step/fw-step-event.md) | 目标 View 的 `@gf.listen` | 全量 UI 代码 |
| View / 按钮 / 弹层 | [step/fw-step-view.md](step/fw-step-view.md) + [rules/fw-rules-view-bind.md](rules/fw-rules-view-bind.md) | 目标 View + FGUI 包 | 全量 UI 代码 |
| FGUI 包 / 元件 | [fgui/fw-fgui-guide.md](fgui/fw-fgui-guide.md) | `fgui_game/fgui_game_42320` + `fgui_uideclare` | 手改生成物 |
| 结算 | [settlement/fw-settlement-guide.md](settlement/fw-settlement-guide.md) | `HangzhouMahjongResultHuCmd` / `HangzhouMahjongMahResultView` | `ResultCmd`（不存在） |
| 配置 / 番型 / 音效 | [config/fw-config-define.md](config/fw-config-define.md) + [config/fw-config-sound.md](config/fw-config-sound.md) | `HangzhouMahjongGameDefine` / `HangzhouMahjongGameSoundConfig` | 业务 View |
| 新增玩法 / 变体 | [rules/fw-rules-new-game.md](rules/fw-rules-new-game.md) | `Game42320.ts` + `HangzhouMahjongGameDefine` | 复制整套 42320 |

### 1.3 影响面清单

| 面 | 要检查什么 | 常见漏改 |
|---|---|---|
| 协议 | `hzmj_protocol.ts` / `lml_protocol.ts`、`HZMJ_XYID`、Cmd 注册 | 只改消息类型，不加 Cmd / 不注册 |
| 数据 | `BaseMahGameData` 继承字段、`HangzhouMahjongGameData` 扩展字段、初始化 | 新字段没进 `init()` |
| Cmd / 事件 | `addXYCmd` / `addRecoverCmd`、`HangzhouMahjongGameEvent`、`HangzhouMahjongMahUIEvent` | 只 dispatch 不 listen，或静默模式误触发 UI |
| View | `@FguiView` 包、声明、生命周期、列表复用 | 动态列表重复 `addClick`、关闭未清理 |
| FGUI | 源工程 `fgui_game/fgui_game_42320`、发布产物、声明 | 只改 TS，没发布 / 没生成声明 |
| 重连 / 复盘 | 重连 1400–1408 + `states`；回放 `HangzhouMahjongRecoverController` | 只做正常流程，重连后状态丢失 |
| 结算 | `MsgResultHu(1286)`、`_buildResultPayload`、`IhangzhoumahjongMahResultViewData` | 结算字段未进 payload |
| 变体 | 42320 客户端被其它 game_id 复用（如 42332 萧山） | 把杭州专属逻辑无条件套到变体 |
| 验证 | 编译、ESLint、preview / live | 只编译，不实跑交互 |

### 1.4 什么时候停

- 需求涉及的符号在 KB 和源码都找不到：停止，不臆造字段 / 协议。
- KB 与代码不一致时：以当前 `assets/42320` 代码为准，随后更新卡片。
- 客户端与服务端协议不一致时：以服务端下发为准，调整客户端解码 / 展示；不反向改协议迁就 UI。
- 需要改非当前工作副本、冻结备份库或 `.scratch`：停止。

## 2. 基础标准（Base）

当前客户端结构对齐 10001 通用结构（`base_mahjong` 是 copy-in，不是运行时共享），差异用 `override` 表达：

| 主题 | 标准 |
|---|---|
| 入口 | `Game{gameId}.ts` → `{PlayKey}View extends gf.ModuleBase` |
| 控制器 | `{PlayKey}Controller extends BaseMahController` |
| 数据 | `{PlayKey}GameData extends BaseMahGameData` |
| Cmd | `{PlayKey}*Cmd extends BaseMahCmdBase`，`addXYCmd` 注册 |
| View | `{PlayKey}Mah{Role}View`，`@FguiView` + `gf.mvc.UIController` |
| 事件 | `BaseMahGameEvent` / `{PlayKey}GameEvent` / `{PlayKey}MahUIEvent` |
| 资源 | `ResBundle = "42320"`；FGUI 包 `hangzhoumahjong_mah_*` |

> 完整通用契约见 `../10001/` 对应卡；本库 §3 起只写 42320 的实际实现与差异。

## 3. 需求 → 改动 playbook

### 3.0 需求 → 能力 → 文件

先读 [客户端类地图](step/fw-step-class-map.md) §3 的路由表；每个需求至少确认：

1. **能力域**：F01–F15。
2. **层**：数据 / Cmd / 事件 / View / FGUI / 配置。
3. **真相源**：协议消息 → GameData → 事件 → View 的哪一段。
4. **落点**：具体文件与符号。
5. **验证**：§5.2 的场景矩阵。

常见路由：

| 需求 | 能力域 | 主要落点 |
|---|---|---|
| 操作区新增按钮 | F02 | `Handler.xml`、`HangzhouMahjongMahMainView` |
| 某些牌变灰 | F02 / F03 | `BaseMahPlayLmtsCmd`、`HangzhouMahjongMahMainView`、`HangzhouMahjongPlayerHandCards` |
| 手牌 / 副露排序 | F02 / F03 | `BaseMahGameData.sortRule`、`BaseMah04JokerCmd`、`HangzhouMahjongMahResultMidInfoComp` |
| 结算新增交互 | F09 | `HangzhouMahjongResultHuCmd`、`HangzhouMahjongMahResultView/Mid` |
| 新协议 / 重连 | F12 | `hzmj_protocol.ts`、`HangzhouMahjongController`、`recoverCmd/*` |
| 番型 / 音效 | F05 / F14 | `HuFanId2String`、`HangzhouMahjongGameSoundConfig` |

### 3.1 通用改造流程

1. **协议 / 配置**：先确认服务端字段与常量；新增 S→C 时先改 `hzmj_protocol.ts` 并生成类型。
2. **数据**：字段落到 `HangzhouMahjongGameData`（或基类已有字段），补 `init()`。
3. **Cmd / 事件**：`@RegisterCmd` 不适用；在 `HangzhouMahjongController.initOtherXYListen/initRecoverListen` 用 `addXYCmd/addRecoverCmd` 注册；Cmd 内写数据后 dispatch。
4. **View**：监听事件，只做展示 / 交互；不重算规则。
5. **FGUI**：源工程改元件 / 控制器，发布，确认声明更新。
6. **验证**：编译 + ESLint + 目标场景 live。

### 3.2 手牌 / 副露排序与财神（F02/F03）

**先读**：[data/fw-data-model.md](data/fw-data-model.md)、[config/fw-config-define.md](config/fw-config-define.md)。

**当前实现**

| 层 | 位置 | 现状 |
|---|---|---|
| 排序规则 | `BaseMah04JokerCmd.dealData` | 构造 `jokerValues`，并设置 `sortRule`：财神在前，其余按牌值升序 |
| 手牌排序 | `BaseMahGameData.sortHand` / `getHand` | 按 `sortRule` 排序；`mopais` 单独存放 |
| 手牌控件 | `HangzhouMahjongPlayerHandCards` | 触摸、出牌、摸牌、听牌箭头、禁打灰化 |
| 副露排序 | `HangzhouMahjongMahResultMidInfoComp._sortDisplayMahs` | 结算副露展示；杠组把财神挪到最前 |
| 结算手牌 | 同文件 `_renderHands` / `_sortHands` | 用 `gameData.sortRule` 排序 |

**改哪里**

1. **只改手牌顺序**：改 `BaseMah04JokerCmd` 的 `sortRule`，不要改 View。
2. **只改结算副露顺序**：改 `HangzhouMahjongMahResultMidInfoComp._sortDisplayMahs` / `_moveJokersToFront`。
3. **只改摸牌位**：`mopais` 与 `hands` 分离存放；改 `BaseMah06TakeCmd` / `BaseMah08PlayCmd` 时保持这一约定。
4. **新财神 / 新牌种**：先扩 `jokerValues` 语义，再同步 `sortRule`、染色和结算展示。

**约束**

- `jokerValues` 是 `value -> value` 集合映射，不是计数表；不要改成 `value -> count`。
- 财神判定的唯一来源是 `gameData.jokerValues`；`jokerPos` 只是翻牌位置。
- 不要用 `hands.length % 3 === 2` 判断摸牌位；用 `mopais[SELF_LOCAL_SEAT]`。
- `MsgJoker.open` 在 `BaseMah04JokerCmd` 中被当作牌墙位置使用；协议注释对该字段存在两种口径，改动时以服务端实际字段为准。

### 3.3 让某些牌变灰 / 不可点（F02）

**先读**：[data/fw-data-model.md](data/fw-data-model.md)、[rules/fw-rules-view-bind.md](rules/fw-rules-view-bind.md)。

**影响文件**：`BaseMah07PlayLmtsCmd.ts`（服务端限制）、`BaseMah07PowerCmd.ts`（权限）、`HangzhouMahjongMahMainView.ts`（本地灰化 / 可点）、`HangzhouMahjongPlayerHandCards.ts`（颜色 / 触摸）。

**两条路径，先选对**

| 路径 | 触发 | 数据 | View |
|---|---|---|---|
| 服务端禁打 | `MsgPlayLmts(795)` → `BaseMahPlayLmtsCmd` | `playLmtsValueMap` / `playLmtsDanFang` | `HangzhouMahjongMah2DView` 监听 `PlayLmts` → `HangzhouMahjongPlayerHandCards.applyPlayLmtsGray` |
| 本地权限灰化 | `MsgPower(779)` → `BaseMahPowerCmd` | `curPower` / `curPowerCombos*` | `HangzhouMahjongMahMainView.onPower` → `_setHandGrayExceptGroup` / `_clearHandGray` |

**当前灰化规则**

- 服务端 `hands`：只灰手牌，不灰摸牌位。
- 服务端 `dang_fang`：只灰摸牌位；`0` 表示不禁。
- 本地权限：只亮吃 / 碰 / 杠相关牌值，其余灰；有杠权限但杠的不是刚摸的牌（`_isGangOffMoCard`）时不清灰；有胡权限时整体清灰。
- `setGrayValues` 按牌值生效，同牌值多张会一起灰；只灰一张用 `touchable` 或按位 API。
- 灰化不等于不可点；必须同时处理 `touchable` / `canPlayMahCheck`。

**改哪里**

1. **服务端新增禁打规则**：扩 `MsgPlayLmts` → `BaseMahPlayLmtsCmd` → `HangzhouMahjongPlayerHandCards.applyPlayLmtsGray`。
2. **本地规则**：在 `HangzhouMahjongMahMainView` 计算可点集合，复用 `_setHandGrayExceptGroup`。
3. **只改颜色**：改 `HangzhouMahjongPlayerHandCards` 的颜色方法；不要在这里写规则。
4. **新牌种**：在颜色 / 灰化分支同步，避免被财神色覆盖。

**验证**：手牌禁打 / 单放禁打分别验证；吃碰杠多选；过牌恢复；财神颜色；重连后状态一致。

### 3.4 在操作区新增按钮（F02）

**先读**：[rules/fw-rules-view-bind.md](rules/fw-rules-view-bind.md)、[step/fw-step-view.md](step/fw-step-view.md)、[fgui/fw-fgui-guide.md](fgui/fw-fgui-guide.md)。

**影响文件**：`fgui_game/fgui_game_42320/assets/hangzhoumahjong_mah_main/component/Handler.xml`、发布产物与声明、`HangzhouMahjongMahMainView.ts`、`HangzhouMahjongGameDefine.ts`（只有新增 `BtnState` 页时改）、`HangzhouMahjongController.ts`（只有新增请求时改）。

**当前操作区**

| 项 | 位置 | 现状 |
|---|---|---|
| FGUI 根 | `hangzhoumahjong_mah_main/HangzhouMahjongMahMainView.xml` | `KW_Handler` |
| 控制器 | `Handler.xml` 的 `C_BtnState` | 页 `0 空白 / 1 碰杠胡 / 2 选择多杠` |
| 按钮 | `KW_BTN_Chi/Peng/Gang/Hu/Guo/Guo2/Cancel/Bao_Ting` | 除 `Cancel` 外均 `gearDisplay pages="1"`；`Cancel` 为 `pages="2,12"`（12 不存在） |
| 权限 | `HangzhouMahjongMahMainView.onPower` | 按 `curPower` 位算显隐 |
| 点击 | `onBtnChi/Peng/Gang/Hu/Guo/Guo2/Cancel/BaoTing` | 自动绑定；`onBtnGuo2` 同时命中回放 `KW_BTN_Guo_2` |
| 多选 | `KW_GangGrps` / `KW_GangGrpList` / 动态 `ChooseGang` | 吃多选与多杠共用容器 |
| 回放 | `KW_BTN_Chi_0..3` 等 | `setFupanPower` 只做显隐 |

**改哪里**

1. **先定来源**：服务端权限位 → 扩 `MahDefine.PowerType` + `MsgPower` 语义 + `onPower`；纯本地派生 → 从现有 `PowerData` 算。
2. **FGUI**：在 `Handler.xml` 的 `KW_Handler` 下加 `KW_BTN_Foo`，加入 `KW_BTN_PGs`，加 `gearDisplay pages="1"`；由 `layout="hz"` 重排。
3. **发布**：用 FairyGUI Editor 打开 `fgui_game/fgui_game_42320/Game42320.fairy` 发布 `hangzhoumahjong_mah_main`；确认产物与 `fgui_uideclare` 更新，不手改生成声明。
4. **View**：`onPower` 加显隐；写 `onBtnFoo()`；发包走 `HangzhouMahjongController` / `BaseMahController.sendXxx`。
5. **回放 / 多座位**：补 `KW_BTN_Foo_i` 显隐；需要点击时显式 `addClick`。
6. **清理**：`resetUI` / `onBtnGuo` / `closeOperate` 重置。

**约束**

- `C_BtnState` 的 `pages` 是 `pageId,name` 对；`gearDisplay pages="1"` 用 pageId，代码 `selectedIndex` 用页序号。不要混用。
- 有自动绑定 `onBtnFoo` 时不要再 `addClick`。
- 只改 TS 不加 FGUI 节点，按钮不会出现；只改 FGUI 不加方法，按钮可点但无逻辑。
- `KW_BTN_Qi_Fu_Gang` / `KW_BTN_Qi_Fu_Ting` 当前无点击处理，不要当可用入口。

**验证**：权限位组合、点击只发一次、回包收起、3/4 人、回放、不遮挡多选。

### 3.5 结算新增交互（F09）

**先读**：[settlement/fw-settlement-guide.md](settlement/fw-settlement-guide.md)、[fgui/fw-fgui-view-result.md](fgui/fw-fgui-view-result.md)。

**当前链路**

`MsgResultHu(1286)` → `HangzhouMahjongResultHuCmd`（写 GameData + 播胡牌动画 + dispatch `HangzhouMahjongResultHu`）→ `HangzhouMahjongMahMainView.onResultHu`（组装 `IhangzhoumahjongMahResultViewData`，`storeFupanResult`，`showResultAfterDelay`）→ 3 秒后 `HangzhouMahjongController.showResult` → `HangzhouMahjongMahResultView`（公共壳 + Mid/Left）。

**改哪里**

1. **公共壳按钮**（关闭 / 继续 / 分享 / 剩余牌 / 安全中心）：改公共 `box_room_mah_result_new` / `BoxRoomMahResultNewViewBase`；影响所有玩法，谨慎。
2. **杭州专属按钮 / 行内交互**：改 `hangzhoumahjong_mah_result` + `HangzhouMahjongMahResultMidInfoComp` / `LeftInfoComp`。
3. **只做数据展示**：扩 `IhangzhoumahjongMahResultViewData` + `_buildResultPayload`，不动壳。
4. **行内按钮防重复**：列表项复用，绑定前 `clearClick()`。
5. **新协议交互**：`HangzhouMahjongController.sendXxx` + Cmd 回包；View 只发起和展示。

**约束**

- 列表下标 ≠ 本地座位；逻辑一律用 `player.localSeat`。
- 亮牌优先 `hu_items`；未胡 / 流局用 `playerHands`（`player_hands`）。
- `hu_items[].hands` 在部分场景是 114 牌背占位；全 114 时不要摊牌。
- 基类 `@gf.listen` 不会自动在子类生效；必须同名转发（现有 5 个）。
- 小结算固定 3 秒；不要叠加长延迟。

### 3.6 其他常见需求速查

| 需求关键词 | 先读 | 主改文件 / 符号 | 不要做 |
|---|---|---|---|
| 新协议 / 新 Cmd | [step/fw-step-protocol.md](step/fw-step-protocol.md)、[rules/fw-rules-cmd.md](rules/fw-rules-cmd.md) | `hzmj_protocol.ts`、`HangzhouMahjongController`、`BaseMahCmdBase` | 只在 View 里读 body |
| 新 FGUI 包 / View | [fgui/fw-fgui-guide.md](fgui/fw-fgui-guide.md)、[step/fw-step-view.md](step/fw-step-view.md) | `HangzhouMahjongGameDefine`、`@FguiView`、`fgui_game_42320` | 手改生成声明 |
| 新配置 / 开关 | [config/fw-config-define.md](config/fw-config-define.md) | `HangzhouMahjongGameDefine` / `MsgGameConfig` | 只存不读、只读不存 |
| 音效 | [config/fw-config-sound.md](config/fw-config-sound.md) | `HangzhouMahjongGameSoundConfig` / `SoundController` | 在 View 里硬编码资源名 |
| 番型 / 分数 | [config/fw-config-define.md](config/fw-config-define.md)、[settlement/fw-settlement-guide.md](settlement/fw-settlement-guide.md) | `HuFanId2String`、`MsgResultHu.hu_items/fan_details` | 客户端重算番 / 分 |
| 重连 / 复盘 | [step/fw-step-protocol.md](step/fw-step-protocol.md) | `recoverCmd/*`（重连）、`HangzhouMahjongRecoverController`（回放） | 只做正常流程 |
| 听牌 | [data/fw-data-model.md](data/fw-data-model.md) | `curTingVaule`、`HangzhouMahjongMahTingPaiView` | 把 127/255 当普通牌值 |
| 财神 | [data/fw-data-model.md](data/fw-data-model.md) | `jokerValues`、`sortRule`、`HangzhouMahjongPlayerHandCards` | 把 `jokerValues` 当计数表 |
| 变体（如萧山） | [rules/fw-rules-spce-info-mapping.md](rules/fw-rules-spce-info-mapping.md) | 服务端 game_id / 下发字段；客户端统一走 42320 | 在客户端硬编码 42331/42332 分支 |

## 4. 当前实现地图（F01–F15）

### 4.1 功能总表

| 能力域 | 一句话范围 | 主入口卡 |
|---|---|---|
| F01 开局 / 发牌 / 牌墙 / 骰子 | 新局、牌墙、骰子、发牌、首摸、局数据 | [step/fw-step-protocol.md](step/fw-step-protocol.md) |
| F02 行牌主流程 | 权限、摸打吃碰杠胡过、禁打、通知、托管 | [rules/fw-rules-cmd.md](rules/fw-rules-cmd.md) |
| F03 财神 | 财神数据、排序、染色、计数、结算左下 | [data/fw-data-model.md](data/fw-data-model.md) |
| F04 听牌 / 查听 | 听牌数据、大 / 多 / 优 / 爆、封顶、箭头、面板 | [data/fw-data-model.md](data/fw-data-model.md) |
| F05 番型 / 胡牌表现 | 2401–2420、胡牌动画、流水、番名 | [config/fw-config-define.md](config/fw-config-define.md) |
| F06 三摊 / 承包 | `tanItems`、三摊字效、承包角标与流水 | [data/fw-data-model.md](data/fw-data-model.md) |
| F07 飘 / 加倍 | 飘次数、加倍状态、结算文案 | [data/fw-data-model.md](data/fw-data-model.md) |
| F08 庄 / 跟庄 / 升庄 / 洗牌 | 局数据、牢庄档位、跟庄骰、升庄、洗牌 | [data/fw-data-model.md](data/fw-data-model.md) |
| F09 结算 | 小结算 1286 → ResultView；总结算 | [settlement/fw-settlement-guide.md](settlement/fw-settlement-guide.md) |
| F10 场次与身份 | 好友房 / 匹配场 / 金币场、GameID、房规 | [config/fw-config-define.md](config/fw-config-define.md) |
| F11 变体 | 42320 客户端被其它 game_id 复用（如萧山） | [rules/fw-rules-spce-info-mapping.md](rules/fw-rules-spce-info-mapping.md) |
| F12 重连 / 回放 | 1400–1408 按 state 恢复；回放合并 / 播放 | [step/fw-step-protocol.md](step/fw-step-protocol.md) |
| F13 做牌 / GM / 测试 | 做牌数据 / 面板、Test 面板 | [step/fw-step-view.md](step/fw-step-view.md) |
| F14 配置 / 音效 / 埋点 / 提示 | 配置表、音效、通知文案 | [config/fw-config-define.md](config/fw-config-define.md) / [config/fw-config-sound.md](config/fw-config-sound.md) |
| F15 框架基础设施 | 入口、Controller、Cmd、事件、View、数据模型 | [step/fw-step-class-map.md](step/fw-step-class-map.md) |

### 4.2 能力明细

#### F01 开局 / 发牌 / 牌墙 / 骰子

- **入口**：`MLXY_START_GAME(769)` → `BaseMahStartGameCmd`；`MLXY_WALL_MAH(773)` → `BaseMahWallMahCmd`；`MLXY_THROW_CHIP(774)` → `BaseMahThrowChipCmd`；`MLXY_TAKE_FIRST(775)` → `BaseMahTakeFirstCmd`；`HZMJ_JU_DATA(1405)` → `HangzhouMahjongJuDataCmd`；`MLXY_END_GAME(770)` → `BaseMahEndGame`。
- **数据**：`maxWallNum`、`walls`、`wallLeftNum`、`dice`、`diceSeat`、`hands`、`mopais`；`HangzhouMahjongGameData.juCount/quanCount/firstZhuang/quanFeng/menFeng/lianZhuang/isKongTakeAsc/bankerLevel`。
- **View**：`HangzhouMahjongMahBackView`（房间信息）、`HangzhouMahjongMah2DView`（牌桌 / 骰子）、`HangzhouMahjongMahTipAniView`（开局动画）。
- **实现事实**：`BaseMahStartGameCmd` 把 `first_count - 1` 作为初始手牌数；`MsgJuData` 用 1405，不是 772；772 仍注册但只写 `zhuangSeat/dongFengSeat`。

#### F02 行牌主流程

- **入口**：`MLXY_POWER(779)`、`MLXY_TAKE(781)`、`MLXY_PLAY_S(783)`、`MLXY_CHOW_S(789)`、`MLXY_PUNG_S(791)`、`MLXY_KONG_S(793)`、`MLXY_PLAY_LMTS(795)`、`MLXY_NOTIFY_INFO(813)`；发包 `MLXY_PLAY_C(782)` / `MLXY_CANCEL(784)` / `MLXY_HU_C(785)` / `MLXY_CHOW_C(788)` / `MLXY_PUNG_C(790)` / `MLXY_KONG_C(792)`。
- **数据**：`curPower*`、`playLmts*`、`hands/mopais/outs/combos`、`lastOut`、`canTingVaule/curTingVaule`。
- **View**：`HangzhouMahjongMahMainView`（操作条 / 放大牌 / 听牌入口）、`HangzhouMahjongMah2DView`、`HangzhouMahjongPlayerHandCards`。
- **实现事实**：协议座位是服务端座位，数据多按本地座位；`BaseMahPlayCmd` 出牌后把摸牌并回手牌并删除打出牌；`BaseMahKongCmd` 自己杠后清空听牌。

#### F03 财神

- **入口**：`MLXY_JOKER(777)` → `BaseMahJokerCmd`；`MsgJoker{open_idx, wall_left, open, jokers, jokers_ex, instds}`。
- **数据**：`jokerPos`、`jokerValues`、`sortRule`、`walls`、`wallLeftNum`。
- **View**：`HangzhouMahjongMahMainView.KW_Comp_Joker`（财神牌面 + 剩余）、`HangzhouMahjongPlayerHandCards`（染红）、`HangzhouMahjongMahResultLeftInfoComp`（结算左下）。
- **实现事实**：`jokerValues` 是 value->value；`jokers_ex/instds` 客户端未消费；`open` 在代码中当牌墙位置使用，服务端字段以 proto 为准。

#### F04 听牌 / 查听

- **入口**：`MLXY_WAIT_INFOS(812)` → `BaseMahWaitInfoCmd`；`MsgWaitInfos` 由 `BaseMahWaitInfoCmd` 写 `canTingVaule` / `curTingVaule`。
- **数据**：`canTingVaule`、`curTingVaule`、`allMahCounter`；`TingMahInfos` / `TingType`。
- **View**：`HangzhouMahjongMahTingPaiView`（列表 / 爆头 / 封顶 / 余牌）、`HangzhouMahjongPlayerHandCards.showTingArrow`、`HangzhouMahjongMahMainView`（听牌按钮 / 自动胡）。
- **实现事实**：杭麻不下发报听权限；0/0x7f/114/0xff 是任意牌哨兵；爆头档 2402–2405；封顶按 `max_mult`。

#### F05 番型 / 胡牌表现

- **入口**：无独立协议；读 `MsgResultHu(1286)` 的 `hu_items[].fan_ids/fan_point`、`fan_details[]`。
- **数据**：`HuFanId2String`（2401–2420）；`huItems`、`fanDetails`。
- **View**：`HangzhouMahjongMahTipAniView`（胡 / 点炮 / 分数）、`HangzhouMahjongMahResultMidInfoComp`（番型流水）。
- **实现事实**：客户端不计算番 / 分；`HuFanId2String` 当前只有 2401–2420。

#### F06 三摊 / 承包

- **入口**：`HZMJ_TAN_UPDATE(1282)` → `HangzhouMahjongTanUpdateCmd`；`MsgResultHu.tan_items/bao_settles`；重连 `MsgRelinkOnAction.tan_items`。
- **数据**：`HangzhouMahjongGameData.tanItems`；`ITanItem`、`IBaoSettleItem`。
- **View**：`HangzhouMahjongMahTipAniView`（三摊字效）、`HangzhouMahjongMahResultMidInfoComp`（承包 / 反承包文案）。
- **实现事实**：1282 与 `COMMON_SETTLE=1282` 数值重叠；`HangzhouMahjongTanUpdateCmd` 在 `tan_count >= 3` 时播字效；`enableThreeTanBao` 控制承包文案。

#### F07 飘 / 加倍

- **入口**：`HZMJ_PIAO(1283)` → `HangzhouMahjongPiaoCmd`；`HZMJ_DOUBLE(1287)` C→S → `HangzhouMahjongController.sendDouble`；`HZMJ_DOUBLE_UPDATE(1288)` → `HangzhouMahjongDoubleUpdateCmd`；重连 1404（state 26）。
- **数据**：`piaoCounts`（服务端座位）、`doubleRemainSec`、`doubleIsEnd`、`doubleItems`。
- **View**：`HangzhouMahjongMah2DView`（加倍倒计时）、`HangzhouMahjongMahTipAniView`（飘字效）、`HangzhouMahjongMahResultMidInfoComp`（加倍文案）。
- **实现事实**：`piaoCounts` 存服务端座位；`PlayerPanel.C_Mult` 的页 ID 是 2/3/4，但当前没有 gear 引用，界面不显示加倍角标；`sendDouble` 当前没有 View 调用方。

#### F08 庄 / 跟庄 / 升庄 / 洗牌

- **入口**：`HZMJ_JU_DATA(1405)` → `HangzhouMahjongJuDataCmd`；`HZMJ_FOLLOW_BANKER_CHIP(1294)`；`HZMJ_BANKER_LEVEL_UP(1295)`；`HZMJ_MIX_CARD(1289)`；重连 1408（state 27）。
- **数据**：`zhuangSeat/zhuangSeverSeat/dongFengSeat`、`bankerLevel`、`lianZhuang`、`followBankerChip`、`mixCardSeats`、`bankerLevelUp`。
- **View**：`HangzhouMahjongMahPlayerView`（庄标 `C_Bank` 1/2/3、洗牌预约）、`HangzhouMahjongMahTipAniView`（跟庄 / 洗牌）、`HangzhouMahjongMah2DView`（骰子）。
- **实现事实**：`bankerLevel` 1/2/3 对应平庄 / 庄×2 / 庄×3，`bankerMarkPage` 做映射；1295 只写 `bankerLevelUp`，当前无消费者；42320 无萧山专属 Step。

#### F09 结算

- **入口**：`HZMJ_RESULT_HU(1286)` → `HangzhouMahjongResultHuCmd`；总结算 `BoxScoreNotify` → `HangzhouMahjongController.gameTotalResult`。
- **链路**：见 §3.5；`storeFupanResult` → 3 秒 → `showResult` → `HangzhouMahjongMahResultView`（公共壳 + Mid/Left）。
- **数据**：`IhangzhoumahjongMahResultViewData`；`winLosts`、`playerHands`、`huItems`、`fanDetails`、`baoSettles`、`extraScore`、`doubleItems`、`remainingWallCards`。
- **实现事实**：1286 不派发 `BaseMahGameEvent.UserResult`；正常小结算不走 `gameResult(ScoreNotify)`；重连 1402 快照字段很少（见 §4.3）。

#### F10 场次与身份

- **入口**：`MLXY_START_GAME` 的 `base_score/max_mult`；`HZMJ_VS_PLAYER_INFO(1292)`；`MsgGameConfig(1285)` 的 `must_bao_tou_with_cai/enable_three_tan_bao/round_id/simple_mode`。
- **数据**：`TableData`（座位 / 人数 / 玩家）、`BoxRoomData`（房规 / 匹配 / 复盘 / 封顶）、`HangzhouMahjongGameData.simpleMode/vsPlayerInfos`。
- **View**：`HangzhouMahjongMahBackView`（房间 / 底分）、`HangzhouMahjongMahPlayerView`（头像区）、`HangzhouMahjongMahResultMidInfoComp`（房间类型 / 封顶）。
- **实现事实**：`GameID = 42320`；好友房与金币场共用 bundle；`MsgGameConfig` 只承载 `must_bao_tou_with_cai/enable_three_tan_bao/round_id/simple_mode`，其余规则看服务端下发。

#### F11 变体

- 当前客户端**没有** `42331/42332/IsXsmj/XsmjHuFanResolver` 代码；42320 bundle 可被其它 `game_id` 复用。
- 服务端若下发变体差异（`banker_level`、`extra_score.type=1`、萧山注释），客户端只做通用展示；不新增客户端变体分支。
- 变体专属 UI / 规则必须先有服务端字段与产品确认，不在客户端臆造。

#### F12 重连 / 回放

- **入口**：`BaseMahController.gameSceneBack(state, data)`；`HangzhouMahjongController.initRecoverListen` 注册 6 个 Cmd。
- **状态**：仅 START(2) / SPECF(5) / ACTION(10) / RESULT(23) / DOUBLE(26) / MIX_CARD(27)。
- **回放**：`Game42320.loadFinishAll` 传过滤协议；`HangzhouMahjongController.prepareFupanData` 合并开局 / 权限 / 结算；`HangzhouMahjongRecoverController.recover` 静态恢复。
- **实现事实**：1401–1404/1408 只按 state 解码；`MsgRelinkOnResult` 只有 `win_losts/player_score/vs_player_info/double_items`；`COMMON_SETTLE=1282` 未注册，回放结算合并按 1282 查找，而结算实际是 1286。

#### F13 做牌 / GM / 测试

- **入口**：`MLXY_SPECF_POWER(807)` / `MLXY_SPECF_DATA(808)`；发包 `MLXY_SPECF_HAND(809)` / `MLXY_SPECF_TAKE(810)` / `MLXY_SPECF_WALL(816)`；重连 1403（state 5）。
- **数据**：`specfMah/specfPower/specfLoaclSeat/specfFirstSeat`。
- **View**：`HangzhouMahjongMahSpecfView`（拖选 / 做手牌 / 抓牌 / 删墙）、`HangzhouMahjongMahTestView`（键盘 T、协议模拟）。
- **实现事实**：做牌座位口径在 `initUI` 与 `_refreshSpecf` 中相反；`sendSpecfTake` 参数是本地座位，`sendSpecfHand` 内部转服务端座位。

#### F14 配置 / 音效 / 提示

- **配置**：`HangzhouMahjongGameDefine`（身份、状态、番型、通知 flag、座位映射、界面名、包名、UI 事件）；`HangzhouMahjongGameSoundConfig`（方言、动作 / 牌值）。
- **音效**：`HangzhouMahjongSoundController`（BGM / 动作 / 特效）；4 档方言（Sichuan / Normal × 男 / 女）。
- **提示**：`MsgNotifyInfo(813)` 的 0–4；`NotifyInfoFlagEx` 6–13 为杭麻扩展。

#### F15 框架基础设施

- **入口**：`Game42320.ts` → `HangzhouMahjongView`。
- **Controller**：`HangzhouMahjongController extends BaseMahController`。
- **数据**：`HangzhouMahjongGameData extends BaseMahGameData`。
- **Cmd**：`BaseMahCmdBase` 三段式；26 个基座 Cmd + 11 个杭麻 Cmd + 6 个重连 Cmd。
- **事件**：`BaseMahGameEvent` / `HangzhouMahjongGameEvent` / `HangzhouMahjongMahUIEvent`。
- **View**：`@FguiView` + `gf.mvc.UIController`。
- **实现事实**：`BaseMahTingCmd` 未注册；`common_protocol.ts` 未注册；1295 只写数据、无事件。

### 4.3 协议 / 命令反查

| 值 | 协议 | 能力域 | 处理 |
|---:|---|---|---|
| 769 | `MLXY_START_GAME` | F01/F10 | `BaseMahStartGameCmd` |
| 770 | `MLXY_END_GAME` | F01 | `BaseMahEndGame` |
| 772 | `MLXY_JU_DATA` | F01 | `BaseMahJuDataCmd`（仍注册，只写 `zhuangSeat/dongFengSeat`；被 1405 替代） |
| 773 | `MLXY_WALL_MAH` | F01 | `BaseMahWallMahCmd` |
| 774 | `MLXY_THROW_CHIP` | F01/F08 | `BaseMahThrowChipCmd` |
| 775 | `MLXY_TAKE_FIRST` | F01 | `BaseMahTakeFirstCmd` |
| 776 | `MLXY_END_WAIT` | F01 | `BaseMahEndWaitCmd` / `sendEndWait` |
| 777 | `MLXY_JOKER` | F03 | `BaseMahJokerCmd` |
| 778 | `MLXY_DRAWN` | F09 | `BaseMahDrawnCmd`（空实现） |
| 779 | `MLXY_POWER` | F02 | `BaseMahPowerCmd` |
| 781 | `MLXY_TAKE` | F02 | `BaseMahTakeCmd` |
| 782/783 | `MLXY_PLAY_C/S` | F02 | `sendPlay` / `BaseMahPlayCmd` |
| 784/785 | `MLXY_CANCEL/HU_C` | F02 | `sendCancel` / `sendHu` |
| 787 | `MLXY_HU_EX` | F05 | `BaseMahHuExCmd`（杭麻停发） |
| 789/791/793 | `MLXY_CHOW/PUNG/KONG_S` | F02 | `BaseMahChow/Pung/KongCmd` |
| 795 | `MLXY_PLAY_LMTS` | F02 | `BaseMahPlayLmtsCmd` |
| 797/798 | `MLXY_WAIT_C/S` | F04 | `sendTing` / `BaseMahTingCmd`（未注册） |
| 801/803/804 | `MLXY_PLAYER_MAH/OUT_MAH/TURN_DATA` | F12 | `BaseMahPlayerMahCmd` / `BaseMahOutMahCmd` / `BaseMahTurnDataCmd` |
| 807/808/809/810/816 | `MLXY_SPECF_POWER/DATA/HAND/TAKE/WALL` | F13 | `BaseMahSpecf*Cmd` / `sendSpecf*` |
| 812 | `MLXY_WAIT_INFOS` | F04 | `BaseMahWaitInfoCmd` |
| 813/814/815 | `MLXY_NOTIFY_INFO/PLAYER_SCORE/ACTION_NOTIFY` | F02/F09 | `BaseMah91/92/90Cmd` |
| 1282 | `HZMJ_TAN_UPDATE` | F06 | `HangzhouMahjongTanUpdateCmd` |
| 1283 | `HZMJ_PIAO` | F07 | `HangzhouMahjongPiaoCmd` |
| 1285 | `HZMJ_GAME_CONFIG` | F10/F14 | `HangzhouMahjongGameConfigCmd` |
| 1286 | `HZMJ_RESULT_HU` | F05/F06/F07/F09 | `HangzhouMahjongResultHuCmd` |
| 1287 | `HZMJ_DOUBLE` | F07 | C→S `sendDouble` |
| 1288 | `HZMJ_DOUBLE_UPDATE` | F07 | `HangzhouMahjongDoubleUpdateCmd` |
| 1289 | `HZMJ_MIX_CARD` | F08 | `HangzhouMahjongMixCardCmd` |
| 1292 | `HZMJ_VS_PLAYER_INFO` | F10 | `HangzhouMahjongVsPlayerInfoCmd` |
| 1293 | `HZMJ_ROBOT_GANYU_CONFIG` | F10 | `HangzhouMahjongRobotGanYuConfigCmd` |
| 1294 | `HZMJ_FOLLOW_BANKER_CHIP` | F08 | `HangzhouMahjongFollowBankerChipCmd` |
| 1295 | `HZMJ_BANKER_LEVEL_UP` | F08/F11 | `HangzhouMahjongBankerLevelUpCmd`（只写数据、无事件） |
| 1400–1405/1408 | 重连 / 局数据 | F12 | `HangzhouMahjongMsgRelinkOn*Cmd` / `HangzhouMahjongJuDataCmd` |

> 协议号重叠：1282/1285 与 `COMMON_XYID` 同号；1400–1405/1408 与 `COMMON_RELINK_*` 同号。42320 只注册 HZMJ 一侧。

### 4.4 FGUI / View 反查

| View / 包 | 能力域 | 职责 |
|---|---|---|
| `HangzhouMahjongMahBackView` / `hangzhoumahjong_mah_back` | F01/F10 | 背景、房间、底分 |
| `HangzhouMahjongMah2DView` / `game_mah` | F01–F04 | 牌桌、四座手牌 / 河牌 / 副露 / 胡牌、骰子、方位盘 |
| `HangzhouMahjongMahMainView` / `hangzhoumahjong_mah_main` | F02/F04/F07 | 操作条、放大牌、听牌按钮、财神 / 牌数 |
| `HangzhouMahjongMahPlayerView` / `hangzhoumahjong_mah_player` | F01/F02/F07/F08/F10 | 头像、庄标、准备、洗牌、权限光 |
| `HangzhouMahjongMahTipAniView` / `hangzhoumahjong_mah_tipAni` | F01/F03/F05–F08 | 开局、碰杠、胡、分数、洗牌、三摊、飘 |
| `HangzhouMahjongMahTingPaiView` / `hangzhoumahjong_mah_tingPai` | F04 | 听牌 / 爆头 / 封顶 / 余牌 |
| `HangzhouMahjongMahSpecfView` / `hangzhoumahjong_mah_specf` | F13 | 做牌 |
| `HangzhouMahjongMahTestView` / `hangzhoumahjong_mah_test` | F13 | GM / 测试 |
| `HangzhouMahjongMahResultView` / 公共壳 + `hangzhoumahjong_mah_result` | F05–F09 | 小结算 |
| `HangzhouMahjongPlayerHandCards` / `game_mah` + common | F02–F04 | 自己手牌、触摸、出牌、摸牌、箭头、灰化 |
| `HangzhouMahjongMahResultMidInfoComp` / `LeftInfoComp` | F03/F05–F09 | 结算行、财神 |

### 4.5 数据对象反查

| 对象 | 能力域 | 说明 |
|---|---|---|
| `BaseMahGameData` | F01–F05/F12/F13 | 局内基座数据（手牌/牌墙/权限/听牌/财神/出牌限制） |
| `HangzhouMahjongGameData` | F06–F10 | 杭麻扩展（局数据/摊/飘/加倍/结算/虚拟分/跟庄） |
| `TableData` / `BoxRoomData` | F01/F09/F10/F12 | 座位 / 玩家 / 房规 / 封顶 / 复盘 |
| `HangzhouMahjongGameDefine` | F05/F10/F14 | 身份、状态、番型、通知 flag、界面/包名、UI 事件 |
| `HangzhouMahjongGameEvent` | F06–F12 | 玩法协议事件 |
| `HangzhouMahjongMahUIEvent` | F01–F13 | View 间 UI 指令 |
| `IhangzhoumahjongMahResultViewData` | F09 | 小结算 View 数据 |
| `ITanItem` / `IBaoSettleItem` / `IDoubleSeatItem` / `IFanDetailItem` | F06/F07/F09 | 摊 / 承包 / 加倍 / 番型明细 |
| `TingMahInfos` / `TingType` | F04 | 听牌展示与类型 |
| `hzmj_protocol.ts` | F01–F13 | 杭麻协议消息体（生成物） |
| `lml_protocol.ts` | F01–F13 | 框架协议消息体（生成物） |

### 4.6 核心事件反查

| 事件 | 能力域 | 用途 |
|---|---|---|
| `BaseMahGameEvent.ResetUI` | F01/F12/F13 | 清桌 / 重建 |
| `BaseMahGameEvent.StartGame` / `JuData` | F01/F08 | 开局 / 局数据 |
| `BaseMahGameEvent.Power` | F02 | 权限 / 操作条 / 倒计时 |
| `BaseMahGameEvent.TakeMah` / `PlayMah` / `ComboMah` / `HuMah` | F02/F03 | 摸打 / 副露 / 胡牌 |
| `BaseMahGameEvent.PlayLmts` | F02 | 禁打 |
| `BaseMahGameEvent.WaitInfo` / `WaitUpata` | F04 | 听牌 |
| `BaseMahGameEvent.Joker` | F03 | 财神 |
| `HangzhouMahjongGameEvent.HangzhouMahjongJuData` | F01/F08 | 局数据 |
| `HangzhouMahjongPiao` / `HangzhouMahjongDoubleUpdate` | F07 | 飘 / 加倍 |
| `HangzhouMahjongTanUpdate` | F06 | 三摊 |
| `HangzhouMahjongMixCard` / `HangzhouMahjongFollowBankerChip` | F08 | 洗牌 / 跟庄 |
| `HangzhouMahjongResultHu` | F05/F09 | 小结算数据 |
| `HangzhouMahjongRelinkOnStart/Action/Result/Specf/Double/MixCard` | F12 | 重连 |
| `HangzhouMahjongMahUIEvent.*` | 全 | View 间指令（见 event 卡） |

## 5. 约束与验证

### 5.1 硬约束

1. **真相源**：服务端协议 / `MsgResultHu` / `MsgPower` / `MsgPlayLmts` 是规则与结果的真相源；客户端只解码、缓存、展示，不重算番 / 分 / 胡牌。
2. **当前工作副本**：以 `assets/42320` 为准；KB 与代码不一致时，先改卡片。
3. **生成物只读**：`assets/42320/fgui/**`、`assets/42320/fgui_uideclare/**`、`*_protocol.ts` 是生成物；改源工程 / proto 后重新生成。
4. **View 不写规则**：排序、灰化、权限、结算分数在数据层 / Cmd；View 只监听事件和做交互。
5. **新字段要闭环**：`HangzhouMahjongGameData` 新字段必须补 `init()`、写数据点、消费点。
6. **重连只写数据**：`justUpdateData` / 场景恢复阶段不要直接刷 UI；等正常事件到达再刷。
7. **协议号不要猜**：`MsgJuData` 是 1405；`HZMJ_DOUBLE(1287)` 是 C→S；1295 不在 `HZMJ_XYID` 枚举外单独使用。
8. **公共壳不要盲改**：`box_room_mah_result_new` 影响所有玩法；杭州专属交互优先落在 `hangzhoumahjong_mah_result`。
9. **基类监听要转发**：`BoxRoomMahResultNewViewBase` 的 `@gf.listen` 不会自动在 `HangzhouMahjongMahResultView` 生效。
10. **变体共享**：42320 客户端可被其它 game_id 复用；杭州专属逻辑要检查是否影响变体。
11. **工作边界**：不修改非当前工作副本、冻结备份库、`.scratch`；不提交 / 推送。
12. **不伪造验证**：只有真实 live 跑过才写 `live_run=true`。

### 5.2 验证清单

**静态门**

- TypeScript / Cocos 编译无 error。
- import 检查、view-listen 检查、ESLint 通过；新增事件必须有监听方，新增 View 必须能加载包。
- 改了 KB 卡片：检查链接、元数据、交叉引用；文件集合保持 25 个 md。

**按改动的场景矩阵**

| 改动 | 至少验证 |
|---|---|
| 排序 / 财神 | 无财神 / 有财神 / 多财神；摸牌、出牌、吃碰杠、结算、重连 |
| 灰化 | 手牌禁打 / 单放禁打 / 同牌值两份；吃碰杠多选；过牌恢复；重连 |
| 新按钮 | 各权限位组合；点击只发一次；回包收起；3/4 人；回放；不遮挡多选 |
| 结算交互 | 赢 / 输 / 流局 / 多胡；每行点击；弹层开关；关闭结算；回放 / 重连 |
| 新协议 | 正常下行、重连 `justUpdateData`、回放、错误 / 空 body |
| 新 FGUI 包 | 包加载、声明、`ui://` 资源、层序、关闭释放 |

**证据**

- 记录实际场景、RoundID、关键日志 / 截图；不要只贴编译输出。
- 交互类改动必须有“点击前 / 点击后 / 关闭后”三段证据。
- 失败时按“症状 → 对应卡 → 根因 → 改动 → 重跑门”记录。

## 6. 真相源

- `assets/42320/script/Game42320.ts`：入口与 View 加载。
- `assets/42320/script/control/HangzhouMahjongController.ts`：协议注册、发包、回放、结算。
- `assets/42320/script/data/HangzhouMahjongGameData.ts`：玩法数据。
- `assets/42320/base_mahjong/**`：局内基座（copy-in）。
- `assets/42320/script/layer/**`：View 实现。
- `assets/42320/script/protocol/**`：协议与 Cmd。
- `assets/42320/fgui/**`、`assets/42320/fgui_uideclare/**`：FGUI 产物 / 声明。
- `fgui_game/fgui_game_42320/**`：FGUI 源工程。
- `assets/42320/doc/**`：打牌阶段标记、重连、回放说明；以代码为准。

## 7. 编译 / 预览前置（4-code 0 之前）

写码前先跑：

```bash
py -3 <技能包根>/xc/tools/client/tool-client-compile-ready.py     --module-dir xtemp/<module> --strict
```

阻断项：

| 项 | 要求 | 典型修复 |
| --- | --- | --- |
| `compile.config.json` | `includePath` 含 `assets/<client_res_id>` | 只写 `assets/10000`/`assets/scripts` 会漏检本玩法 |
| `assets/<client_res_id>.meta` | `userData.isBundle = true` | `check_bundle_meta.py --fix` |
| `dts/protobuf-global.d.ts` | 生成协议用 `const _m0 = protobuf` 时必须有 type-only 全局声明 | 加 `import type` + `declare global { const protobuf: ... }` |
| 生成协议 import | 禁止 `import * as protobuf from ".../protobufjs"` | Cocos 运行时目录导入报错；保留全局 + type shim |
| `tsconfig.json` | include 含 `dts/*.d.ts` | 否则 type shim 不进入编译 |
| `builder.json splash-setting.url` | 非空、相对路径、文件存在 | 空串或 `db://` 会让预览构建插屏拷贝失败 |

预览前置另见 6-test-verify：`quick=1`、先启动 5004 再加载预览页、`window.pocoMahjong` 检查。
