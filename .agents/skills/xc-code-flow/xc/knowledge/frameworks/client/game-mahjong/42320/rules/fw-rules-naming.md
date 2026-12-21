<!--
@xc.asset id: fw-rules-naming
@layer: fw
@stage: 3-design,4-code
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/rules/fw-rules-naming.md
@delta: override
@source: assets/42320/script/Game42320.ts, assets/42320/script/config/HangzhouMahjongGameDefine.ts, assets/42320/script/control/**, assets/42320/script/layer/**
@purpose: 杭州麻将客户端命名体系：入口、类、文件、包、事件、协议、元件
@consumers: client 3-design/4-code
-->

# 客户端命名（杭州麻将 42320）

> `PlayKey = "HangzhouMahjong"` 是命名口径；当前类名 / View 名 / 包名已固定为 `HangzhouMahjong*` / `hangzhoumahjong_mah_*`。
> 模块名是 `GameHangzhouMahjong`，浏览器全局入口是 `window.Game42320`。

## 1. 适用范围

- 新增类、文件、包、事件、协议、元件时取名。
- 确认自动绑定方法与包→View 对应关系。
- 不覆盖：枚举值 / 协议号（见 `fw-rules-new-enum.md` / `fw-step-protocol.md`）。

## 2. 标准命名

| 层 | 42320 命名 |
|---|---|
| 玩法 key | `HangzhouMahjong` |
| 模块 | `GameHangzhouMahjong`（`@gf.module`） |
| 入口类 | `HangzhouMahjongView extends gf.ModuleBase`；全局 `Game42320` |
| 控制器 | `HangzhouMahjongController extends BaseMahController` |
| 数据 | `HangzhouMahjongGameData extends BaseMahGameData` |
| Cmd | `HangzhouMahjongXxxCmd extends BaseMahCmdBase`；基座 `BaseMahXxxCmd` |
| 重连 Cmd | `HangzhouMahjongMsgRelinkOnXxxCmd` |
| View | `HangzhouMahjongMah{Xxx}View` |
| 子组件 | `HangzhouMahjongMahResultMidInfoComp` / `LeftInfoComp` |
| 手牌控件 | `HangzhouMahjongPlayerHandCards extends TouchHandCardsBase_Box` |
| 音效 | `HangzhouMahjongSoundController`（`@gf.bean`） |
| 配置 | `HangzhouMahjongGameDefine` / `HangzhouMahjongGameSoundConfig` |
| 事件 | `BaseMahGameEvent_*` / `HangzhouMahjong*` / `HZMJ_*` |
| 协议 | `LML_XYID` / `HZMJ_XYID` / `COMMON_XYID` |
| FGUI 包 | `hangzhoumahjong_mah_*`；2D `game_mah` |
| 资源 bundle | `ResBundle = "42320"` |

## 3. 规则

- 类 / 接口 / 类型：`PascalCase`。
- 方法 / 局部变量：`camelCase`；私有成员 `_camelCase`。
- 常量：`UPPER_SNAKE_CASE`。
- 事件：`BaseMahGameEvent` 值 `BaseMahGameEvent_<Key>`；`HangzhouMahjongGameEvent` 值 = 键名；UI 指令 `HZMJ_<key>`。
- 协议：框架 `LML_XYID.MLXY_*`；杭麻 `HZMJ_XYID.HZMJ_*`。
- 元件：导出 `KW_`，控制器 `C_`；按钮 `KW_BTN_Xxx`。
- 按钮方法：静态按钮用 `onBtnXxx` 自动绑定；动态节点用 `addClick` + 私有方法。
- 文件：类名同名文件；View 文件 `HangzhouMahjongMah*View.ts`；Cmd 文件 `HangzhouMahjong*Cmd.ts`。
- 特例：`HangzhouMahjongMahAniView.ts` 导出 `HangzhouMahjongMahTipAniView`（历史命名，不要重命名文件）。
- 协议字段 snake_case 转 camelCase 时保留每个词根。配置文件不导出与文件名同名的类，事件写 `HangzhouMahjongGameEvent`。入口类名以 `export class` 为准。

## 4. 落点与步骤

1. **新增 View**：`HangzhouMahjongMahXxxView` + `HangzhouMahjongMahViewName` + 包 `hangzhoumahjong_mah_xxx` + `@FguiView`。
2. **新增 Cmd**：`HangzhouMahjongXxxCmd` + `HZMJ_XYID` + `initOtherXYListen`。
3. **新增事件**：`HangzhouMahjongGameEvent` / `HangzhouMahjongMahUIEvent` + 派发 / 监听。
4. **新增协议**：`hzmj_protocol.ts`（生成）+ 常量引用。
5. **新增元件**：`KW_` / `C_`；按钮 `KW_BTN_Xxx` + `onBtnXxx`。

## 5. 真相源

- `assets/42320/script/Game42320.ts`
- `assets/42320/script/config/HangzhouMahjongGameDefine.ts`
- `assets/42320/script/control/**`
- `assets/42320/script/layer/**`
- `assets/42320/base_mahjong/config/BaseMahDefine.ts`
- `fgui_game/fgui_game_42320/assets/**/package.xml`
