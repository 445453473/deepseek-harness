<!--
@xc.asset id: fw-rules-eslint
@layer: meta
@stage: 4-code
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/rules/fw-rules-eslint.md
@delta: correct
@source: .eslintrc.json, tsconfig.json, tsconfig.eslint.json, assets/42320/**
@purpose: 杭州麻将客户端代码风格与校验边界（当前仓库真实 ESLint / TS 配置）
@consumers: client 4-code
-->

# 代码风格与校验边界（42320）

> 当前仓库有真实的 `.eslintrc.json` / `tsconfig.json` / `tsconfig.eslint.json`。
> 42320 没有单独 override；`assets/**` 通用规则适用于 42320。

## 1. 适用范围

- 4-code 阶段生成 / 修改 `assets/42320/**/*.ts`。
- 判断一条写法是否会被 ESLint / TS 拦截。
- 不覆盖：生成物 `*_protocol.ts`（已 ignore）。

## 2. TypeScript 配置

`tsconfig.json`：

| 项 | 值 |
|---|---|
| `target` / `module` | `ES2017` / `ES2015` |
| `strict` | true |
| `strictNullChecks` / `noImplicitAny` / `noImplicitReturns` / `noImplicitThis` | true |
| `experimentalDecorators` | true |
| `paths` | `kiwi`、`common_game/*`、`*` → `assets/biz_modules/*/index` |
| `include` | `assets/**/*.ts`、声明、`node_modules`、`biz_modules` |

## 3. ESLint 关键规则

| 规则 | 级别 | 说明 |
|---|---|---|
| `@typescript-eslint/no-explicit-any` | warn | 尽量具体类型；现有代码有 `any` |
| `@typescript-eslint/no-non-null-assertion` | error | 禁止 `!` 非空断言 |
| `@typescript-eslint/naming-convention` | error | 枚举成员 `UPPER_CASE`；类 `PascalCase`；私有成员 `_camelCase`；接口 / 导出函数 `PascalCase` |
| `@typescript-eslint/typedef` | error | 成员变量 / 参数 / 属性声明必须有类型 |
| `@typescript-eslint/no-unused-vars` | error | 未使用变量 error；`_` 前缀参数豁免 |
| `bf-eslint-plugin/bf-no-magic-numbers` | error | 忽略 `<1000` 与白名单；≥1000 的裸数字需常量化 |
| `bf-eslint-plugin/bf-class-jsdoc` | error | 非 `*View.ts` / `*Comp.ts` 类必须有 JSDoc |
| `bf-eslint-plugin/bf-public-function-jsdoc` | error | public 方法需要描述 / `@param` / `@returns`（白名单除外） |
| `bf-eslint-plugin/bf-function-complexity` | error | 圈复杂度 ≤30、函数 ≤80 行、嵌套 ≤10 |
| `bf-eslint-plugin/bf-no-cross-package-relative-import` | error | 禁止跨包相对路径 |
| `bf-eslint-plugin/bf-no-cross-package-relative-import-common-game` | warn | `common_game` 相对路径警告 |
| `unicorn/filename-case` | error | 文件名 PascalCase（`*Controller.ts` 允许 camel/Pascal；协议文件 ignore） |
| `no-eval` / `no-extend-native` | warn | 禁止 eval / 扩展原生原型 |

忽略：`**/*.js`、`**/*_protocol.ts`、`**/*.d.ts`、`fgui/**`、`res/**`、`tests/**`。

### 3.1 注释 / 导出边界（容易漏的 error）

| 规则 | 级别 | 说明 |
|---|---|---|
| `bf-eslint-plugin/bf-local-variable-comment` | error | 3 个及以上单词的局部变量必须有注释；boolean 可忽略，行内注释 ≤50 字 |
| `bf-eslint-plugin/bf-member-variable-comment` | error | 成员变量注释 ≥2 词 |
| `bf-eslint-plugin/bf-enum-variable-comment` | error | 枚举成员注释 ≥1 词 |
| `bf-eslint-plugin/bf-struct-member-comment` | error | interface / type 成员注释 ≥1 词 |
| `bf-eslint-plugin/bf-utility-function-jsdoc` | error | 名称含 `Util` / `convert` / `handle` / `format` 的函数需完整 JSDoc |
| `bf-eslint-plugin/bf-no-abusive-eslint-disable` | error | 只允许禁 `@typescript-eslint/naming-convention`，且须注明原因 |
| `@typescript-eslint/explicit-module-boundary-types` | error | export 函数必须显式声明返回类型 |
| `require-unicode-regexp` | error | 正则必须带 `u` flag |

## 4. 现有代码风格

| 项 | 现状 |
|---|---|
| 缩进 / 引号 / 分号 | 4 空格 / 双引号 / 带分号 |
| 注释 | 中文注释；标识符英文 |
| 类型 | 大量显式返回类型；允许 `any`（warn） |
| 成员 | 私有 `_camelCase`；常量 `UPPER_SNAKE_CASE` |
| 对象字面量 | 多行展开；复杂对象逐层换行 |
| 事件枚举 | `HangzhouMahjongGameEvent` 成员是 PascalCase，文件用 `eslint-disable @typescript-eslint/naming-convention` 局部豁免；不要重命名成员 |
| 协议文件 | `hzmj_protocol.ts` / `lml_protocol.ts` 生成物，已 ignore |

## 5. 落点与步骤

1. 修改前读同目录 1–2 个同类文件，跟随缩进 / 引号 / 注释语言。
2. 新文件放对应目录：`script/protocol/gameCmd/`、`script/layer/`、`script/data/`、`script/config/`、`script/control/`。
3. 不新增 lint 配置、不改 `tsconfig`、不改生成物；配置变更单独确认。
4. 新增 public 方法补 JSDoc；复杂函数拆分，避免超过 30 复杂度 / 80 行。
5. 新增枚举成员注意 `UPPER_CASE`；事件枚举例外按现有豁免写法。

## 6. 真相源

- `.eslintrc.json`
- `tsconfig.json`
- `tsconfig.eslint.json`
- `assets/42320/**/*.ts`：现有风格样本
