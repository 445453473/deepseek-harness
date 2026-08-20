# 二级房入口接入

## 1. 入口挂载层
### 1.1 当前逻辑

- 所在文件：
  - `client/assets/lobby/scripts/hall/layer/lobby/LobbyRoomActivityView.ts`
  - `client/assets/lobby/scripts/hall/layer/common/LayoutItemListRoute.ts`
- 调用接口：
  - `canShowEntry()`
  - 活动主页打开接口
- 说明：
  - 二级房活动入口挂在房间活动区域组件上。
  - 入口列表或路由组织仍由 `LayoutItemListRoute.ts` 管理。

### 1.2 新活动接入
1. 实现活动入口可见性接口 `canShowEntry()`。
2. 在 `client/assets/lobby/scripts/hall/layer/lobby/LobbyRoomActivityView.ts` 增加二级房入口挂载逻辑。
3. 在 `client/assets/lobby/scripts/hall/layer/common/LayoutItemListRoute.ts` 增加对应入口路由或列表配置。

## 2. 入口显示刷新层
### 2.1 当前逻辑

- 所在文件：
  - `client/assets/lobby/scripts/hall/layer/lobby/LobbyRoomActivityView.ts`
  - `client/assets/lobby/scripts/hall/layer/common/LayoutItemListPresenter.ts`
- 调用接口：
  - `canShowEntry()`
  - `hasRedPoint()`
  - `ON_UPDATE_INFO`
  - `ON_UPDATE_RED_POINT`
- 说明：
  - 二级房入口的显隐、排序和刷新由房间活动视图与列表 presenter 协同处理。
  - 红点展示依赖活动模块提供的红点接口和刷新事件。

### 2.2 新活动接入
1. 实现活动红点接口 `hasRedPoint()`。
2. 实现活动信息刷新事件 `ON_UPDATE_INFO`。
3. 实现活动红点刷新事件 `ON_UPDATE_RED_POINT`。
4. 在 `client/assets/lobby/scripts/hall/layer/lobby/LobbyRoomActivityView.ts` 接入新活动的显示与刷新逻辑。

## 3. 点击打开层
### 3.1 当前逻辑

- 所在文件：
  - `client/assets/lobby/scripts/hall/layer/lobby/LobbyRoomActivityView.ts`
- 调用接口：
  - 活动主页打开接口
- 说明：
  - 二级房入口点击后由房间活动视图执行活动主页打开逻辑。

### 3.2 新活动接入
1. 实现活动主页打开接口。
2. 在 `client/assets/lobby/scripts/hall/layer/lobby/LobbyRoomActivityView.ts` 绑定新活动点击打开逻辑。

## 4. FGUI 资源层
### 4.1 当前逻辑

- 所在文件：
  - `client/fgui/assets/lobby_room/package.xml`
  - `client/fgui/assets/lobby_room/components/RoomBottomLayer.xml`
  - `client/assets/lobby/scripts/hall/layer/lobby/LobbyRoomActivityView.ts`
  - `client/assets/lobby/scripts/hall/layer/lobby/LobbyRoomView.ts`
- 调用接口：
  - `FGUI_lobby_room_LobbyRoomActivityView_Declare`
  - `FguiCompBind(...)`
- 说明：
  - 二级房入口组件资源定义在 `lobby_room` 包内。
  - `RoomBottomLayer.xml` 负责把 `LobbyRoomActivityView.xml` 挂到房间底部区域。
  - 宿主 TS 代码通过 `FGUI_lobby_room_LobbyRoomActivityView_Declare` 和 `FguiCompBind(...)` 消费二级房入口组件。

### 4.2 新活动接入
1. 如果需要新增二级房入口节点或样式，在 `client/fgui/assets/lobby_room/package.xml` 对应包下补充资源。
2. 如果需要调整二级房入口容器结构，在 `client/fgui/assets/lobby_room/components/RoomBottomLayer.xml` 修改挂载节点。
3. 生成并确认 `FGUI_lobby_room_LobbyRoomActivityView_Declare` 可被宿主代码使用。
4. 在 `client/assets/lobby/scripts/hall/layer/lobby/LobbyRoomActivityView.ts` 接入新增节点的取用逻辑。
5. 在 `client/assets/lobby/scripts/hall/layer/lobby/LobbyRoomView.ts` 保持或补充 `FguiCompBind(...)` 绑定链路。

## 5. 参考样例

- 入口组件样例：
  - `client/assets/lobby/scripts/hall/layer/lobby/LobbyRoomActivityView.ts`
- 房间视图样例：
  - `client/assets/lobby/scripts/hall/layer/lobby/LobbyRoomView.ts`
- 路由样例：
  - `client/assets/lobby/scripts/hall/layer/common/LayoutItemListRoute.ts`
- FGUI 资源样例：
  - `client/fgui/assets/lobby_room/package.xml`
  - `client/fgui/assets/lobby_room/components/RoomBottomLayer.xml`
