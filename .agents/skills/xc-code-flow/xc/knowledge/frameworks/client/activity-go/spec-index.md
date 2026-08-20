# 客户端生成规范索引

## 1. 基础规范

- 涉及 UI 打开、关闭、`initUI`、按钮监听、列表实现、界面刷新时，读 [ui-code.md](modules/ui-code.md)
- 涉及 FGUI 包、`package.xml`、页面 XML、组件 XML 时，读 [fgui-create.md](modules/fgui-create.md)
- 涉及 `uideclare` `.d.ts` 描述文件生成时，读 [fgui-uideclare.md](modules/fgui-uideclare.md)
- 涉及 `dispatch`、`@gf.listen(...)`、页面刷新通知,消息发送接收时，读 [message.md](modules/message.md)
- 涉及活动协议发送、接收、模块协议封装时，读 [activity-protocol.md](modules/activity-protocol.md)
- 涉及 TS 文件名、类名（View/Module/Data/ViewProxy）、FGUI 包名、事件常量命名、活动目录结构时，读 [naming.md](modules/naming.md)
- 涉及新增或修改 `client/assets/**/*.ts` / `.tsx` 时，读 [eslint-typescript.md](modules/eslint-typescript.md)
- 涉及 `Module` 类结构、`Data` 类结构、三层分离（Module/Data/View）、`canShowEntry`、`hasRedPoint`、`openMainView`、`ON_UPDATE_*` 事件命名、必须实现哪些接口时，读 [module-arch.md](modules/module-arch.md)
- 涉及商品列表获取、商品 UI 渲染、发起支付、支付回调、到账通知时，读 [payment.md](modules/payment.md)

## 2. 宿主接入手册

- 大厅入口：读 [lobby-entry.md](../host-integration/lobby-entry.md)，其中已包含入口代码接入和 FGUI 资源接入
- 二级房入口：读 [room-entry.md](../host-integration/room-entry.md)
- 结算入口：读 [settlement-entry.md](../host-integration/settlement-entry.md)
- 强弹：读 [force-popup.md](../host-integration/force-popup.md)
- 红点：读 [red-dot.md](../host-integration/red-dot.md)

## 3. skill 使用方式

1. 先判断当前需求属于哪一类宿主能力。
2. 直接读取对应手册里的“当前逻辑”和“新活动接入”。
3. 根据手册给出的文件、接口和接入步骤，产出改动逻辑与真实改动文件。
4. 只有手册覆盖不到当前场景时，才在手册提到的宿主文件附近做最小化补充扫描。

## 4. 强弹特别说明

- 强弹默认按 `hall/popup/PopupController` 新体系理解和出技术方案。
- 只有文档明确说明当前场景仍在使用旧链路时，才回退到 `lobbyPopUpController`。
