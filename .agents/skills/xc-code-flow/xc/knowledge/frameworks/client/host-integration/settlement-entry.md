# 结算入口接入

## 1. 入口挂载层
### 1.1 当前逻辑

- 所在文件：
  - `client/assets/lobby/scripts/hall/layer/common/LayoutItemListRoute.ts`
  - `client/assets/lobby/scripts/hall/layer/common/LayoutItemListPresenter.ts`
- 调用接口：
  - `canShowEntry()`
  - 活动主页打开接口
- 说明：
  - 结算页活动入口通过通用列表路由和 presenter 组织挂载。
  - 宿主先决定结算场景是否需要展示活动入口，再渲染入口项。

### 1.2 新活动接入
1. 实现活动入口可见性接口 `canShowEntry()`。
2. 在 `client/assets/lobby/scripts/hall/layer/common/LayoutItemListPresenter.ts` 增加结算入口挂载逻辑。
3. 在 `client/assets/lobby/scripts/hall/layer/common/LayoutItemListRoute.ts` 增加对应入口路由或列表配置。

## 2. 入口显示刷新层
### 2.1 当前逻辑

- 所在文件：
  - `client/assets/lobby/scripts/hall/layer/common/LayoutItemListPresenter.ts`
- 调用接口：
  - `canShowEntry()`
  - `hasRedPoint()`
  - `ON_UPDATE_INFO`
  - `ON_UPDATE_RED_POINT`
- 说明：
  - 结算入口显示、刷新和红点状态由列表 presenter 读取活动状态后统一更新。

### 2.2 新活动接入
1. 实现活动红点接口 `hasRedPoint()`。
2. 实现活动信息刷新事件 `ON_UPDATE_INFO`。
3. 实现活动红点刷新事件 `ON_UPDATE_RED_POINT`。
4. 在 `client/assets/lobby/scripts/hall/layer/common/LayoutItemListPresenter.ts` 接入新活动的显示与刷新逻辑。

## 3. 点击打开层
### 3.1 当前逻辑

- 所在文件：
  - `client/assets/lobby/scripts/hall/layer/common/LayoutItemListRoute.ts`
- 调用接口：
  - 活动主页打开接口
- 说明：
  - 结算入口点击后通过列表路由执行活动主页打开逻辑。

### 3.2 新活动接入
1. 实现活动主页打开接口。
2. 在 `client/assets/lobby/scripts/hall/layer/common/LayoutItemListRoute.ts` 绑定新活动点击打开逻辑。

## 4. FGUI 资源层
### 4.1 当前逻辑

- 所在文件：
  - `client/assets/{game}/layer/{ResultView}.ts`
  - `client/fgui/assets/{result_pkg}/`
  - `client/assets/{game}/fgui_uideclare/{result_pkg}/FGUI_{result_pkg}_{ResultView}.d.ts`
- 调用接口：
  - `FGUI_{result_pkg}_{ResultView}_Declare`
  - `FguiCompBindScript(...)`
- 说明：
  - 结算入口通常不是独立包，而是挂在结算页现有 FGUI 列表或容器里。
  - 结算页通过 `FguiCompBindScript(...)` 把 `LobbyActivityIconComp` 绑定进结算列表，实现活动入口复用。

### 4.2 新活动接入
1. 先确认当前游戏结算页复用的是哪一套结果页 FGUI 资源。
2. 如果结算页现有列表或容器已经可复用，优先在对应结算视图内补 `FguiCompBindScript(...)` 绑定逻辑，不新增独立入口包。
3. 如果结算页缺少可挂载节点，再在当前结果页 FGUI 资源中补充入口容器节点。
4. 生成并确认结算页对应的 `FGUI_*_Declare` 声明可被宿主代码使用。
5. 在具体结算视图文件中接入新增节点的取用与入口绑定逻辑。

## 5. 参考样例

- 结算视图样例：
  - `client/assets/20883/layer/ScmjResultView.ts`
- 结算声明样例：
  - `client/assets/42269/fgui_uideclare/box_scmj_result/FGUI_box_scmj_result_BoxScmjResultView.d.ts`
- 结果页资源样例：
  - `client/fgui/assets/box_room_result/`
  - `client/fgui/assets/box_room_total_result/`
