<!--
@xc.asset id: fw-fgui-view-back
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: FGUI BackView
@consumers: design-detail-skill, task-skill, code-implement-skill
-->

# FGUI · BackView（背景层）

> 总指南见 [fw-fgui-guide.md](fw-fgui-guide.md)。10001 模板 `XxxMahBackView`。

## 1. 装饰器

```typescript
@FguiView({
    name: "XxxMahBackView",
    layer: gf.ViewLayer.Base,
    bundle: ResBundle,
    packages: ["xxx_mah_back"],
    fguiObject: "XxxMahBackView",
    sortingOrder: FuiCommonGameViewSorting.Back,
    safeArea: false,
})
export class XxxMahBackView extends gf.mvc.UIController<FGUI_xxx_mah_back_XxxMahBackView_Declare> {
    initUI(): void { }
}
```

## 2. 要点

- **纯静态背景层**：`initUI()` 空实现，无任何初始化逻辑
- **无 `@gf.listen`**：不监听任何事件
- 每个玩法有自己的美术，包 `xxx_mah_back`

## 3. 禁止

- 禁止在 BackView 加业务逻辑（只承载背景美术）
- 禁止复用其他玩法背景包
