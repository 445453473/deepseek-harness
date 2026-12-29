# 阶段口径表（settle / zhuang / window）

> 用途：把「结算分项、庄家流转、窗口交互」这三类**设计决策**落在模块 runtime，不写回 brief。
> 本文件只给结构与校验口径，具体内容由 Agent 依 spec / hld / 知识库填写；脚本只校验结构，不做语义判断。

## 何时必填

| 表 | 必填条件 | 缺失后果 |
| --- | --- | --- |
| `blueprint/runtime/settle_matrix.yaml` | 本轮有结算分项（`dd_step_result` 存在） | `dd_step_result` 不得出「逐分项口径表」以外的写法；6-check 阻断 |
| `blueprint/runtime/zhuang_fsm.yaml` | 本轮有庄家流转 / 开新局（`dd_step_zhuang` 或 ST-010 类阶段存在） | 只写本局差异；通用口径由知识库提供 |
| `blueprint/runtime/window_matrix.yaml` | 设计者对照概要确认本轮有窗口交互 | 子窗口口径用于跨篇核对 |

## settle_matrix.yaml

```yaml
version: 1
enum_source: blueprint/server/dd_define.md   # 分项枚举来源文档
enum_prefix: kSettleItem                     # 枚举前缀（可换成 kSettleItem/kScoreItem 等）
cap_method: CheckCap                         # 封顶函数名；写了才核对「只截应封顶项」
excluded:
  - id: kSettleItemNone
    reason: 占位值，不参与结算
items:
  - id: kSettleItemXxx        # 必须逐字来自枚举
    name: 分项中文名
    payers: scope             # scope|single|all_except_self|fixed
    mult_source: fan_point    # fan_point|config:<key>|fixed:<n>
    cap: true                 # 是否参与封顶
    relation: main            # main|add|standalone
    notes: 一句话口径
```

校验：`id` 唯一且非 excluded；`payers` / `relation` 取值在闭集；`mult_source` 匹配 `fan_point|config:<key>|fixed:<n>`；`cap` 为布尔；枚举文档中每个 `<enum_prefix>*` 必须被 `items` 或 `excluded` 覆盖。

## zhuang_fsm.yaml

通用口径（庄家流转、末局、结算时序）由知识库提供，**模块表只写差异**。

```yaml
version: 1
inherits: base/steps/fact-zhuang   # 通用基线卡
overrides:                          # 只写与本局不同/必须点名的段
  first:
    source: config                  # config|host|random
    config_key: <配置 key>
  next:
    rule: winner                    # winner|pao_seat|order|fixed
  lian_zhuang:
    condition: huang_zhuang         # huang_zhuang|same_hu_seat|none
    max: 0
```

校验：`inherits` 必填；`overrides` 的键只能是 `first` / `next` / `lian_zhuang` / `last_round` / `end`，每段非空；`next.rule` 取值在闭集。无 `inherits` 时必须写全五段（兼容旧表）。

## window_matrix.yaml

```yaml
version: 1
windows:
  - id: <窗口名>             # 唯一
    opens_at: <阶段>          # 取自 hld_flow 的 Step
    withdraw: <取消规则>
    submit_message: <消息名或 —>
    result_message: <消息名或 —>
    can_hu: conditional      # true|false|conditional
    can_peng: false
    extra_mult: <叠加倍数口径>
    notes: 一句话口径
```

校验：`id` 唯一；`opens_at` 在 `hld_flow.md` 的 Step 清单中；消息名在 `hld_proto.md` 冻结表中，无消息填 `—`；`can_hu` / `can_peng` 取值在 `true|false|conditional`。

## 三张表的执行属性

| 表 | 属性 | 说明 |
| --- | --- | --- |
| settle_matrix | **执行型** | 生成 `assertions.yaml`，land-source 静态核对分项落行 / 封顶范围 / 配置闭合 |
| zhuang_fsm | **声明型** | 流程状态由框架 Step 承担、模块只在 `JudgeZhuang` 覆盖首局来源；只做结构校验，不另设执行断言 |
| window_matrix | **声明型** | 窗口行为在对应 Step 的详设与代码里；表用于交叉核对可胡/可碰/叠加倍数，不单独执行 |

## assertions.yaml（blueprint 产物，land-source 消费）

```yaml
version: 1
source: blueprint/runtime 口径表
assertions:
  - id: A-ITEM-COVERAGE      # 分项必须在代码有落行引用
    kind: item_coverage
    params: {ids: [kSettleItemXxx]}
    via: 代码 token
  - id: A-CAP-SCOPE          # 封顶函数只截 cap=true 的项
    kind: cap_scope
    params: {capped: [...], excluded: [...], method: CheckCap}
    via: 封顶函数体
  - id: A-CONFIG-CLOSURE     # 配置 key 必须有 Set/Get 或字面量
    kind: config_closure
    params: {keys: [...]}
    via: 配置 key 或 Set/Get 访问器
```

由脚本从三张表生成，手工补充的断言（id 不同）会保留。断言表早于口径表时，land-source 报告会提示重建。

## design_decisions.yaml（设计裁定表）

冲突（两篇口径不一致 / 口径对但无实现口 / 实现链断）必须逐条裁定，不许留散文。

```yaml
version: 1
decisions:
  - id: Q-XXX
    question: 一句话冲突
    authority: brief | 知识库 | 框架 | dd_<篇>     # 裁定依据，优先级：brief > 知识库 > 框架 > 参考实现（仅提示）
    decision: 一句话结论
    landing: contract | blueprint | land-source | framework  # 改哪里
    evidence: 落点#符号                             # 可核对
    status: decided | deferred | open
    code_status: done | pending                     # decided 时必填
    defer_reason: 只有 deferred 需要
```

校验：`status=open` 阻断写码；`decided` 必须有 `evidence` 与 `code_status`；`deferred` 必须有 `defer_reason` 与 `landing=framework` 或显式去向。

## 生成与校验

```bash
py -3 <技能包根>/skills/write-blueprint/6-blueprint-check-skill/scripts/tool-dd-seed-runtime-rules.py \
  --module-dir run/<module>

py -3 <技能包根>/skills/write-blueprint/6-blueprint-check-skill/scripts/tool-dd-check-runtime-rules.py \
  --module-dir run/<module>
```

seed 只出 `<name>.seed.yaml` 骨架，不覆盖已存在的正式表。
