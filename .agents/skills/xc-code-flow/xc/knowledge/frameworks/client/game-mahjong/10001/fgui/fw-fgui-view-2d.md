<!--
@xc.asset id: fw-fgui-view-2d
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: FGUI 2DView (card controls)
@consumers: design-detail-skill, task-skill, code-implement-skill
-->

# FGUI · 2DView（Card 层 · 牌控件）

> 总指南见 [fw-fgui-guide.md](fw-fgui-guide.md)。10001 模板 `XxxMah2DView`。

## 1. 装饰器

```typescript
@FguiView({
    name: "XxxMah2DView",
    layer: gf.ViewLayer.Base,
    bundle: "fgui_lobby",
    packages: ["game_mah"],
    sortingOrder: FuiCommonGameViewSorting.Card,
    fguiObject: "BoxScmjMah2DView",
    safeArea: false,
})
export class XxxMah2DView extends gf.mvc.UIController<FGUI_game_mah_BoxScmjMah2DView_Declare> {
```

## 2. 2D 牌控件资源（`game_mah` 包，`ui://game_mah/...`）

> 控件类（`Mah2DHand_Box` 等）定义在 `mahModule`（`src/mah2D_Box/`），可用 `import from "mahModule"`，也可用 shim `import from "gamePlatformModule"`（等价 re-export）。

| 控件 | ui 资源示例 | 说明 |
| --- | --- | --- |
| `Mah2DHand_Box` | `mahHandSelf/Right/Left/Opposite` | 4 方向手牌 |
| `Mah2DOut_Box` | `outSelfTier4/RightTier4/LeftTier4/OppoTier4` | 4 方向出牌 |
| `Mah2DCombo_Box` | `comboSefl/Right/Left/Opposite` | 4 方向组合牌 |
| `Mah2DHu_Box` | `huTierSelf/Right/Left/Oppo` | 4 方向胡牌 |
| `Mah2DWall_Box` | `KW_WallNode` | 牌墙 |

> 方位资源由 2DView 构造传入（`new Mah2DHand_Box(node, seat, "ui://game_mah/mahHandXxx")`）；`Mah2DBase_Box.setMahImagePacket("game_mah")` 设置牌背图集。

## 3. initUI 关键流程

```typescript
// 牌墙 + 4 方向手牌/出牌/组合/胡牌控件（Mah2D*_Box，各带方位 ui 资源）
this.wall = new Mah2DWall_Box(view.KW_WallNode);
this.hands_original[i] = new Mah2DHand_Box(view.KW_HandMah_i, i, "ui://game_mah/mahHandXxx");
this.outs_original[i] = new Mah2DOut_Box(view.KW_OutNode.KW_Out_i, outArrow, "ui://game_mah/outXxxTier4", i);
this.combos_original[i] = new Mah2DCombo_Box(view.KW_ComboMah_i, "ui://game_mah/comboXxx", i);
this.hus_original[i] = new Mah2DHu_Box(view.KW_HuMah_i, outArrow, "ui://game_mah/huTierXxx", i);

// 自己 0 号位替换为玩法手牌控件
this.hands_original[0] = new {PlayKey}PlayerHandCards(view.KW_HandMah_0, view.KW_Ghost_Hand, "ui://game_mah/mahHandSelf", "ui://game_mah/FanPai");

// 牌桌中心（覆写 setDongFengSeat 实例方法）
this.deskCenter = new BaseMahDeskCenter(view.KW_DeskCent);
this.deskCenter.setDongFengSeat = function (dongFengSeat) { /* SC_PLAYER_LOCAL_SEAT_MAP3 点亮 KW_Light_i */ };

// 绑定 2DViewController
this._viewController.wall = this.wall;
this._viewController.deskCenter = this.deskCenter;
this._viewController.initController(GameInstController.inst.GameController as BaseMahController);
this._viewController.initSelfHand(selfHand);
```

## 4. 元件 ID

| 组件 | ID | 说明 |
| --- | --- | --- |
| 手牌区 | `KW_HandMah_i` | 4 座手牌 |
| 出牌区 | `KW_OutNode.KW_Out_i` | 4 座出牌 |
| 组合牌 | `KW_ComboMah_i` | 4 座碰/杠/吃 |
| 胡牌 | `KW_HuMah_i` | 4 座胡牌展示 |
| 牌墙 | `KW_WallNode`（wall0~3 / wallbg0~3） | 剩余牌墙 |
| 牌桌中心 | `KW_DeskCent`（`KW_Clock_Num`/`KW_Light_i`/`KW_ANI_DICE_0/1`） | 计时器/骰子/方位灯光 |
| 出牌箭头 | `KW_Out_Arrow` | 当前出牌指示 |
| 墙剩余数 | `KW_Wall_Num` | 挂到 `BaseMah2DViewController.mahNumText` |

## 5. 事件监听

- `ResetUI` → `resetUI`（隐藏 `KW_Out_Arrow`）
- `onPlayerCntChange` → `initWithPlayCnt`（2/3/4 人切换出牌位资源）
- `"BOX_SCMJ_onChangeMahWall"`（字符串事件）→ `onChangeMahWall`（牌墙显隐）

> 基类 `BaseMah2DViewController` 监听全部局内事件（见 `step/fw-step-view.md` §1.2）。

## 6. 禁止

- 禁止绕过 mahModule 自建 2D 牌控件（复用 `Mah2D*_Box`）
- 禁止自己新建 2D 包（复用 `game_mah` 共享包）
