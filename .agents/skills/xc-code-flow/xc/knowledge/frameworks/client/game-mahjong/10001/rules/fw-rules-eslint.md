<!--
@xc.asset id: fw-rules-eslint
@layer: meta
@stage: 4-code
@profile: game-mahjong
@source: xcodeDev\game\client\.eslintrc.json
@purpose: 4-code 代码生成期必须满足的 ESLint 规则
@consumers: code-client-define-skill, code-client-game-data-skill, code-client-cmd-skill
-->

# 4-code ESLint 生成规范

> 4-code 阶段生成的所有 `assets/**/*.ts` 代码必须满足 `.eslintrc.json` 校验。本文件为生成期解释版，`.eslintrc.json` 仍是最终校验来源。
>
> **注意**：`*_protocol.ts`（protobuf 自动生成文件）在 `ignorePatterns` 中跳过 ESLint 校验，文件名无需遵守 PascalCase。

---

## 一、命名规则（error）

| 元素 | 格式 | 说明 |
|------|------|------|
| class / interface / exported type alias | `PascalCase` | |
| enum member | `UPPER_CASE` | |
| private class property | `_` + `camelCase` | 必须 `_` 前缀 |
| private class method | `_` + `camelCase` | 必须 `_` 前缀 |
| public class method | `camelCase` | 不加前缀 |
| exported function | `PascalCase` | |
| `assets/**/*.ts` 文件名 | `PascalCase` | 例外：`grayBrowerTestUtil.ts`、`MainController.ts`、`loading.ts`、`lobbyToolUtil.ts`、`lml_protocol.ts`、`common_protocol.ts` |
| `assets/**/*Controller.ts` 文件名 | `camelCase` 或 `PascalCase` | |

---

## 二、类型注解（error：typedef）

以下位置**必须**显式声明类型：

- **成员变量声明** — `memberVariableDeclaration`
- **函数参数** — `parameter`
- **class property 声明** — `propertyDeclaration`

```typescript
// 正确
private _count: number = 0;
public init(data: IGameData): void { }
// 错误
clickCount = 0;           // ❌ 缺少类型注解
_dirNames = [];           // ❌ 缺少类型注解 + 缺少 _ 前缀
```

---

## 三、类型安全

- **禁止 `any`**（warn）— 必须显式类型；确需时缩小为 `unknown` 或具体 union
- **禁止 non-null assertion（`!`）**（error）
- **export 函数必须显式声明返回类型**（error，`explicit-module-boundary-types`）
- **boolean 条件必须明确**（warn）— 禁止直接用 object / nullable 值作条件
- **Promise 返回函数必须声明 `async`**（warn）
- **数组类型** — 简单类型用 `T[]`，复杂类型用 `Array<T>`（warn）
- **sort 必须提供 compare 参数**（warn）
- **未使用变量**（error）— 只允许 `_` 前缀参数占位，变量名以 `Plugin` / `Impl` 结尾也可
- **类型断言优先 `as T`** — 不用 `<T>`（warn，`non-nullable-type-assertion-style`）
- **禁止 `@ts-ignore`** — 必须用 `@ts-expect-error`（error，`prefer-ts-expect-error`）

---

## 四、JSDoc 注释规则（error）

### 4.1 class JSDoc
- 非 `*View.ts` / `*Comp.ts` 的 class 必须有 JSDoc
- 必须包含用途描述；可选 `@see`、`@file`

```typescript
/** 血战麻将主控制器 */
export class XueZhanController extends BaseMahController { }
```

### 4.2 public 方法 JSDoc
- 非 `*View.ts` / `*Comp.ts` 的 public 方法必须有 JSDoc
- 必须：用途描述 + `@param`（有参数时）+ `@returns`（有返回值时）
- 白名单方法可省略：`inst`、`new`、`init`、`initUI`、`preLoadUI`、`getInterface`、`onEnable`、`onDisable`、`onDestroy`、`close`、`gameId`、`gameid`、`gameID`、`numid`、`numId`、`numID`

### 4.3 复杂函数 JSDoc
- 超过 20 行 / 嵌套深度 > 3 / 参数 > 3 时必须 JSDoc
- 白名单：`preLoadUI`、`onBtnClose`、`onBtnOk`、`inst`、`new`、`init`、`initUI`、`getInterface`、`onEnable`、`onDisable`、`onDestroy`、`close`

### 4.4 工具函数 JSDoc
- 函数名含 `Util`、`convert`、`handle`、`format` 时必须完整 JSDoc（`bf-utility-function-jsdoc`）

### 4.5 结构体成员注释
- interface / type 成员必须有注释（≥1 词，`bf-struct-member-comment`）
- enum 成员必须有注释（≥1 词，`bf-enum-variable-comment`）

### 4.6 成员变量注释
- 成员变量必须有注释（≥2 词，`bf-member-variable-comment`），private 可用行注释或 JSDoc，public 必须 JSDoc

### 4.7 局部变量注释
- 3 个及以上单词的局部变量必须注释（`bf-local-variable-comment`）；boolean 可忽略，行内注释 ≤50 字

---

## 五、magic number（error）

- **禁止裸数字**，必须抽成 `private static readonly` 或模块级 `const`
- 允许直接使用：`-1`、`0`、`0.1`、`0.5`、`1`~`10`、`24`、`60`、`100`、`1000`、`3600`、`86400`
- `color()` / `v2()` 调用中的数字可豁免
- 数组下标、默认值、enum 值、readonly class property、const array 初始化可豁免

```typescript
// 正确
private static readonly TIMEOUT_MS: number = 15000;
setTimeout(() => {}, XueZhanController.TIMEOUT_MS);

// 错误
setTimeout(() => {}, 15000);  // ❌ magic number
```

---

## 六、禁止事项

- **禁止滥用 `eslint-disable`**（error，`bf-no-abusive-eslint-disable`）— 只允许禁用 `@typescript-eslint/naming-convention`，且须注明原因
- **正则必须带 `u` flag**（error，`require-unicode-regexp`）
- **禁止跨包相对路径 import**（error）— `bf-no-cross-package-relative-import` error 级；common_game 引用为 warn，优先用按包引用
- **禁止 `for` 循环**（warn）— 优先 `for-of` 或数组方法
- **禁止 `else` 包裹已 `return` 的分支**（warn）
- **禁止无意义 `return`**（warn）
- **禁止空文件**（error）
- **禁止仅含 static 方法的 class**（warn）— 改用 object
- **禁止动态 `delete`**（warn）
- **禁止 `instanceof Array`**（warn）— 用 `Array.isArray()`
- **禁止混淆箭头函数简写含 void 表达式**（warn）
- **禁止 `eval`**（warn）/ **禁止扩展 native 原型**（warn）
- **禁止多余的 `.bind()`**（warn）/ **禁止无用 label**（warn）
- **禁止浮点数省略整数部分**（warn）— 如 `.5` 应写 `0.5`
- **禁止模板字符串中无意义的 `${}`**（warn，`no-template-curly-in-string`）
- **禁止冗余 `undefined` 初始化**（warn，`no-undef-init`）
- **禁止无用的 length 检查**（warn，`no-useless-length-check`）

---

## 七、函数复杂度（error）

| 指标 | 上限 | 说明 |
|------|------|------|
| 圈复杂度 | ≤ 30 | |
| 最大行数 | ≤ 80 | 含空行与注释 |
| 嵌套深度 | ≤ 10 | |

超限时**必须拆分**为多个小函数。

---

## 八、代码风格

- 优先 `startsWith` / `endsWith`
- `if` 嵌套唯一语句时避免 lonely-if
- 长度判断用 `.length === 0` / `.length > 0`
- 优先 `switch`（≥4 分支时）
- 优先默认参数而非函数体内赋默认值
- 模板字符串缩进必须一致（`template-indent`）
- 禁止不必要的类型约束（`no-unnecessary-type-constraint`）
- 禁止混淆的 non-null 断言（`no-confusing-non-null-assertion`）
