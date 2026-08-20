# 红点接入

## 1. 大厅入口层
### 1.1 当前逻辑

- 所在文件：
  - `client/assets/lobby/scripts/hall/layer/lobby/LobbyActivityIconComp.ts`
- 调用接口：
  - `hasRedPoint()`
  - `onUpdate{ActivityName}RedPoint`（小驼峰，如 `onUpdateFirstChargeRedPoint`）
- 说明：
  - 大厅入口红点由入口宿主组件消费活动红点状态并刷新显示。

### 1.2 新活动接入
1. 在活动的 `XxxDefine.ts` 枚举中声明 `onUpdate{ActivityName}RedPoint`（禁止使用 `ON_UPDATE_XXX` 全大写下划线风格）。
2. 在 `client/assets/lobby/scripts/hall/layer/lobby/LobbyActivityIconComp.ts` 用 `@gf.listen` 绑定该事件。
3. 在活动文档中冻结红点业务规则。

## 2. 二级房入口层
### 2.1 当前逻辑

- 所在文件：
  - `client/assets/lobby/scripts/hall/layer/lobby/LobbyRoomActivityView.ts`
  - `client/assets/lobby/scripts/hall/layer/common/LayoutItemListRoute.ts`
- 调用接口：
  - `hasRedPoint()`
  - `onUpdate{ActivityName}RedPoint`（小驼峰，如 `onUpdateFirstChargeRedPoint`）
- 说明：
  - 二级房入口红点由房间活动入口宿主消费活动红点状态。

### 2.2 新活动接入
1. 在活动的 `XxxDefine.ts` 枚举中声明 `onUpdate{ActivityName}RedPoint`（禁止使用 `ON_UPDATE_XXX` 全大写下划线风格）。
2. 在 `client/assets/lobby/scripts/hall/layer/lobby/LobbyRoomActivityView.ts` 用 `@gf.listen` 绑定该事件。
3. 如果房间入口走统一路由，在 `client/assets/lobby/scripts/hall/layer/common/LayoutItemListRoute.ts` 增加对应入口红点接入。

## 3. 宿主控制层
### 3.1 当前逻辑

- 所在文件：
  - `client/assets/lobby/scripts/hall/controller/activity/lobbyRedTipsController.ts`
  - `client/assets/lobby/scripts/hall/controller/activity/activityController.ts`
- 调用接口：
  - `hasRedPoint()`
  - `onUpdate{ActivityName}RedPoint`（小驼峰）
  - 宿主刷新接口
- 说明：
  - 宿主统一红点控制逻辑和活动侧红点状态管理在这一层接入。

### 3.2 新活动接入
1. 如果活动只需要入口红点，复用入口层接入即可。
2. 如果活动需要宿主统一红点控制，在 `lobbyRedTipsController.ts` 或 `activityController.ts` 增加该活动的红点接入逻辑。
3. 让宿主刷新逻辑能消费活动的 `hasRedPoint()` 和 `onUpdate{ActivityName}RedPoint`。

## 4. FGUI 资源层
### 4.1 当前逻辑

- 所在文件：
  - `client/fgui/assets/common/components/ComRedPoint.xml`
  - `client/fgui/assets/common/package.xml`
  - `client/assets/lobby/scripts/hall/config/GameLayoutConfig.ts`
  - `client/assets/lobby/scripts/hall/layer/common/LayoutItemListPresenter.ts`
- 调用接口：
  - `FGUI_common_ComRedPoint_Declare`
  - `C_Redpoint`
  - `KW_RED`
  - `KW_REDPOINT`
- 说明：
  - 宿主红点大多复用通用组件 `ComRedPoint.xml`。
  - 页面侧通常通过 `KW_RED`、`KW_REDPOINT` 或 `C_Redpoint` controller 控制红点显隐或样式。
  - 通用列表入口场景由 `LayoutItemListPresenter.ts` 统一消费红点组件状态。

### 4.2 新活动接入
1. 如果现有入口节点已经带 `KW_RED` 或 `C_Redpoint`，优先复用现有红点节点，不新增资源。
2. 如果当前宿主页面没有红点节点，在对应 FGUI XML 中挂入 `ComRedPoint.xml` 组件。
3. 生成并确认 `FGUI_common_ComRedPoint_Declare` 或页面对应声明可被宿主代码使用。
4. 在宿主 TS 代码里接入 `KW_RED`、`KW_REDPOINT` 或 `C_Redpoint` 的状态更新逻辑。
5. 如果是列表型入口，优先在 `LayoutItemListPresenter.ts` 现有红点链路上接入，不单独新写一套展示逻辑。

## 5. 参考样例

- 大厅入口红点样例：
  - `client/assets/lobby/scripts/hall/layer/lobby/LobbyActivityIconComp.ts`
- 二级房入口红点样例：
  - `client/assets/lobby/scripts/hall/layer/lobby/LobbyRoomActivityView.ts`
- 宿主控制样例：
  - `client/assets/lobby/scripts/hall/controller/activity/lobbyRedTipsController.ts`
  - `client/assets/lobby/scripts/hall/controller/activity/activityController.ts`
- FGUI 资源样例：
  - `client/fgui/assets/common/components/ComRedPoint.xml`
  - `client/assets/lobby/scripts/hall/config/GameLayoutConfig.ts`
