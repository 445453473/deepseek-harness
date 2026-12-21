# 定宽整数与局部 const

见对照。

## 1. 对照

- 对照：业务整数用哪一种定宽类型；临时值类型要不要 `const`。
- 不对照：分层架构、类落哪一层、CMake、牌张编码、谁先跑、类地图、协议号、本局玩法分支。

## 2. 做法

1. 业务整数用定宽类型。
   - 允许：`int8_t` / `int16_t` / `int32_t` / `int64_t` / `uint8_t` / `uint16_t` / `uint32_t` / `uint64_t`。
   - **禁止**裸 `int` / `unsigned` / `long` / `short` / `char` 当成员、`AutoProperty` 类型、业务形参或 `for` 计数。
   - 容器下标 / `size()` 用 `size_t`；其余用定宽。
2. 局部值不要 `const`。
   - 临时变量是值类型时写 `int16_t a = 15;`。
   - **禁止** `const int16_t a = 15;`（命名规范）。
   - 指针、引用仍可 `const`（`const T*` / `const T&`）。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `int8_t` … `uint64_t` | 业务整数 |
| `size_t` | 容器下标 / `size()` |
| `AutoProperty` | 类型位必须定宽 |
| `const T*` / `const T&` | 局部指针 / 引用可以 `const` |
| 裸 `int` / `unsigned` / `long` / `short` / `char` | 禁止当业务整数 |

## 4. 反例

1. 成员、`AutoProperty` 或 `for` 计数用裸 `int`（如 `AutoProperty(int, Foo)` / `for (int i = 0;`）。
2. 局部值写成 `const int16_t a = 15;`。

## 5. RC-*

一类：`RC-INT-WIDTH`。一类：`RC-LOCAL-CONST`。
