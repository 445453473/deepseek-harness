<!--
@xc.asset id: code-pub-client-controller
@layer: tpl
@stage: code
@profile: game-mahjong
@purpose: 从 M-client-cmd.md 生成 {PlayKey}Controller.ts（数据驱动）
@consumers: code-skill, code-client-cmd-skill
-->

# {PlayKey}Controller.ts 代码生成

> 输入：`blueprint/client/M-client-cmd.md` + `M-client-protocol.md` §5
> 落点：`assets/{client_res_id}/script/control/{PlayKey}Controller.ts`
> `client_res_id` 取 `run/change.yaml game_info.client_res_id`（客户端 bundle=ResBundle），禁止用服务端 `game_id`。
> **已存在 `{PlayKey}Controller.ts` 时只允许 Edit 补缺失的 `addXYCmd`/`addRecoverCmd`；禁止 Write 整文件覆盖。**
> 规则：`fw-rules-cmd.md`（Cmd 规则）、`fw-step-class-map.md`（类落点）

---

## 生成规则（Agent 执行指引，不写入产物）

### 数据源
- **M-client-cmd.md §1**：S→C 消息 5 步全链路映射表（含 Step3 Cmd 类名、Step4 注册方式）
- **M-client-protocol.md §5**：Controller 注册链（聚合后的注册代码）
- **M-client-protocol.md §6**：发包封装方法（C→S）
- **M-client-cmd.md §3**：View 监听汇总（含 `@gf.listen` 绑定）

### 生成步骤
1. 从 M-client-cmd.md §2.1 提取类名和父类，生成类声明
2. 从 M-client-protocol.md §5 提取注册代码，生成 `initOtherXYListen()` 和 `initRecoverListen()`
3. 从 M-client-protocol.md §6 提取发包方法，生成 `send*()` 方法
4. 从 M-client-cmd.md §3 提取交互表未覆盖的基座 View 监听，生成 `@gf.listen` 绑定方法。交互步骤卡里的「赋值/解除/继续/退出」不在本文件生成
5. 禁止行为：不得预设 Cmd 类名、不得预设发包方法名、不得使用 TBD/???/待确认

---

## 1. 文件头 + import

```typescript
// 从 manifest.contract.client 读取：
//   framework.classes.controller
//   codegen.controller_import
import { <controller> } from "<controller_import>";
import { {PlayKey}GameEvent } from "../config/{PlayKey}GameDefine";
// 逐个 import Cmd 类（从 M-client-protocol.md §4.1 提取）
```

---

## 2. Controller 类声明

从 `M-client-cmd.md` §2.1 提取类名和父类：

```typescript
export class {PlayKey}Controller extends <controller> {
```

---

## 3. Cmd 注册 `initOtherXYListen()`

从 `M-client-protocol.md` §5 逐行提取注册代码：

```typescript
  override initOtherXYListen(): void {
    super.initOtherXYListen();
    <从 M-client-protocol.md §5 局内 Cmd 段逐行提取>
  }
```

---

## 4. 重连 Cmd 注册 `initRecoverListen()`

从 `M-client-protocol.md` §5 提取重连 Cmd 注册：

```typescript
  override initRecoverListen(): void {
    super.initRecoverListen();
    <从 M-client-protocol.md §5 重连 Cmd 段逐行提取>
  }
```

---

## 5. 发包方法

从 `M-client-protocol.md` §6 逐行提取发送方法：

```typescript
  <从 M-client-protocol.md §6 逐行提取>
```

---

## 6. 基座 View / Controller 监听

从 `M-client-cmd.md` §3 仅提取**交互步骤卡未覆盖**的基座监听，生成 `@gf.listen` 绑定的方法：

```typescript
  @gf.listen({PlayKey}GameEvent.{事件名})
  private on{事件名}(msg: unknown): void {
    // 只写业务编排；不写 FGUI 控件
  }
```

- 落点按步骤 `监听类`：`FooView` → View 文件；`FooController` → 本 Controller。
- 必须写在具体 bean 类；同一事件不得重复叠加；一个方法多事件只允许 `stacked-listen`。
- 交互步骤卡已覆盖的监听不在这里重复写。

---

## 7. 写前检查

- 先读 `land-source/runtime/client_action_plan.json` 的 `symbol_plans`。
- Read 目标 Controller 文件，定位类/方法/anchor；`edit` 只允许 Edit，禁止整文件 Write。
- 已有 `initOtherXYListen`/`initRecoverListen` 时只补缺失注册，不覆盖既有注册顺序。

---

## 禁令

- 禁止遗漏 `addXYCmd` 注册
- 禁止在 Controller 里直写业务逻辑（业务逻辑归 Cmd 或 View）
- 禁止私造事件名或协议号
- 所有 Cmd 类名、发包方法名以 M-client-protocol.md 为准，本模板不预设任何具体值
- 无 TBD / ??? / 待补充 / 待确认（TypeScript 可选属性 `?` 合法）
