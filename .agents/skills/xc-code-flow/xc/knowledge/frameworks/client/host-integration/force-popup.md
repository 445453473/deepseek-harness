# 强弹接入

## 1. 场景入口层
### 1.1 当前逻辑

- 所在文件：
  - `client/assets/lobby/scripts/hall/controller/gameEnd/gameEndPopController.ts`
  - `client/assets/lobby/scripts/hall/controller/lobbyRoomController.ts`
- 调用接口：
  - `PopupController.getImpl().tryBegin(SceneType.xxx)`
- 说明：
  - 宿主先按业务场景触发弹窗系统。
  - 不同场景传入不同 `SceneType`。

### 1.2 新活动接入
1. 确认活动强弹应该挂在哪个业务场景下。
2. 如果现有宿主文件已经调用 `PopupController.getImpl().tryBegin(SceneType.xxx)`，则复用该场景入口。
3. 如果现有宿主文件没有对应场景入口，再在宿主文件增加 `PopupController.getImpl().tryBegin(SceneType.xxx)` 调用。

## 2. 配置层
### 2.1 当前逻辑

- 所在文件：
  - `client/assets/lobby/scripts/hall/popup/PopupConfig.ts`
  - `client/assets/lobby/scripts/hall/popup/PopupData.ts`
  - `client/assets/lobby/scripts/hall/popup/popupController.ts`
- 调用接口：
  - `SceneType`
  - `PopupType`
  - `getConfigByScene(sceneType)`
  - `initPopupConfig()`
- 说明：
  - `PopupConfig.ts` 定义场景类型和弹窗类型。
  - `PopupData.ts` 根据场景配置和弹窗配置组装当前场景弹窗队列。
  - `popupController.ts` 启动并消费这条队列。

### 2.2 新活动接入
1. 在 `client/assets/lobby/scripts/hall/popup/PopupConfig.ts` 增加新的 `PopupType`。
2. 如果当前活动需要新的宿主触发场景，在同文件增加新的 `SceneType`。
3. 在弹窗配置来源中增加该活动的场景配置和弹窗配置，使活动 `PopupType` 能进入目标 `SceneType` 的弹窗队列。

## 3. 代理层
### 3.1 当前逻辑

- 所在文件：
  - `client/assets/lobby/scripts/hall/popup/PopupViewProxyBase.ts`
  - `client/assets/lobby/scripts/hall/popup/viewProxy/`
- 调用接口：
  - `@PopupProxy(PopupType.xxx)`
  - `canShow()`
  - `PopupProxyMap`
  - `hook()`
- 说明：
  - 每个强弹类型通过代理类注册。
  - `PopupController` 根据 `PopupType` 找到代理类。
  - `canShow()` 决定当前弹窗是否可弹。

### 3.2 新活动接入
1. 在 `client/assets/lobby/scripts/hall/popup/viewProxy/` 新增 `XxxViewProxy.ts`。
2. 在代理类上使用 `@PopupProxy(PopupType.xxx)` 注册。
3. 在代理类中设置 `VIEW_NAME`。
4. 在代理类中实现 `canShow()`，调用活动模块的数据读取接口。
5. 如果页面存在“点击后跳业务页/中断续弹”的动作，在代理类中实现 `hook()`。

## 4. 页面层
### 4.1 当前逻辑

- 所在文件：
  - `client/assets/lobby/scripts/hall/popup/PopupViewProxyBase.ts`
  - `client/assets/lobby/scripts/hall/{activity}/`
- 调用接口：
  - `show()`
  - `onClose()`
  - `onJump()`
  - 活动模块数据读取接口
- 说明：
  - 基类统一负责显示页面、关闭续链和跳转中断。
  - 活动页面自身只负责页面展示和交互。
  - 活动模块负责页面所需数据读取。

### 4.2 新活动接入
1. 实现活动页面 `View`。
2. 实现活动模块 `Module`。
3. 在活动模块中提供代理层 `canShow()` 需要的数据读取接口。
4. 如果页面关闭后需要续弹，保持默认关闭链路。
5. 如果页面点击按钮后需要跳转并中断续弹，在代理层调用 `onJump()`。

## 5. FGUI 资源层
### 5.1 当前逻辑

- 所在文件：
  - `client/fgui/assets/{popup_pkg}/package.xml`
  - `client/assets/lobby/scripts/hall/{activity}/{PopupView}.ts`
  - `client/assets/lobby/scripts/hall/config/FuiLobbyViewDefine.ts`
- 调用接口：
  - `FGUI_{popup_pkg}_{PopupView}_Declare`
  - `FuiLobbyViewDefine.{PopupView}`
- 说明：
  - PopupController 新体系的调度层不依赖 FGUI，但每个具体强弹页面仍然有自己的 FGUI 包和页面声明。
  - 页面层通过 `FuiLobbyViewDefine` 暴露视图名，再由代理层和宿主调度层消费。

### 5.2 新活动接入
1. 为新强弹准备独立的 FGUI 包，并在对应 `package.xml` 注册页面资源。
2. 生成并确认页面对应的 `FGUI_*_Declare` 声明可被页面 View 使用。
3. 在 `FuiLobbyViewDefine.ts` 增加新强弹页面名常量。
4. 在活动 `View` 中使用对应的 `FGUI_*_Declare` 声明接入页面节点。
5. 在代理层把 `VIEW_NAME` 指向新页面的 `FuiLobbyViewDefine` 常量。

## 6. 参考样例

- Popup 代理样例：
  - `client/assets/lobby/scripts/hall/popup/viewProxy/DaySaleChargeViewProxy.ts`
- Popup 页面样例：
  - `client/assets/lobby/scripts/hall/daySale/DaySaleChargeView.ts`
- Popup 模块样例：
  - `client/assets/lobby/scripts/hall/daySale/DaySaleChargeModule.ts`
- Popup FGUI 包样例：
  - `client/fgui/assets/lobby_daySaleCharge/package.xml`
