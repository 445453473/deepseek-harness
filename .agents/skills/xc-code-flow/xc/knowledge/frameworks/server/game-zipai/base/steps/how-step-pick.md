# 步骤选型与复用（how-step-pick）

见对照。

## 1. 对照

- 对照：需求点名一个能力时，复用哪个已有 Step、何时才新建、类名怎么定。
- 不对照：具体焊边顺序、动作优先级。

## 2. 做法

1. 先按 `fact-steps` 找同职责 Step；框架/公共层已有就直接复用或轻派生。
2. 动作类一律继承 `PowerStep`，并由 `ActionStep` 调度；不要新造平行调度器。
3. 只有出现新阶段（框架没有对应状态）时才新建 `Step`，并在 `GameStateEx` 登记。
4. 类名用 `Box`/`Gold` 前缀或玩法前缀，避免与框架类同名；父类同名时用 `using` 或完整限定。
5. 需求里没有的 Step 不生成。步骤单元不预制名单：名字由焊环步骤链已有的 Step 推出，`UNIT-S-` 加上去掉下划线后的大写。没有独立步骤的能力挂到已写着该原卡的步骤上，禁止按能力名另建单元（`RC-UNIT-FROM-STEP`）。配置、数据、定义这些非步骤落点不在本卡展开。
6. 新建 Step 至少实现：构造、`Execute`、`GetStateEnum`、`GetStateName`、`OnRelink`；动作类再加权限口。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `fact-steps` | 先查已有 Step |
| `PowerStep` | 动作基类 |
| `ActionStep` | 唯一动作调度 |
| `GameStateEx` | 新阶段登记 |
| `CreateStep<T>` | 注册 |

## 4. 反例

1. 已有 `PungStep` 又造一个 `GamePungStep` 空壳。
2. 新动作自建 `ActionMgr`。
3. 需求没提到的 Step 按模板全量生成。
4. 新阶段复用基础状态号。

## 5. RC-*

一类：`RC-ZIPAI-STEP-PICK`。
