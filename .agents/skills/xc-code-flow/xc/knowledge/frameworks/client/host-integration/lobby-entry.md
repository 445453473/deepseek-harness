# 大厅入口接入

## 1. 入口挂载层
### 1.1 当前逻辑

- 所在文件：
  - `client/assets/lobby/scripts/hall/layer/lobby/LobbyActivityIconComp.ts`
  - `client/assets/lobby/scripts/hall/layer/common/LayoutItemListRoute.ts`
- 调用接口：
  - `canShowEntry()`
  - 活动主页打开接口
- 说明：
  - 大厅活动入口组件在宿主大厅区域挂载。
  - 入口列表或路由关系由 `LayoutItemListRoute.ts` 统一组织。

### 1.2 新活动接入
1. 实现活动入口可见性接口 `canShowEntry()`。
2. 在 `client/assets/lobby/scripts/hall/layer/lobby/LobbyActivityIconComp.ts` 增加活动入口挂载逻辑。
3. 在 `client/assets/lobby/scripts/hall/layer/common/LayoutItemListRoute.ts` 增加对应入口路由或列表配置。

## 2. 入口显示刷新层
### 2.1 当前逻辑

- 所在文件：
  - `client/assets/lobby/scripts/hall/layer/lobby/LobbyActivityIconComp.ts`
  - `client/assets/lobby/scripts/hall/layer/lobby/LobbyActivityView.ts`
- 调用接口：
  - `canShowEntry()`
  - `hasRedPoint()`
  - `ON_UPDATE_INFO`
  - `ON_UPDATE_RED_POINT`
- 说明：
  - 大厅入口是否显示由入口组件读取活动状态后决定。
  - 红点和活动信息刷新依赖活动模块抛出的更新事件。

### 2.2 新活动接入
1. 实现活动红点接口 `hasRedPoint()`。
2. 实现活动信息刷新事件 `ON_UPDATE_INFO`。
3. 实现活动红点刷新事件 `ON_UPDATE_RED_POINT`。
4. 在 `client/assets/lobby/scripts/hall/layer/lobby/LobbyActivityIconComp.ts` 接入新活动的显示与刷新逻辑。

## 3. 点击打开层
### 3.1 当前逻辑

- 所在文件：
  - `client/assets/lobby/scripts/hall/layer/lobby/LobbyActivityIconComp.ts`
- 调用接口：
  - 活动主页打开接口
- 说明：
  - 大厅入口点击后由宿主入口组件调用活动主页打开逻辑。

### 3.2 新活动接入
1. 实现活动主页打开接口。
2. 在 `client/assets/lobby/scripts/hall/layer/lobby/LobbyActivityIconComp.ts` 绑定新活动点击打开逻辑。

## 4. FGUI 资源层
### 4.1 当前逻辑

- 所在文件：
  - `client/fgui/assets/lobby_activity/package.xml`
  - `client/fgui/assets/lobby_activity/LobbyActivityView.xml`
  - `client/assets/lobby/scripts/hall/layer/lobby/LobbyActivityView.ts`
  - `client/assets/{game}/fgui_uideclare/`
- 调用接口：
  - `FGUI_*_Declare`
  - `FguiCompBindScript(...)`
- 说明：
  - 大厅活动入口相关的宿主界面资源在 `lobby_activity` 包内维护。
  - 宿主 TS 代码通过 `FGUI_*_Declare` 和入口视图脚本消费 FGUI 结构。
  - 结算等场景如果复用大厅入口组件，也会通过 `FguiCompBindScript(...)` 挂接 `LobbyActivityIconComp`。

### 4.2 新活动接入
1. 在 `client/fgui/assets/lobby_activity/package.xml` 对应包下新增该活动入口所需的样式、节点和资源定义。
2. 在 `client/fgui/assets/lobby_activity/LobbyActivityView.xml` 增加该活动入口对应的容器结构和节点定义。
3. 生成并确认对应 `FGUI_*_Declare` 声明可被宿主代码使用。
4. 在 `client/assets/lobby/scripts/hall/layer/lobby/LobbyActivityView.ts` 接入新增节点的取用逻辑。
5. 在 `client/assets/lobby/scripts/hall/layer/lobby/LobbyActivityIconComp.ts` 绑定新增入口资源与宿主入口逻辑。

## 5. 参考样例

- 入口组件样例：
  - `client/assets/lobby/scripts/hall/layer/lobby/LobbyActivityIconComp.ts`
- 入口视图样例：
  - `client/assets/lobby/scripts/hall/layer/lobby/LobbyActivityView.ts`
- 路由样例：
  - `client/assets/lobby/scripts/hall/layer/common/LayoutItemListRoute.ts`
- FGUI 资源样例：
  - `client/fgui/assets/lobby_activity/package.xml`
  - `client/fgui/assets/lobby_activity/LobbyActivityView.xml`
