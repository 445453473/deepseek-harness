# UI代码规范

约束 `ui/` 下 View 层的标准生成方式。

---

## 一、View 类标准骨架

> 每个活动 View 必须用 `@FguiView` 装饰，继承 `gf.mvc.UIController<TDeclare>`。

```ts
@FguiView({
    layer: gf.ViewLayer.Pop,
    bundle: FuiCommonViewDefine.FguiPackageLobby,
    packages: [FuiCommonViewDefine.PackageCommon, FuiCommonViewDefine.PackageLobbyAdReward],
    hideSceneNode: false,
    cachable: true,
})
export class XxxView extends gf.mvc.UIController<FGUI_xxx_Declare> {
    initUI(): void {}

    protected onUIBinded(): void {
        // 按钮监听、列表初始化、首次刷新分三步，不堆一起
        this.addClick(this.view.KW_MAIN.KW_BTN_CLOSE, this._onClickClose);
        this._initRewardList();
        this._refreshViewData();
    }

    onUnUIBinded(): void {}
}
```

---

## 二、按钮监听绑定

> 按钮监听**必须**使用 `this.addClick(node, handler)`，禁止直接赋值 `._onClick`。

```ts
// ✅ 正确：在 onUIBinded 中用 addClick 注册
protected onUIBinded(): void {
    this.addClick(this.view.KW_BTN_CLOSE, this._onClickClose);
    this.addClick(this.view.KW_BTN_RULE, this._onClickRule);
    this.addClick(this.view.KW_BTN_MAIN, this._onClickMain);
}

// ❌ 禁止：直接赋值 _onClick
private _bindBtnListeners(): void {
    this.view.KW_BTN_CLOSE._onClick = this._onClickClose.bind(this); // ❌
}

// ❌ 禁止：在 initUI 里调 _bindBtnListeners，绕开 onUIBinded
initUI(): void {
    this._bindBtnListeners(); // ❌ 应在 onUIBinded 中注册
}
```

关键约束：
- 注册点固定在 `onUIBinded()`，不得移至 `initUI()` 或其他方法
- handler 不需要 `.bind(this)`，框架已处理上下文
- 禁止封装 `_bindBtnListeners()` 之类的中间方法，直接在 `onUIBinded` 逐行注册

---

## 三、按钮与打开其他 UI

> 关闭当前页用 `this.close()`，打开其他页用 `pfbm.uiFgui(...).showFgui()`。

```ts
private _onClickClose(): void {
    this.close(); // 禁止用 this.hideFgui()
}

private _onClickOpenOther(): void {
    pfbm.uiFgui(FuiCommonViewDefine.AdDescriptionView).showFgui();
}
```

---

## 四、列表初始化

> `itemProvider` 和 `itemRenderer` 分别处理类型和渲染，不合并。

```ts
private _initRewardList(): void {
    const list = this.view.KW_MAIN.KW_LIST_ITEM;
    list.itemProvider = (index: number) => {
        return index === 0 ? this._rewardBigItemUrl : this._rewardSmallItemUrl;
    };
    list.itemRenderer = (index: number, item: fgui.GObject) => {
        this._renderRewardListItem(index, item);
    };
}
```

---

## 五、数据刷新

> 刷新方法挂 `@gf.listen`，方法体只做 UI 赋值，数据读取委托 Module。

```ts
@gf.listen(AppMsgEventDefine.onUpdateEndlessGiftInfo)
private _refreshViewData(): void {
    if (this.view == null) return; // 防止 view 已销毁时响应事件
    const viewData = EndlessGiftModule.instance.getViewData();
    this._applyViewData(viewData);
}
```

---

## 六、禁止写法

- 禁止使用 `@gf.view(...)` 装饰器，统一用 `@FguiView(...)`
- 禁止 `extends gf.UIController`，必须用 `gf.mvc.UIController<TDeclare>`
- 禁止 `@FguiView` 只写 `layer`、`bundle`，缺少 `packages`、`hideSceneNode`、`cachable`
- 禁止用 `this.hideFgui()` 关闭当前页，用 `this.close()`
- 禁止绕开 `pfbm.uiFgui(...).showFgui()` 自创打开 UI 入口
- 禁止使用 `._onClick = handler.bind(this)` 赋值方式注册按钮，必须用 `this.addClick(node, handler)`
- 禁止将按钮注册封装进 `_bindBtnListeners()` 等中间方法再从 `initUI()` 调用，必须直接在 `onUIBinded()` 中逐行 `addClick`
- 禁止把按钮监听、列表初始化、数据刷新全堆进 `onUIBinded`
- 禁止使用未经验证的节点路径（`this.view?.KW_BTN_MAIN` 这类猜测式字段）
- 禁止保留 TODO 占位或"根据实际节点名补齐"类注释

---

## 七、参考样例

| | 路径 |
|---|---|
| View 完整样例 | `client/assets/lobby/scripts/ui/endlessGift/view/EndlessGiftView.ts` |
| 列表样例 | `client/assets/lobby/scripts/ui/adReward/view/AdRewardView.ts` |

---

## 八、历史经验

<!-- 填写格式：
### [活动名 / 时间]
- 问题：xxx
- 根因：xxx
- 结论：xxx（已升级为第 N 节约束）
-->

- 问题：生成的 View 使用 `._onClick = handler.bind(this)` 注册按钮，并封装进 `_bindBtnListeners()` 从 `initUI()` 调用，而非 `this.addClick()`
- 根因：规范中 `addClick` 用法只在代码骨架注释里体现，无专节说明；AI 生成时参考了错误的注册模式
- 结论：已升级为第二节约束 + 第六节禁止写法第1、2条
