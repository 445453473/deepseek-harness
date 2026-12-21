<!--
@xc.asset id: fw-fgui-view-main
@layer: fw
@stage: -
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/fgui/fw-fgui-view-main.md
@delta: override
@source: assets/42320/script/layer/HangzhouMahjongMahMainView.ts, fgui_game/fgui_game_42320/assets/hangzhoumahjong_mah_main/**
@purpose: 杭州麻将 MainView 操作条、多选、听牌入口、放大牌与请神特效
@consumers: design-detail-skill, task-skill, code-implement-skill
-->

# FGUI · MainView（Main 层 · 操作条）

> 42320 的静态按钮用 `KW_BTN_Xxx` → `onBtnXxx` 自动绑定，**不写** `addClick` / `_onXxx`。
> 总指南见 [fw-fgui-guide.md](fw-fgui-guide.md)。

## 1. 装饰器

```ts
@FguiView({
    name: HangzhouMahjongMahViewName.Main,
    layer: gf.ViewLayer.Base,
    bundle: ResBundle,
    packages: [HangzhouMahjongViewPackage.Common, HangzhouMahjongViewPackage.Main],
    sortingOrder: FuiCommonGameViewSorting.Main,
    safeArea: false,
})
export class HangzhouMahjongMahMainView extends gf.mvc.UIController<FGUI_hangzhoumahjong_mah_main_HangzhouMahjongMahMainView_Declare> {
```

## 2. 操作条（`KW_Handler`）

| 按钮 | 自动绑定 | 行为 |
|---|---|---|
| `KW_BTN_Chi` | `onBtnChi` | 单组 `sendChow`；多组打开吃多选 |
| `KW_BTN_Peng` | `onBtnPeng` | `sendPung` |
| `KW_BTN_Gang` | `onBtnGang` | 单组 `sendKong`；多组打开多杠 |
| `KW_BTN_Hu` | `onBtnHu` | `sendHu`；按钮内 `KW_HuPai` / `KW_HuPaiBeiShu` 展示胡张 / 倍数 |
| `KW_BTN_Bao_Ting` | `onBtnBaoTing` | `sendTing`（杭麻不下发报听权限） |
| `KW_BTN_Guo` | `onBtnGuo` | `sendCancel` |
| `KW_BTN_Guo2` | `onBtnGuo2` | 本地收起，不发包；回放 `KW_BTN_Guo_2` 也命中 |
| `KW_BTN_Cancel` | `onBtnCancel` | 取消吃 / 杠多选 |
| `KW_GangGrps` | — | 吃 / 杠多选容器 |
| `KW_CompTing` | — | 听牌 / 自动胡入口 |
| `KW_ShowCard0..3` | — | 出牌放大牌 |
| `KW_Comp_Joker` | `onJoker` / `_getJokerMah` | 财神协议到达：牌背 → 翻开 → 飞回原位；`KW_Value` 控制牌面/牌背，动画结束后 `refreshJoker`；无财神时仅 `refreshJoker` |
| `KW_Comp_Wall_Mah_Left` | — | 剩余牌数 |

控制器：`C_BtnState` 页 `0 空白 / 1 碰杠胡 / 2 选择多杠`。

## 3. 权限与显隐

`onPower`：

- 按 `curPower` 位显示 `Chi/Peng/Gang/Hu/BaoTing/Guo/Guo2`。
- 胡按钮设置皮肤 / 胡张 / 倍数。
- 有胡权限时整体清灰；有杠权限但杠的不是刚摸的牌时清灰。
- 刷新听牌按钮、摸牌特效；庄家首出提示在 TipAni。

## 4. 多选

- 多杠：`KW_GangGrps.KW_GangGrpList`（`ChooseGang`）。
- 吃多选：复用 `KW_GangGrps`，动态创建 `__MoreComb_*` + `KW_Mahs_i`。
- `C_BtnState = 2` 显示；`KW_BTN_Cancel` 关闭。
- 选项点击 `_onMoreCombPoolClick` 写 `_chooseComb`，回调后发包。

## 5. 听牌入口

| 元件 | 行为 |
|---|---|
| `KW_CompTing.KW_BTN_TING` → `onBtnTing` | 打开 / 关闭 `HangzhouMahjongMahTingPaiView`，不发包 |
| `KW_CompTing.KW_BTN_AUTOHU` → `onBtnAutohu` | 自动胡 / 托管；`reqTrustee(kBotAuto)` |
| `C_IsHu` | 番数是否达标（`is_2_bei_qi_hu` / `min_fan`） |
| `_syncTingPaiBtnVisible` | 有未打出的摸牌时隐藏，除非 `forceShow` |

## 6. 请神 / 摸牌特效

- 有报听权限（`POWER_ID_WAIT`）时先存 `_tempPowers`，等 `WaitInfo` 再判定。
- 把牌面 / 牌背挂到 Spine 骨骼 `root/bone/di/hs`、`root/bone/di`。
- 结束时切 `state` 再 `setCard` 恢复；2 秒硬超时兜底。
- 优先级：胡 > 杠 > 刻；报听延后。

## 7. 真相源

- `assets/42320/script/layer/HangzhouMahjongMahMainView.ts`
- `fgui_game/fgui_game_42320/assets/hangzhoumahjong_mah_main/HangzhouMahjongMahMainView.xml`
- `.../component/Handler.xml`、`CompTing.xml`、`GangGrps.xml`、`ChooseGang.xml`
- `assets/42320/fgui_uideclare/hangzhoumahjong_mah_main/**`
