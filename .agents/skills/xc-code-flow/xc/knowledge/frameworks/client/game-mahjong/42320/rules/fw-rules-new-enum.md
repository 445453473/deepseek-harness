<!--
@xc.asset id: fw-rules-new-enum
@layer: fw
@stage: 3-design,4-code
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/rules/fw-rules-new-enum.md
@delta: override
@source: assets/42320/script/config/HangzhouMahjongGameDefine.ts, assets/42320/base_mahjong/config/BaseMahDefine.ts, assets/42320/script/protocol/hzmj_protocol.ts
@purpose: 杭州麻将客户端枚举/常量的分层落点与同步约束
@consumers: client 3-design/4-code
-->

# 新增枚举 / 常量（杭州麻将 42320）

> 先判定属于哪一层。当前 42320 的落点比 10001 模板少：身份 / 状态 / 番型 / 事件 / 界面 / 包名都在 `HangzhouMahjongGameDefine.ts`；牌值 / 权限 / 组合在 `MahDefine`；协议在生成文件。

## 1. 适用范围

- 新增协议号、游戏常量、状态、番型、事件、通知 flag、View / 包名、音效 key。
- 判断一个值应该放 `HangzhouMahjongGameDefine`、`BaseMahDefine`、`MahDefine` 还是生成协议。

## 2. 分层落点

| 类型 | 落点 | 说明 |
|---|---|---|
| 框架协议枚举 | `base_mahjong/protocol/lml_protocol.ts` | `LML_XYID`；生成物，不手改 |
| 杭麻协议枚举 | `script/protocol/hzmj_protocol.ts` | `HZMJ_XYID`；生成物 |
| 公共协议 | `script/protocol/common_protocol.ts` | `COMMON_XYID`；当前未注册 |
| 身份 / 状态 / 番型 / 事件 / 界面 / 包名 | `script/config/HangzhouMahjongGameDefine.ts` | 主要落点 |
| 牌值 / 花色 / 权限 / 组合 | `assets/biz_modules/mahModule` 的 `MahDefine` | 跨玩法共享；不要复制 |
| 局内通用类型 / 事件 / 工具 | `base_mahjong/config/BaseMahDefine.ts` | `BaseMahGameEvent`、`TingMahInfos`、`EndType`、`ComboData` 等 |
| 音效 | `script/config/HangzhouMahjongGameSoundConfig.ts` | `Dialect` / `ActionSoundKey` / `MahSoundKey` |
| 结算 View 数据 | `script/layer/HangzhouMahjongMahResultView.ts` | `IhangzhoumahjongMahResultViewData` |
| 玩法数据接口 | `script/data/HangzhouMahjongGameData.ts` | `ITanItem` / `IBaoSettleItem` 等 |

## 3. 关键形式

- `HangzhouMahjongMahGameState` 是标准 25 项 + 扩展 5 项；值固定，扩展只能在 26 起追加。
- `HangzhouMahjongGameEvent` 值 = 键名，不带前缀。
- `HangzhouMahjongMahUIEvent` 值 = `HZMJ_<key>`。
- `NotifyInfoFlagEx` 是 813 的扩展 flag，不是事件。
- `HuFanId2String` 只覆盖 2401–2420。
- `HangzhouMahjongMahViewName` / `HangzhouMahjongViewPackage` 是普通常量对象。
- 协议枚举来自生成文件；不要手写数字。

## 4. 落点与步骤

1. **判定层**：协议 → 生成文件；玩法业务 → `HangzhouMahjongGameDefine`；跨玩法牌值 / 权限 → `MahDefine`；局内通用 → `BaseMahDefine`。
2. **加值**：保持现有命名与值风格；协议号引用生成常量。
3. **同步派生**：
   - 协议号 → Cmd + `HangzhouMahjongController` 注册。
   - 事件 → 派发点 + 至少一个 `@gf.listen`。
   - 番型 → `HuFanId2String` + 结算展示。
   - 通知 flag → `BaseMah91NotifyInfoCmd` + TipAni 展示分支。
   - View / 包名 → `@FguiView` + 加载列表 + FGUI 工程。
4. **验证**：新增枚举后至少跑一次对应链路（协议到达 / 事件监听 / UI 表现）。

## 5. 真相源

- `assets/42320/script/config/HangzhouMahjongGameDefine.ts`
- `assets/42320/script/config/HangzhouMahjongGameSoundConfig.ts`
- `assets/42320/base_mahjong/config/BaseMahDefine.ts`
- `assets/42320/script/protocol/hzmj_protocol.ts`
- `assets/42320/base_mahjong/protocol/lml_protocol.ts`
- `assets/biz_modules/mahModule/src/config/MahDefine.ts`
