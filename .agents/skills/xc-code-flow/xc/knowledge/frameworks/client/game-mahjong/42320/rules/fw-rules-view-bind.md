<!--
@xc.asset id: fw-rules-view-bind
@layer: fw
@stage: 3-design,4-code
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/rules/fw-rules-view-bind.md
@delta: override
@source: assets/42320/script/layer/**, assets/42320/script/config/HangzhouMahjongGameDefine.ts, fgui_game/fgui_game_42320/**
@purpose: 杭州麻将客户端按钮绑定、事件监听、列表交互的边界与禁止项
@consumers: client 3-design/4-code
-->

# View 绑定规则（按钮 / 事件 / 列表）

> 静态按钮用 `KW_BTN_Xxx` → `onBtnXxx` 自动绑定；动态列表项 / 运行时节点用 `addClick`。
> 自动绑定发生在 `onInitFguiRes`，晚于 `onUIBinded`；不要在 `onUIBinded` 里给同名按钮再绑一次。

## 1. 四种绑定

| 类型 | 写法 | 适用 | 现有例子 |
|---|---|---|---|
| 静态按钮 | `KW_BTN_Xxx` → `onBtnXxx` | `@FguiView` 根组件及静态子组件 | `onBtnChi/Peng/Gang/Hu/Guo/Guo2/Cancel/BaoTing` |
| 动态节点 | `this.addClick(node, handler)` | GList item、`createObject` 节点、复用节点 | Result 头像、流水；Main 吃多选选项 |
| 全局事件 | `@gf.listen(Event)` | 协议 / 数据变化驱动 UI | 各 View 的 `onPower` / `onUpdateJoker` |
| 控件回调 | `GList.on(CLICK_ITEM)`、`TOUCH_*` | 列表点击 / 触摸拖选 | Specf `KW_List`、GangGrpList |

## 2. 自动绑定规则

| 元件名 | 方法名 |
|---|---|
| `KW_BTN_Foo` | `onBtnFoo` |
| `KW_BTN_Foo_Bar` | `onBtnFooBar` |
| `KW_BTNS_Foo_0` | `onBtnsFoo`（最后一段作为参数） |
| `KW_CLOSE` | `onBtnClose`（继承同样生效） |

注意：

- 方法必须能在实例上访问；`private` 运行时通常可用，但不要用 `#private`。
- 只对视图树里已有的 `KW_BTN_*` 生效；动态列表行里的按钮不要依赖自动绑定。
- `KW_BTN_Guo_2`（回放）与 `KW_BTN_Guo2`（正式）都归一化为 `onBtnGuo2`；方法内要区分 `isHuiFang`。
- `KW_BTN_Qi_Fu_Gang` / `KW_BTN_Qi_Fu_Ting` 没有对应 `onBtn*`，当前不会自动绑定。

## 3. 动态节点

1. `itemRenderer` / `createObject` 后 `addClick`。
2. 复用节点前先 `clearClick()`，避免叠加前一次绑定的回调。
3. 列表销毁 / 关闭面板时解绑；不要在 `onDestroy` 访问已销毁节点。
4. 结果行 `ResultItem`、流水气泡、头像点击都属于这一类。

## 4. 事件监听

1. 在 `HangzhouMahjongGameEvent` / `HangzhouMahjongMahUIEvent` / `BaseMahGameEvent` 定义常量。
2. 派发方先写完整数据，再 dispatch。
3. 监听方 `@gf.listen(Event)`，只读 GameData 刷新 UI。
4. 基类监听不会自动继承；`HangzhouMahjongMahResultView` 必须同名转发基类的 5 个监听。

## 5. 落点与步骤

1. **新增静态按钮**：FGUI 加 `KW_BTN_Xxx` → View 写 `onBtnXxx` → 权限 / 显隐在 `onPower` 等数据监听里处理。
2. **新增动态按钮**：节点创建后 `addClick`；复用前 `clearClick`。
3. **新增事件监听**：先确认事件有派发方；再在 View 加 `@gf.listen`。
4. **控制器页切换**：`C_BtnState` 等直接 `selectedIndex`；不要混用 pageId。

## 6. 真相源

- `assets/42320/script/layer/HangzhouMahjongMahMainView.ts`
- `assets/42320/script/layer/HangzhouMahjongMahPlayerView.ts`
- `assets/42320/script/layer/HangzhouMahjongMahResultView.ts` / `comp/HangzhouMahjongMahResultMidInfoComp.ts`
- `assets/42320/script/layer/HangzhouMahjongMahSpecfView.ts`
- `assets/node_modules/kiwi/src/core/FguiView.ts`（自动绑定）
- `fgui_game/fgui_game_42320/assets/**/*.xml`
