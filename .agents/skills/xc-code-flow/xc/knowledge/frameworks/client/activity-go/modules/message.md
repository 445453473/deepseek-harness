# 消息机制规范

约束 `dispatch` 发送与 `@gf.listen` 监听的标准写法。

---

## 一、View 监听模块数据更新

> Module 处理完协议后 dispatch，View 用 `@gf.listen` 接收并刷新 UI。

```ts
// ✅ 标准写法：监听方法只做 UI 刷新，数据读取委托给 Module
@gf.listen(AppMsgEventDefine.onUpdateAdRewardInfo)
private _refreshViewData(): void {
    if (this.view == null) return;
    const count = AdRewardModule.data.getCount();
    this.view.KW_MAIN_LAYER.KW_TEXT_CISHU.text = count + "次";
}
```

---

## 二、Module 处理协议后 dispatch

> 协议响应处理完成后，先更新 Data，再 dispatch 通知 View。

```ts
private async _handleLuckyWheelInfoResp(resp: ILuckyWheelGetInfoResp): Promise<void> {
    this._data.updateFromInfoResp(resp);                          // 1. 先更新 Data
    this.dispatch(AppMsgEventDefine.onUpdateLuckyTurnTableInfo);  // 2. 再通知 View
}
```

---

## 三、监听框架系统事件（字符串事件名）

> 监听宿主/框架抛出的非活动事件（如进入/退出房间），使用字符串事件名。

```ts
// 字符串事件名仅限仓库已有的系统事件，禁止自造
@gf.listen("OnFeedEnter")
private _onFeedEnter(): void {
    pfbm.uiFgui(FuiLobbyViewDefine.AcquisitionView).hideFgui();
}
```

---

## 四、禁止写法

- 禁止使用 `gf.Listen(...)` 大写形式，只用 `@gf.listen(...)`
- 禁止自造字符串事件名，字符串事件名必须来自仓库已有系统事件
- 禁止在监听回调里堆叠业务逻辑，回调只做 UI 刷新，数据更新由 Module 负责
- 禁止 View 直接承担数据更新职责，dispatch 由 Module 的 `_handle*` 方法负责
- 禁止在同一 View 里混用 `AppMsgEventDefine` 枚举和自造字符串事件

---

## 五、参考样例

|                      | 路径                                                                                         |
| -------------------- | -------------------------------------------------------------------------------------------- |
| View 监听样例        | `client/assets/lobby/scripts/ui/adReward/view/AdRewardView.ts`                 |
| Module dispatch 样例 | `client/assets/lobby/scripts/ui/luckyTurnTable/module/LuckyTurnTableModule.ts` |

---

## 六、历史经验

<!-- 填写格式：
### [活动名 / 时间]
- 问题：xxx
- 根因：xxx
- 结论：xxx（已升级为第 N 节约束）
-->
