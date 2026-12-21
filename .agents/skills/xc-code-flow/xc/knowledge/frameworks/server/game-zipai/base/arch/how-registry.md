# 名册推导与单元拆分（how-registry）

见对照。

## 1. 对照

- 对照：从需求与代码名册推导出“有哪些步骤单元、数据单元、配置单元”，以及如何分配到 OU。
- 不对照：具体规则、函数体、结算公式。

## 2. 做法

1. 先读 `fact-registry` 的真实名册来源，再按需求补充候选。
2. 变更面枚举顺序：`step` → `data` → `config` → `algorithm` → `settle` → `protocol` → `logic`。
3. 每个可独立生成、编译、测试的代码单元 = 1 个 OU：
   - 一个 Step 类 = 1 个 OU；
   - 一个 Data 聚合 = 1 个 OU；
   - 一个 Algorithm 模块 = 1 个 OU；
   - 一个结算装配 = 1 个 OU；
   - 协议/配置/注册可合并为装配 OU。
4. 依赖方向：`config/define` → `data` → `context/algorithm` → `step` → `logic`；同层无依赖可并行。
5. 需求 ID 主归属唯一：每条需求只能出现在一个 OU 的 `primary`；提供数据但不主实现写 `contributes`。
6. 需求里没有的步骤/动作/番型/配置，一律跳过，禁止按模板补默认。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `units.yaml` | 单元名册产物 |
| `owns.primary` / `owns.contributes` | 主归属 / 贡献 |
| `depends_on` | OU 依赖边 |
| `contract_refs` | 契约引用 |

## 4. 反例

1. 按文档类型拆 OU（一篇文章一个 OU）。
2. 同一条需求在两个 OU 都写 `primary`。
3. 需求没点名却按 `step.yaml` 的固定 modules 全量派发。
4. 忽略 `InitStepForBox/Gold` 的差异，只拆 Box。

## 5. RC-*

一类：`RC-ZIPAI-REGISTRY-DERIVE`。一类：`RC-ZIPAI-OWNERSHIP`。
