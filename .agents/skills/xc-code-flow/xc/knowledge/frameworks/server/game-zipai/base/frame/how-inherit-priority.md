# 继承与覆盖优先级（how-inherit-priority）

见对照。

## 1. 对照

- 对照：什么时候必须 override、什么时候只能复用父类、override 后先做什么。
- 不对照：某个函数体怎么写。

## 2. 做法

1. **先查父类**：玩法层 → 本系列 → 框架；已有能力直接复用，禁止平行实现。系列有对应类则继承该类；已有系列缺对应类而框架有可用基类时，玩法可直接继承该基类。
2. **只在有差异时 override**：玩法类默认空派生；无差异不造新类。
3. **override 先调父类**：`Init`、`DealTimeOutAction`、`OnRelink`、`CalcWinLost`、`OnResult` 等有缺口才覆盖，先调直接父类同名函数，再写差异。
4. **状态标识**：覆盖已有 `*Step` 时 `GetStateEnum` / `GetStateName` 沿用父类；自建阶段必须返回 `GameStateEx::kGameExState*` 并实现 `GetStateName`。
5. **构造**：`CreateStep<T>(gi)` 需要 `T(IGameInterface*)`；派生类必须提供该构造并 `Step(gi)`。
6. **协变访问器**：需要访问玩法层独有口时，在头文件展开 `DEFINE_GAME_ACCESSORS()`；只访问公共层用 `DEFINE_COMM_GAME_ACCESSORS()`。

**硬卡（上游继承）**：玩法类只补系列类没有的，系列类只补基类没有的。父类已有且满足 → 按照父类实现，不在本层另声明。

- 系列类已有该功能 → 玩法只补系列没有的差量；禁止改系列，禁止按首款重写；
- 系列类没有、基类有 → 按照父类实现；禁止把基类功能再声明成系列或玩法的新存在；
- 两层都没有 → 只在缺口那一层补差量。脚手架和模板不是父类，禁止按模板整份另起一套。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `override` | 只覆盖有差异的虚函数 |
| `Parent::Xxx(...)` | 先调父类 |
| `GetStateEnum` / `GetStateName` | 阶段标识 |
| `CreateStep<T>(gi)` | 构造签名 |
| `DEFINE_GAME_ACCESSORS()` / `DEFINE_COMM_GAME_ACCESSORS()` | 协变访问器 |

## 4. 反例

1. 父类已实现仍复制一份。
2. `DealTimeOutAction` 不调父类直接写。
3. 自建阶段继承已有 Step 但复用旧状态号。
4. 无差异也造 `GameXxxStep` 空壳。

## 5. RC-*

一类：`RC-ZIPAI-INHERIT-DUP`。一类：`RC-ZIPAI-INHERIT-SUPER`。
