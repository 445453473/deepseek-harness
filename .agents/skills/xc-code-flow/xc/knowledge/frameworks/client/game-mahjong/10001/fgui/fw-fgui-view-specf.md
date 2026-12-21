# FGUI · SpecfView（Top 层 · 特殊面板）

> 总指南见 [fw-fgui-guide.md](fw-fgui-guide.md)。

## 1. 装饰器

```typescript
@FguiView({
    name: "XxxMahSpecfView",
    layer: gf.ViewLayer.Base,
    bundle: "fgui_lobby",
    packages: ["game_mah"],
    fguiObject: "Mah2DCheat",
    sortingOrder: FuiCommonGameViewSorting.Top,
    safeArea: false,
})
export class XxxMahSpecfView extends gf.mvc.UIController<FGUI_game_mah_Mah2DCheat_Declare> {
```

## 2. 做牌面板（10001 模板）

- **职责**：做牌（作弊/自定义手牌）界面，Top 层常驻
- 监听 `BaseMahGameEvent.SpecfData` → `onSpecfData`（刷新可做牌列表）
- 打开时机：Game 入口 `onSpecfPower`（收到 `SpecfPower` 权限）时 `uiFgui("XxxMahSpecfView").showFgui()`

## 3. 元件 ID

| 组件 | ID | 说明 |
| --- | --- | --- |
| 可选牌列表 | `KW_Cards` | list（`flow_hz` 布局），点击选牌 |
| 确认按钮 | `KW_BTN_CONFIRM` | title="确认"，收集牌值发送做牌 |
| 清空按钮 | `KW_BTN_CLEAR` | title="清空"，重选 |
| 做牌位置文本 | `KW_TxtPos` | "当前做牌位置：0" |

## 4. 交互

```typescript
protected onUIBinded(): void {
    super.onUIBinded();
    this.addClick(this.view.KW_BTN_CLEAR, this._onClear.bind(this));
    this.addClick(this.view.KW_BTN_CONFIRM, this._onSend.bind(this));
}

private _onClear(): void {
    this.onSpecfData(this._gameData.specfMah || []);
}

private _onSend(): void {
    const mahValues: number[] = [];
    const items = this.view.KW_Mahs_Send.children;
    for (const item of items) {
        mahValues.push(Mah2DBase_Box.getCardValue(item as unknown as CommonMahComp_Box));
    }
    this._mahController.sendSpecfHand(mahValues, this._gameData.specfLoaclSeat);
    this.close();
}
```

- `KW_Cards` 列表 item 的 `item.onClick` 在 `onSpecfData` 业务方法内动态绑定，不在 `onUIBinded` 里

## 5. 禁止

- 禁止 SpecfView 直写 GameData（读 gameData 刷新）
