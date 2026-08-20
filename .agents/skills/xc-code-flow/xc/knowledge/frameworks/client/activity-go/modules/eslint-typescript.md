# TypeScript ESLint 生成规范

本规范是 `client/.eslintrc.json` 的生成期解释版。Agent 生成或修改 `client/assets/**/*.ts` / `client/assets/**/*.tsx` 时必须先读本文件，并在写代码时直接满足规则；`client/.eslintrc.json` 仍是最终机器校验来源。

---

## 一、适用范围

- 适用于 `client/assets/**/*.ts` 与 `client/assets/**/*.tsx`
- 不适用于 `.d.ts`、`fgui/**`、`extensions/**`、`native/**`、`tools/**`、`**/*.js`
- `*View.ts` / `*Comp.ts` 不强制 class JSDoc 与 public 方法 JSDoc，但仍要遵守命名、类型、magic number、复杂函数等通用规则

---

## 二、命名规则

- class 使用 `PascalCase`
- interface / exported type alias 使用 `PascalCase`
- enum member 使用 `UPPER_CASE`
- private class property 必须为小驼峰并以 `_` 开头
- private class method 必须为小驼峰并以 `_` 开头
- public class method 使用小驼峰
- `assets/**/*.{ts,tsx}` 文件名默认使用 `PascalCase`
- `assets/**/*Controller.{ts,tsx}` 文件名使用 `camelCase`
- 已知例外：`grayBrowerTestUtil.ts`、`MainController.ts`、`loading.ts`、`lobbyToolUtil.ts`

---

## 三、类型规则

- public/exported 函数必须显式声明返回类型
- 成员变量、函数参数、class property 必须显式声明类型
- 禁止 non-null assertion（`!`）
- 避免 `any`；确需临时兼容时必须缩小范围并说明原因
- Promise 返回函数应声明为 `async`
- boolean 条件必须是明确布尔表达式，避免直接用任意值做条件
- 未使用变量会报错；允许 `_` 前缀参数作为占位
- 数组类型优先使用简单数组写法，如 `number[]`

---

## 四、注释规则

### class JSDoc

- 非 `*View.ts` / `*Comp.ts` 的 `client/assets` class 必须有 JSDoc
- JSDoc 必须包含用途描述
- 可选标签：`@see`、`@file`

### public 方法 JSDoc

- 非 `*View.ts` / `*Comp.ts` 的 public 方法必须有 JSDoc
- 必须包含用途描述
- 有参数时必须写 `@param`
- 有返回值时必须写 `@returns`
- 白名单方法可省略：`inst`、`new`、`init`、`initUI`、`preLoadUI`、`getInterface`、`onEnable`、`onDisable`、`onDestroy`、`close`、`gameId`、`gameid`、`gameID`、`numid`、`numId`、`numID`

### 成员变量注释

- 成员变量必须说明用途，private/protected 可用行注释或 JSDoc
- 注释至少 2 个词，避免只写变量名同义反复
- public 成员变量使用 JSDoc

### 复杂函数 JSDoc

- 超过 20 行、嵌套深度超过 3、参数超过 3 的复杂函数必须有 JSDoc
- 白名单：`preLoadUI`、`onBtnClose`、`onBtnOk`、`inst`、`new`、`init`、`initUI`、`getInterface`、`onEnable`、`onDisable`、`onDestroy`、`close`

### 工具函数 JSDoc

- 函数名包含 `Util`、`convert`、`handle`、`format` 时，必须有完整 JSDoc
- JSDoc 包含用途说明、`@param`、`@returns`

### 结构与枚举注释

- interface / struct 成员必须有注释
- enum 成员必须有注释

### 局部变量注释

- 复杂局部变量需要用途注释
- 行内注释不超过 50 字
- boolean 局部变量可忽略

---

## 五、magic number 规则

- 禁止裸数字，默认应抽成具名常量
- 常量应使用 `private static readonly` 或模块级 `const`
- 可直接使用的常见数字：`-1`、`0`、`0.1`、`0.5`、`1` 到 `10`、`24`、`60`、`100`、`1000`、`3600`、`86400`
- 小于 `1000` 的数字通常允许，但语义不明显时仍建议抽常量
- 数组下标、默认值、enum 值、readonly class property、const array 初始化可按 ESLint 配置豁免
- `color(...)`、`v2(...)` 调用中的数字可豁免

---

## 六、代码风格规则

- 禁止无必要的 `eslint-disable`；只允许有限规则豁免，且必须说明原因
- 避免 `else` 包裹已 `return` 的分支
- 避免 `for` 循环，优先使用数组方法或 `for...of`
- 优先使用 `startsWith` / `endsWith`
- 避免无意义 `return`
- 避免空文件
- 避免仅包含 static 方法的 class
- 避免混淆箭头函数、动态 delete、eval、扩展 native 原型
