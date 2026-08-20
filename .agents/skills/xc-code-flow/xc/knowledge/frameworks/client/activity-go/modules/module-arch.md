# 模块架构规范

活动模块三层分离：`Module`（协议 + 业务逻辑）、`Data`（状态 + 业务判断）、`View`（UI）。

---

## 一、目录结构

```text
client/assets/lobby/scripts/ui/{activityName}/
├── module/XxxModule.ts
├── data/XxxData.ts
└── view/XxxView.ts
```

> 简单活动可放 `hall/{activityName}/`，但 Module/View 必须分离。

---

## 二、Module 标准骨架

```ts
@gf.module({ name: "XxxModule", autoCreate: true })
export class XxxModule extends gf.ModuleBase {

    // 单例
    public static get instance(): XxxModule {
        return gf.ModuleManager.instance.getModule(XxxModule) as XxxModule;
    }
    public static get data(): XxxData {
        return XxxModule.instance._data;
    }

    private _data: XxxData = new XxxData();

    @gf.init
    public init(): void {
        this._data.init();
        this.reqXxxInfo();
    }

    // ── 宿主接入接口（必须实现）────────────────────────
    public canShowEntry(): boolean { return this._data.canShow(); }
    public hasRedPoint(): boolean  { return this._data.getEntryRed(); }
    public openMainView(): void    { pfbm.uiFgui(FuiLobbyViewDefine.XxxView).showFgui(); }

    // ── 协议封装 ────────────────────────────────────────
    public reqXxxInfo(callback?: () => void): void {
        const param = { cmd: "XxxGetInfo" };
        this._reqAgActivitySvrInfo(JSON.stringify(param), (p: string) => {
            const resp = JSON.parse(p) as IXxxInfoResp;
            if (resp.code !== 0) { this._log.error("reqXxxInfo err", resp); return; }
            void this._handleXxxInfoResp(resp, callback);
        });
    }

    private async _handleXxxInfoResp(resp: IXxxInfoResp, callback?: () => void): Promise<void> {
        this._data.updateFromInfoResp(resp);              // 1. 更新 Data
        callback?.();
        this.dispatch(AppMsgEventDefine.onUpdateXxxInfo); // 2. 通知 View
    }
}
```

---

## 三、Data 标准骨架

```ts
export class XxxData {

    private _info: IXxxInfo | null = null;
    private _entryRed: boolean = false;

    public init(): void {
        this._info = null;
        this._entryRed = false;
    }

    // 每个协议响应对应一个 updateFrom* 方法
    public updateFromInfoResp(resp: IXxxInfoResp): void {
        this._info = resp.info;
        this._entryRed = this._calcEntryRed();
    }

    // 宿主接入接口所需的判断（委托给 Module 暴露）
    public canShow(): boolean    { return this._info?.isOpen ?? false; }
    public getEntryRed(): boolean { return this._entryRed; }

    // View 所需聚合数据（可选，复杂场景用）
    public getViewData(): IXxxViewData { return { ... }; }

    public clearRuntimeData(): void { this.init(); }

    private _calcEntryRed(): boolean { return false; }
}
```

---

## 四、数据流

```
宿主触发
  └─ Module.reqXxxInfo()
       └─ _handleXxxInfoResp()
            ├─ Data.updateFromInfoResp()       ← 状态更新
            └─ dispatch(onUpdateXxxInfo)        ← 通知刷新
                  └─ View @gf.listen → _refreshViewData()
                              └─ XxxModule.data.getViewData()
```

---

## 五、外部调用规范

View / 其他 Module 通过 Module 静态入口访问，**不直接持有 Data 实例**。

```ts
// 读取聚合数据
const viewData = XxxModule.instance.getViewData();

// 读取单个状态（通过 Module.data 代理 Data getter）
const count = XxxModule.data.getCount();

// 触发协议
XxxModule.instance.reqXxxAward();

// 监听数据更新，事件由 Module._handleXxxResp 内 dispatch 触发
@gf.listen(AppMsgEventDefine.onUpdateXxxInfo)
private _refreshViewData(): void {
    const viewData = XxxModule.instance.getViewData();
    // ...渲染 UI
}
```

---

## 六、必须实现的接口清单

| 层 | 方法 | 说明 |
|---|---|---|
| Module | `canShowEntry(): boolean` | 宿主入口可见性，委托 Data |
| Module | `hasRedPoint(): boolean` | 宿主红点状态，委托 Data |
| Module | `openMainView(): void` | 宿主点击打开主页 |
| Module | `@gf.init init()` | 初始化 Data + 首次拉数据 |
| Data | `init()` | 重置运行时字段 |
| Data | `updateFrom*(resp)` | 每个协议响应一个方法 |
| Data | `canShow(): boolean` | 入口是否显示 |
| Data | `getEntryRed(): boolean` | 红点是否显示 |

**可选接口**（按需实现）：`canShowPopup()`、`getViewData()`、`clearRuntimeData()`

---

## 七、事件命名规范

统一在 `AppMsgEventDefine` 中声明，命名规则：

| 用途 | 规则 | 示例 |
|---|---|---|
| View 数据刷新 | `onUpdate{模块名}Info` | `onUpdateEndlessGiftInfo` |
| 红点刷新 | `onUpdate{模块名}RedPoint` | `onUpdateEndlessGiftRedPoint` |
| 入口显隐 | `onShow{模块名}Icon` | `onShowEndlessGiftIcon` |
| 操作结果 | `onUpdate{模块名}{操作名}` | `onUpdateLuckyTurnTableDraw` |

---

## 八、禁止写法

- 字段归属规则：
  - `Data persistent`：活动可渲染状态、协议快照、红点、奖励领取状态、商品信息、价格展示数据，必须放 Data 层并提供 getter/setter 或 updateFrom*。
  - `Module transient`：支付中商品引用、timer、polling count、临时 callback 等流程态，可以放 Module，但不得作为 View 渲染数据源。
  - `View local`：按钮 loading、临时选中态、动画状态，只能影响当前 View。
  - `Config`：静态配置、shopId/goodsId、常量映射，必须放配置或 Define。
- Module 直接持有业务数据字段（`private _count`），应放 Data 层
- Module 直接持有商品信息、协议状态快照、红点、领取状态、价格字符串等 `Data persistent` 字段
- Data 执行 `dispatch` 或持有 Module 引用
- View 直接调用 `connect.send(...)`、构造 protobuf request message，或解码 protobuf response message；协议编解码应收敛在 Controller/Model 的服务端访问方法中。
- `updateFrom*` 方法内触发副作用（dispatch、UI 操作）
- Module/Data/View 三层逻辑写进同一文件
- 自创字符串事件名绕过 `AppMsgEventDefine`

---

## 九、参考样例

| | 路径 |
|---|---|
| Module | `client/assets/lobby/scripts/ui/endlessGift/module/EndlessGiftModule.ts` |
| Module（含协议）| `client/assets/lobby/scripts/ui/luckyTurnTable/module/LuckyTurnTableModule.ts` |
| Data | `client/assets/lobby/scripts/ui/endlessGift/data/EndlessGiftData.ts` |
| Data（多协议）| `client/assets/lobby/scripts/ui/luckyTurnTable/data/LuckyTurnTableData.ts` |

---

## 十、历史经验

<!-- 填写格式：
### [活动名 / 时间]
- 问题：xxx
- 根因：xxx
- 结论：xxx（已升级为第 N 节约束）
-->
