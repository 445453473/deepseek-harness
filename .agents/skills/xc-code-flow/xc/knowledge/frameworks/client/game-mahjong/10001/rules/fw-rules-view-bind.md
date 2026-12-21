<!--
@xc.asset id: fw-rules-view-bind
@layer: meta
@stage: -
@profile: game-mahjong
@purpose: View 按钮点击与游戏事件的绑定边界
@consumers: design-detail-skill, task-skill, code-implement-skill
-->

# 客户端 View 绑定规则（按钮点击 vs 游戏事件）

> 约束 View 内两种绑定的边界，避免被框架自动绑定覆盖。
> View 完整结构、层序与元件命名见 `fgui/fw-fgui-guide.md`；命名规则见 `rules/fw-rules-naming.md`。

## 1. 边界

| 类型 | 绑定方式 | 位置 | handler 命名 |
| --- | --- | --- | --- |
| 游戏事件（协议下发 / 数据变化） | `@gf.listen(Event枚举)` | 方法装饰器 | 任意（如 `onPlayerUpdata`） |
| 按钮点击 | `this.addClick(组件, handler)` | `onUIBinded()` 内 | `_onXxx`（如 `_onHu`） |

- 禁止把按钮点击写成 `@gf.listen`
- 禁止用 `onBtnXxx` 命名按钮 handler

## 2. 原因（时序冲突）

框架 `@FguiView` 的 `processBtnEvent` 会自动把 `KW_BTN_Xxx` 绑到 `onBtnXxx`；`onUIBinded` 早于 `processBtnEvent` 执行，命名撞车会被自动绑定覆盖。handler 以 `_on` 开头时框架找不到 `onBtnHu`，即跳过自动绑定，手动绑定独享所有权。

## 3. 模板

```typescript
protected onUIBinded(): void {
    super.onUIBinded();
    const h = this.view.KW_Handler;
    this.addClick(h.KW_BTN_Hu, this._onHu.bind(this));
    this.addClick(h.KW_BTN_Peng, this._onPeng.bind(this));
}
```

- 需传参：`this.addClick(t, this._onXxx.bind(this, arg))`
- 多行/外部回调：`this.addClick(t, () => { ... })`

## 4. 例外

- GList 动态创建的 item，其绑定写在各自业务方法内，不在 `onUIBinded`
- `initUI` / `initBtnSkin` 内禁止写 `addClick`（`initBtnSkin` 只配皮肤）

## 5. 新界面的入口登记

计划里已有的界面名常量和入口 `initUI` 新增行必须写上。只建 View 类、不改入口，进局不会加载。批次、`strViewList` / `strDelayViewList` / `backView`、按需打开见 `step/fw-step-view.md` §10。`notLoading` 不代替名单登记。
