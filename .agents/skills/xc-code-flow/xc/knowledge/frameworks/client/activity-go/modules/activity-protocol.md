# 活动协议规范

约束客户端与 AgActivitySvr 的协议交互方式。核心原则：**proto 文件是唯一事实来源，所有代理代码由工具链自动生成，业务层不手写任何 HTTP、base64 或编解码逻辑。**

---

## 一、协议真源

服务端 proto 文件是唯一事实来源：

```text
server/activity/internal/proto/agactivity.proto
```

proto 文件同时承载两类信息：

- **消息结构**：request / response message 定义，以及 `RequestId` 枚举、内嵌 `Code` 枚举、`Prop`、`CurrencyChange` 等通用类型。
- **路由声明**：proto 注释中按约定格式声明 HTTP 路由，工具链通过解析这些注释自动生成客户端代理代码。

路由注释格式（在 proto 文件顶部注释块中）：

```proto
// post act/api/cps/info (CpsInfoRequest) returns (CpsInfoResponse)
// post act/api/cps/report (CpsReportRequest) returns (CpsReportResponse)
// post act/api/cps/reward (CpsRewardRequest) returns (CpsRewardResponse)
```

---

## 二、工具链自动生成

> 业务层**不手写**任何网关代理、编解码或服务定义。所有这些代码由 `client/tools/protoToJS/run.bat` 自动生成并分发。

### 完整流水线

```
run.bat
 ├─ 1. 从 proto_config.json 读 git 地址，拉取最新 proto 文件到 proto/
 ├─ 2. pbjs  → lib/proto_agactivity.js      (运行时序列化/反序列化代码)
 ├─ 3. pbts  → lib/proto_agactivity.d.ts    (TypeScript 类型声明)
 ├─ 4. reset.js   → 适配运行时环境（替换 require 写法）
 ├─ 5. generate-interface.js → lib/interface_agactivity.ts  (endpoint 元数据)
 ├─ 6. generate-proxy.js     → proxy/IAgSvrActivityHubProxy.ts + AgSvrActivityHubProxy.ts
 └─ 7. 分发到 agActivitySvrModule/lib 和 agActivitySvrModule/proxy，更新 index.ts
```

### 生成物说明

**`lib/interface_agactivity.ts`** — endpoint 元数据，每条路由生成一个 namespace：

```typescript
// auto-generated file, do not edit
export namespace AgSvrHubCpsInfo {
    export const Package = "agactivity";
    export const Service = "act/api/cps/info";
    export const Method = "POST";
    export type Request = agactivity.CpsInfoRequest;
    export type Response = agactivity.CpsInfoResponse;
}
```

**`proxy/AgSvrActivityHubProxy.ts`** — 具体代理实现，每条路由生成一个方法：

```typescript
// auto-generated file, do not edit
public reqAgSvrHubCpsInfo(
    params: activity_proto.agactivity.CpsInfoRequest,
    succeedCb: (data: activity_proto.agactivity.CpsInfoResponse) => void,
    failCb?: (errcode: number, msg: string) => boolean,
    extraParam?: IAgSvrHubExtraParam
): void {
    this.hubMgr?.reqHttpInfo<...>(
        ServiceDef.AgSvrHubCpsInfo,          // endpoint 元数据
        params,
        activity_proto.agactivity.CpsInfoRequest.encode,   // protobuf 编码
        activity_proto.agactivity.CpsInfoResponse.decode,  // protobuf 解码
        succeedCb, failCb, extraParam
    );
}
```

HTTP 外层封装（base64、protobuf_data、JWT 头、X-Askid 等）均由 `IAgSvrHubManager.reqHttpInfo` 统一处理，业务层完全不感知。

---

## 三、业务层调用方式

> Controller 通过 IOC 注入 `IAgSvrActivityHubProxy`，直接调用生成的方法。**不自己构造 HTTP 请求，不手写 encode/decode，不拼 endpoint 字符串。**

```typescript
// Controller 标准调用模式（以 CPS 为例）
public reqCpsInfo(): void {
    this.getImpl(IAgSvrActivityHubProxy).reqAgSvrHubCpsInfo(
        { stateVersion: this._data.getStateVersion() },        // proto request 对象
        (data) => {
            this._data.mergeUserInfo(data.userInfo);           // 处理 proto response
            this.dispatch(CpsEventDefine.DataUpdated);
        },
        (errcode, msg) => {
            this.dispatch(CpsEventDefine.RequestFailed, { errcode, msg });
            return false;
        }
    );
}
```

方法命名规则（由工具链自动推导，了解即可）：
- 路径 `act/api/cps/info` → 去掉 `act/api` → `cps/info` → PascalCase → `CpsInfo` → 加前缀 → `reqAgSvrHubCpsInfo`

---

## 四、HTTP 外层协议（参考）

AgActivitySvr 的 HTTP 格式（由 HubManager 处理，业务层无需关心）：

```text
请求：POST act/api/xxx/xxx
Headers:
  Content-Type: application/json
  X-Jwt-Token: <jwt_token>      ← Auth 鉴权，缺少返回 401
  X-Askid: <uuid>               ← 请求追踪，服务端回写到响应头
Body:
  { "protobuf_data": "<base64(proto bytes)>" }

响应：
  { "code": 0, "protobuf_data": "<base64(proto bytes)>", ... }
  code=0 为成功；非0 = RequestId.kId × 1000 + response.Code 枚举值
```

---

## 五、新增活动接口流程

> 新增接口**只改 proto，不手写任何代理代码**。

1. 在 `server/activity/internal/proto/agactivity.proto` 中：
   - 新增 `RequestId` 枚举值
   - 新增 request / response message（response 含内嵌 `Code` 枚举）
   - 在文件顶部注释块追加路由声明（格式：`post act/api/xxx/xxx (XxxRequest) returns (XxxResponse)`）

2. 运行 `client/tools/protoToJS/run.bat`，自动重新生成：
   - `lib/proto_agactivity.js` / `proto_agactivity.d.ts`
   - `lib/interface_agactivity.ts`（新 endpoint namespace）
   - `proxy/IAgSvrActivityHubProxy.ts` + `AgSvrActivityHubProxy.ts`（新方法）

3. 在 Controller 中注入 `IAgSvrActivityHubProxy`，调用新生成的方法。

---

## 六、禁止写法

- 禁止手写 HTTP 请求体、base64 编码、protobuf encode/decode 逻辑——这些在 HubManager 层已统一实现。
- 禁止手工维护 `interface_agactivity.ts`、`AgSvrActivityHubProxy.ts`、`IAgSvrActivityHubProxy.ts`——这三个文件有 `auto-generated file` 头注释，只能由 `run.bat` 覆写。
- 禁止在 Controller / Module 里拼 endpoint 字符串（`"act/api/cps/info"`）——路由由 ServiceDef namespace 持有。
- 禁止 View 层直接调用 Proxy 方法——协议调用只能在 Controller 内。
- 禁止 Controller 处理原始 HTTP 响应体或解析 `protobuf_data` 字段——只消费 succeedCb 回调的 proto response 对象。
- 禁止新增路由但不重跑 `run.bat`——proto 改了但生成物未更新会导致类型与运行时不一致。

---

## 七、参考样例

|  | 路径 |
|---|---|
| 工具链入口脚本 | `client/tools/protoToJS/run.bat` |
| 工具链技术文档 | `client/tools/protoToJS/TECHNICAL_DOC.md` |
| proto 路由解析脚本 | `client/tools/protoToJS/scripts/generate-interface.js` |
| 代理生成脚本 | `client/tools/protoToJS/scripts/generate-proxy.js` |
| 生成的 endpoint 元数据 | `client/biz_modules/agActivitySvrModule/lib/interface_agactivity.ts` |
| 生成的代理实现 | `client/biz_modules/agActivitySvrModule/proxy/AgSvrActivityHubProxy.ts` |
| Controller 调用示例 | `client/assets/hall/controller/cps/CpsController.ts` |
| 服务端协议真源 | `server/activity/internal/proto/agactivity.proto` |

---

## 八、历史经验

<!-- 填写格式：
### [活动名 / 时间]
- 问题：xxx
- 根因：xxx
- 结论：xxx（已升级为第 N 节约束）
-->
