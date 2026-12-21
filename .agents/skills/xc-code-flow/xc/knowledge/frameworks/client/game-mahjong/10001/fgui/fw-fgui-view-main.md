<!--
@xc.asset id: fw-fgui-view-main
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: FGUI MainView (operation bar)
@consumers: design-detail-skill, task-skill, code-implement-skill
-->

# FGUI · MainView（Main 层 · 操作条）

> 总指南见 [fw-fgui-guide.md](fw-fgui-guide.md)。10001 模板 `XxxMahMainView`。

## 1. 装饰器

```typescript
@FguiView({
    name: "XxxMahMainView",
    layer: gf.ViewLayer.Base,
    bundle: ResBundle,
    packages: ["xxx_mah_game"],
    fguiObject: "XxxMahMainView",
    sortingOrder: FuiCommonGameViewSorting.Main,
    safeArea: false,
})
export class XxxMahMainView extends gf.mvc.UIController<FGUI_xxx_mah_game_XxxMahMainView_Declare> {
```

## 2. 操作条按钮（`KW_Handler`）

| 按钮 | handler | 绑定写法 | 皮肤 |
| --- | --- | --- | --- |
| `KW_BTN_Hu` | `_onHu` → `sendHu` | `this.addClick(h.KW_BTN_Hu, this._onHu.bind(this))` | hu |
| `KW_BTN_Peng` | `_onPeng` → `changeToGangGrps` → `sendPung` | `this.addClick(h.KW_BTN_Peng, this._onPeng.bind(this))` | peng |
| `KW_BTN_Gang` | `_onGang` → `changeToGangGrps` → `sendKong` | `this.addClick(h.KW_BTN_Gang, this._onGang.bind(this))` | gan |
| `KW_BTN_Chi` | `_onChi` → `changeToGangGrps` → `sendChow` | `this.addClick(h.KW_BTN_Chi, this._onChi.bind(this))` | chi |
| `KW_BTN_Guo` | `_onGuo` → `sendCancel` | `this.addClick(h.KW_BTN_Guo, this._onGuo.bind(this))` | guo |
| `KW_BTN_Guo2` | `_onGuo2` → 过（无需发回） | `this.addClick(h.KW_BTN_Guo2, this._onGuo2.bind(this))` | guo |
| `KW_BTN_Ting` | `_onTing` → `sendTing` | `this.addClick(h.KW_BTN_Ting, this._onTing.bind(this))` | baotin |
| `KW_BTN_Cancle` | `_onCancle` → 返回主按钮组 | `this.addClick(h.KW_BTN_Cancle, this._onCancle.bind(this))` | quxiao |
| `KW_BTN_PGs` / `KW_GangGrps` | 主按钮组 / 吃碰杠多选组 | — | — |

> 皮肤在 `initBtnSkin()` 里配。

### 2.1 `onUIBinded` 示例

```typescript
protected onUIBinded(): void {
    super.onUIBinded();
    const h = this.view.KW_Handler;
    this.addClick(h.KW_BTN_Hu, this._onHu.bind(this));
    this.addClick(h.KW_BTN_Peng, this._onPeng.bind(this));
    this.addClick(h.KW_BTN_Gang, this._onGang.bind(this));
    this.addClick(h.KW_BTN_Chi, this._onChi.bind(this));
    this.addClick(h.KW_BTN_Guo, this._onGuo.bind(this));
    this.addClick(h.KW_BTN_Guo2, this._onGuo2.bind(this));
    this.addClick(h.KW_BTN_Ting, this._onTing.bind(this));
    this.addClick(h.KW_BTN_Cancle, this._onCancle.bind(this));
}
```

## 3. 其他元件 ID

| 组件 | ID | 说明 |
| --- | --- | --- |
| 听牌弹层 | `KW_Ting_Node`（`KW_HuNum` + `KW_Ting_List`） | 提牌时显示可听牌列表 |
| 杠多选弹层 | `KW_Handler.KW_GangGrpList` | 吃/碰/杠多选时弹出（`changeToGangGrps`） |
| 放大牌 | `KW_ShowCard_i` | 出牌后显示 1s 放大牌（`PlayOutStart`） |
| 胡按钮信息 | `KW_BTN_Hu.KW_HuInfo`（倍数）+ `KW_HuMah`（可胡牌） | `onPower` 时刷新 |
| 墙剩余数 | `KW_Wall_Num` | 挂到 `BaseMah2DViewController.mahNumText` |

## 4. 事件监听

- `ResetUI` → `resetUI`（隐藏按钮组/放大牌/听牌层）
- `onPlayerCntChange` → `initWithPlayCnt`（按人数映射 `KW_ShowCard_i`）
- `Power` → `onPower`（按 `curPower` 位运算显隐按钮）
- `PlayOutStart` / `PlayOutDown` → 出牌音效 + 放大牌
- `UserResult` → `onUserResult`（组装胡牌流水弹结算窗）

## 5. 禁止

- 禁止 View 直写 GameData（读 gameData 刷新 UI）
- 禁止在 MainView 直播音效（走 `{PlayKey}SoundController`）
