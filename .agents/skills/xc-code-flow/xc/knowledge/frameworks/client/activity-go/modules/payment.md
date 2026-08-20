# 支付模块规范

约束商品数据获取、商品 UI 渲染、发起支付、支付回调、到账通知的标准写法。

---

## 一、ShopId 管理

> 所有 shopId / goodsId 统一在 `StoreConfig` 中定义，禁止在业务代码中硬编码数字。

```ts
// StoreConfig 已定义的常量（直接引用，禁止重复定义）
StoreConfig.lobbyFirstShop            // { shopId: 9, goodsId: 388 } - 首充
StoreConfig.v5PrivilegeShop           // { shopId: 35, goodsId: 406 } - V5特权
// 新活动的 shopId 同样在此文件统一登记
```

---

## 二、获取商品数据

### 2.1 商品列表（多 SKU）

> 活动有多个商品时，用 `reqProductList`，Module 层处理后存 Data、dispatch 通知 View。

```ts
// Module 层请求
public reqProductInfo(shopId: number): void {
    sanFangFuManager.getInstance().reqProductList(
        shopId,
        GameConfig.lobbyid,
        (isSucess, info) => void this._handleProductInfoResp(info, isSucess)
    );
}

private async _handleProductInfoResp(info: RespProductListInfo, isSucess: boolean): Promise<void> {
    if (!isSucess || !info) return;
    this._data.setShopProductInfoList(info.data);           // 存入 Data 层
    this.dispatch(AppMsgEventDefine.onXxxProductInfoResp);  // 通知 View 渲染
}
```

### 2.2 单个商品

> 活动只有一个固定商品时，用 `reqProduct(shopId, goodsId)`。回调处理仍必须走 Module 写入 Data + dispatch 通知 View，禁止把商品信息只存在 Module 字段里。

```ts
sanFangFuManager.getInstance().reqProduct(
    StoreConfig.lobbyFirstShop.shopId,
    StoreConfig.lobbyFirstShop.goodsId,
    (isSucess, info) => void this._handleProductInfoResp(info, isSucess)
);

private async _handleProductInfoResp(info: RespProductInfo, isSucess: boolean): Promise<void> {
    if (!isSucess || !info) return;
    this._data.setShopProductInfo(info.data[0] ?? null);      // 存入 Data 层
    this.dispatch(AppMsgEventDefine.onXxxProductInfoResp);    // 通知 View 渲染
}
```

---

## 三、Data 层商品管理

> 商品数据存入 Data 层，按商品类型（枚举）索引；View 只通过 getter 读取，禁止 View 直接持有商品数组。
> 单商品活动也必须定义 Data 层商品字段和 getter；不得用 Module getter 作为 View 的商品数据源。

```ts
private _shopProductInfo: { [key in XxxProductType]: ShopProductDetail | null } | null = null;

// 批量写入
public setShopProductInfoList(list: ShopProductDetail[]): void {
    list.forEach(item => this.setShopProductInfo(item));
}

// 单个按类型映射写入（根据 info.id 或 info.ext 映射到 XxxProductType）
public setShopProductInfo(info: ShopProductDetail): void { ... }

// View 通过 getter 读取
public getShopProductInfo(type: XxxProductType): ShopProductDetail | null {
    return this._shopProductInfo?.[type] ?? null;
}

// 衍生计算放 Data 层，View 不做价格计算
public getDailyPrice(type: XxxProductType): number {
    const price = this.getShopProductInfo(type)?.parprice ?? 0;
    const days  = this.getConfig(type)?.days ?? 1;
    return Math.ceil(price / 100 / days); // 分 → 元 → 每日均价
}
```

---

## 四、填充商品 UI

> View 只做数据 → UI 映射，价格单位为分显示前 `/100`，均价等衍生值调 Data 层方法。

```ts
private _renderProductItem(type: XxxProductType): void {
    const product = XxxModule.data.getShopProductInfo(type);
    if (!product) return;

    this.view.KW_TEXT_PRICE.text = `${Math.ceil(product.parprice / 100)}元`;
    this.view.KW_TEXT_DAILY.text = `${XxxModule.data.getDailyPrice(type)}元/天`;
    this.view.KW_TEXT_NUM.text   = `${product.itemqty}`;
}
```

---

## 五、发起真实支付

> 统一调用 `sanFangFuManager.startPay()`，必须注入 `source`，支付期间显示 Loading。

```ts
private _onClickBuy(type: XxxProductType): void {
    const product = XxxModule.data.getShopProductInfo(type);
    if (!product) return;

    // 注入 source，用于后台埋点统计（禁止省略）
    product.ext = { ...(product.ext ?? {}), source: RechargeReasonType.XXX };

    CommonFunction.showLoading("正在支付中...");

    sanFangFuManager.getInstance().startPay(
        zhiFuType.appstore,
        product,
        (success: boolean, _flag: number, msg?: string) => {
            pfbm.uiFgui(FuiCommonViewDefine.LoadingView).hideFgui();
            if (success) {
                this._onPaySuccess(product);
            } else {
                CommonFunction.showMessageBox(msg ?? "");
            }
        },
        product.ext
    );
}
```

---

## 六、支付回调

> 支付成功后立即刷新用户数据，暂存已购商品等待到账通知，不在此处展示活动奖励。

```ts
private _onPaySuccess(product: ShopProductDetail): void {
    this._pendingProduct = product;             // 暂存，到账通知时消费

    lobbyPropController.reqNewProp();           // 刷新道具
    playerGameDataController.reqNewGameInfo();  // 刷新金币/钻石

    // 0.5s 后主动拉一次活动状态，容错服务端通知延迟
    this.scheduleOnce(() => XxxModule.instance.reqXxxInfo(), 0.5);
}
```

---

## 七、到账通知

> 充值到账由 IM 长连接推送，统一经 `MainController._onRespImChargeMessage` 处理后广播 `onRechargeSuccessCallback`。活动**不应自己监听 lobbyAwardController**，而是通过以下两种方式挂钩：

### 方式 A：监听全局广播（通用场景）

> 支付成功后活动只需刷新自身状态，不需要干预奖励展示流程时使用。

```ts
// View 层监听全局充值成功事件
@gf.listen(AppMsgEventDefine.onRechargeSuccessCallback)
private _onRechargeSuccess(): void {
    if (this.view == null) return;
    XxxModule.instance.reqXxxInfo(); // 拉取最新活动状态
}
```

### 方式 B：Module 实现 `cacheAwardBox`（需要接管奖励展示时）

> 活动需要自定义奖励弹窗（而非通用 AwardBoxView）时，在 Module 层实现 `cacheAwardBox(shopId, awardInfo)`，`MainController` 会在通用奖励展示前调用它，返回 `true` 即可拦截默认流程。

```ts
// Module 层实现（参考 OverCheapVipModule）
public cacheAwardBox(shopId: number, awardInfo: object): boolean {
    if (shopId !== this._shopId) return false; // 不是本活动的商品，不处理

    // 缓存奖励数据，等待 View 层消费
    this._data.setCachedAwardInfo(awardInfo);
    this.dispatch(AppMsgEventDefine.onXxxRechargeArrived);
    return true; // 返回 true，阻止 MainController 弹通用奖励框
}
```

---

## 八、审核模式处理

> iOS 审核期间，苹果审核员不能看到任何真实支付行为，否则可能导致审核被拒。

### 8.1 触发机制

审核模式由**客户端判断**：`canShow()` 接口内部调用 `lobbyToolUtil.isInReview()` 检查当前是否处于审核状态；若返回 `true`，`canShow()` 直接返回 `false`，使活动对用户不可见，原始数据保持不变。

```typescript
// Data 层 canShow() 内置审核模式判断，优先于 isOpen 字段
public canShow(): boolean {
    if (lobbyToolUtil.isInReview()) return false;
    return this._info?.isOpen ?? false;
}
```

```
lobbyToolUtil.isInReview() === true
  └─ Data.canShow() 返回 false
       └─ Module.canShowEntry() 返回 false
            └─ 大厅入口隐藏
            └─ 强弹不触发
            └─ 整个活动对用户不可见
```

`lobbyToolUtil.isInReview()` 判断逻辑（位于 `hall/common/lobbyToolUtil.ts`）：
- iOS 白名单版本未获取到 → 默认返回 `true`（保守策略）
- Android 包 → 返回 `false`
- 微信小游戏 iOS 且当前版本号 > 白名单版本号 → 返回 `true`

### 8.2 客户端要求

- `canShow()` 实现内部**必须**调用 `lobbyToolUtil.isInReview()`，且必须优先于 `isOpen` 字段判断（即先判 `isInReview`，再看 `isOpen`）
- 活动入口显隐、强弹触发、主界面打开均必须先校验 `canShow()`，不得跳过

### 8.3 禁止写法

- ❌ 仅隐藏支付按钮但保留活动入口（审核员仍可进入活动主界面）
- ❌ 在 View 层或 Module 层做审核判断后仅隐藏 UI 元素，而不通过 `canShow()` 统一拦截
- ❌ `canShow()` 中先判断 `isOpen` 再判断 `isInReview()`（顺序必须是 `isInReview` 优先）

---

## 九、禁止写法

- 禁止业务代码硬编码 `shopId`/`goodsId`，统一在 `StoreConfig` 中定义
- 禁止 `startPay` 不传 `source`（`RechargeReasonType` 枚举值）
- 禁止支付成功后不调 `reqNewProp` + `reqNewGameInfo` 刷新用户数据
- 禁止 View 层直接持有 `ShopProductDetail[]`，商品数据统一存 Data 层
- 禁止在 View 层做价格计算（分→元、均价等），计算逻辑放 Data 层
- 禁止不传 `className` 注册监听，否则无法卸载导致内存泄漏
- 禁止回调/监听中不判 `this.view == null` 直接操作 UI
- 禁止自行监听 `lobbyAwardController` 的 `OnGetReward` 做到账处理，到账通知走 `onRechargeSuccessCallback` 或 `cacheAwardBox`

---

## 九、参考样例

| | 路径 |
|---|---|
| 多商品 + 真实支付 | `client/assets/lobby/scripts/ui/OverCheapVip/view/OverCheapVipItem.ts` |
| 单商品 + 真实支付 | `client/assets/lobby/scripts/hall/firstRecharge/view/FirstRechargeView.ts` |
| 列表商品 + 真实支付 | `client/assets/lobby/scripts/hall/layer/store/StoreDiamondView.ts` |
| Data 层商品管理 | `client/assets/lobby/scripts/ui/OverCheapVip/data/OverCheapVipData.ts` |
| shopId 配置 | `client/assets/lobby/scripts/hall/config/StoreConfig.ts` |

---

## 十、历史经验

<!-- 填写格式：
### [活动名 / 时间]
- 问题：xxx
- 根因：xxx
- 结论：xxx（已升级为第 N 节约束）
-->
