<!--
@xc.asset id: fw-fgui-view-2d
@layer: fw
@stage: -
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/fgui/fw-fgui-view-2d.md
@delta: override
@source: assets/42320/script/layer/HangzhouMahjongMah2DView.ts, assets/42320/script/layer/comp/HangzhouMahjongPlayerHandCards.ts
@purpose: 杭州麻将 2D 牌桌 View、牌控件创建、手牌控件与事件
@consumers: design-detail-skill, task-skill, code-implement-skill
-->

# FGUI · 2DView（Card 层 · 牌控件）

> 42320 的 2DView **不使用** `BaseMah2DViewController`，也**不创建** `Mah2DWall_Box`；牌墙节点隐藏，只显示剩余张数。
> 总指南见 [fw-fgui-guide.md](fw-fgui-guide.md)。

## 1. 装饰器

```ts
@FguiView({
    name: HangzhouMahjongMahViewName.Mah2D,
    layer: gf.ViewLayer.Base,
    bundle: "fgui_lobby",
    packages: ["game_mah"],
    fguiObject: "BoxScmjMah2DView",
    sortingOrder: FuiCommonGameViewSorting.Card,
    safeArea: false,
})
export class HangzhouMahjongMah2DView extends gf.mvc.UIController<FGUI_game_mah_BoxScmjMah2DView_Declare> {
```

## 2. 牌控件

| 控件 | 来源 | 说明 |
|---|---|---|
| `Mah2DHand_Box` | `mahModule` | 4 方向手牌 |
| `Mah2DOut_Box` | `mahModule` | 4 方向出牌 |
| `Mah2DCombo_Box` | `mahModule` | 4 方向副露 |
| `Mah2DHu_Box` | `mahModule` | 4 方向胡牌 |
| `HangzhouMahjongPlayerHandCards` | 42320 自建 | 自己 0 号位手牌；`extends TouchHandCardsBase_Box` |
| `KW_DeskCent` | 2DView 直接操作 | 牌桌中心：灯光 / 倒计时 / 骰子 |

> 没有 `Mah2DWall_Box`；`KW_WallNode` 在 `initUI` 中隐藏。

## 3. initUI 关键流程

1. `Mah2DBase_Box.setMahImagePacket("game_mah")`。
2. 隐藏 `KW_WallNode`。
3. 按“对家 → 上家 → 下家 → 自己”创建 `hands/outs/combos/hus`（合批顺序）。
4. 自己 0 号位替换为 `new HangzhouMahjongPlayerHandCards(...)`。
5. 绑定 `KW_Desk_Image` 触摸区；把 `hands_original[0]` 注入 MainView。
6. `initWithPlayCnt` 按人数重排；`DynamicController.addView`。

## 4. 元件 ID

| 元件 | 说明 |
|---|---|
| `KW_WallNode` | 牌墙节点（隐藏） |
| `KW_HandMah_0..3` | 四座手牌 |
| `KW_ComboMah_0..3` | 四座副露 |
| `KW_HuMah_0..3` | 四座胡牌 |
| `KW_OutNode.KW_Out_i` | 四座河牌 |
| `KW_Out_Arrow` | 出牌箭头 |
| `KW_Desk_Image` | 桌面触摸区 |
| `KW_Ghost_Hand` | 提牌幽灵节点 |
| `KW_DeskCent.KW_Light_i` | 方位灯光 |
| `KW_DeskCent.KW_Clock_Num` | 倒计时 |
| `KW_DeskCent.KW_ANI_DICE_0/1` | 骰子 Spine |

## 5. 事件

| 事件 | 行为 |
|---|---|
| `BaseMahGameEvent.ResetUI` | 清四座牌、箭头、灯光、倒计时、骰子 |
| `BaseMahGameEvent.StartGame` | 清桌、重置牌墙 |
| `BaseMahGameEvent.TakeFirst` | 置 `_dealPending`；真正发牌等 `TakeMah` |
| `BaseMahGameEvent.TakeMah` | 首摸 / 普通摸 |
| `BaseMahGameEvent.PlayMah` | 同步手牌 / 河牌，本地出牌去重 |
| `BaseMahGameEvent.ComboMah` | 副露 / 补杠 |
| `BaseMahGameEvent.HuMah` | 胡牌展示 |
| `BaseMahGameEvent.Power` | 权限 / 倒计时 |
| `BaseMahGameEvent.PlayLmts` | 禁打灰化 |
| `BaseMahGameEvent.WaitInfo` / `WaitUpata` | 听牌箭头 / 剩余数 |
| `HangzhouMahjongGameEvent.HangzhouMahjongResultHu` | 结算亮牌 |
| `HangzhouMahjongMahUIEvent.*` | 牌桌 / 手牌指令 |
| `GameCommonUIEventDefine.onPlayerCntChange` | 2/3/4 人布局 |

## 6. 真相源

- `assets/42320/script/layer/HangzhouMahjongMah2DView.ts`
- `assets/42320/script/layer/comp/HangzhouMahjongPlayerHandCards.ts`
- `assets/42320/base_mahjong/control/BaseMahController.ts`
- `assets/fgui_lobby/fgui/game_mah/**`（共享牌桌）
