<!--
@xc.asset id: design-detail-pub-client-stage
@layer: publish
@stage: dd
@profile: game-mahjong
@purpose: 3-design 客户端 0-stage 原子型说明模板
@consumers: design-detail-client-stage-skill, 1-6 client module skills
-->

# {stage_name}（客户端设计）

> 阶段 ID：`{stage_id}` ｜ 来源：`{stage_source_path}`
> 断言版本：2
> 有改动原子：{有改动原子列表}（共 {N} 个）；其余 {M} 个为无改动。
> 排除服务端原子：{S} 个（不在客户端设计范围，需求见 1-spec）。
> 结构：无改动原子 = 原子需求 + 实现方式 + 链路；有改动原子 = 原子需求 + 实现方式 + 断言与依赖 + 链路 + 机器契约。`归属`：`新增` = 本次要改这个符号（方法体，以及新声明的字段、getter、私有方法、辅助类型、接口新字段，各占一行并成为契约目标）；`基座` = 这一行的行为该符号已经会做。`依赖符号` 只写已有且本次不新声明的调用。`find` 查到符号只说明方法存在。整张原子标无改动仅当原卡 `差异` 为「无」且验收与基座方法现有表现一致；做不到验收的张数、角标、排序、文案时禁止写「沿用基座既有分支」。本地落点只写归属=新增的符号。基线和资源目录都没有的 View 先写 `Class.initUI`；界面名与入口加载名单见知识库 `step/fw-step-view.md`「新界面加载登记」。
> 每个原子标题带变更标记：`〔无改动〕` / `〔有改动：N〕`；`变更` 行与链路 `归属=新增` 行数一致。下游先读标记，`无改动` 直接跳过。
> 同一原子内的重复链路按首个 `类/方法` 合并；`实现方式` 汇总客户端职责、相关链路、本次改动与本地落点。
> 分类口径：cmd/define/game-data/protocol 为数据与协议；ui 仅当实现落到 `.xml` / `ui://`；原子上的 `FGUI交付` 不进链路；interaction 为实际交互代码；none 为纯服务端。

> `{atom_id}` 只抄需求标题里的原卡 ID。没有功能点时不写下面的功能点分组。

## `{fp_id}` {fp_name}

### `{原卡 ID}` {卡名}〔{无改动 | 有改动：N}〕

#### 原子需求

| 字段 | 内容 |
| --- | --- |
| 变更 | {无（全部为基座，可跳过） | 有：N 条新增/修改链路（见链路 `归属=新增` 行）} |
| 触发条件 | {触发条件} |
| 客户端交互 | {客户端交互} |
| 限制禁止 | {限制禁止} |
| 异常重连 | {异常重连} |
| 职责域 | {client | both} |
| 验收 | {验收} |

#### 实现方式

- 客户端职责：{客户端做什么、不做什么；无独立实现写“客户端无独立实现，按服务端结果展示”}
- 相关链路：{消息/事件/玩家操作名，用、分隔；无则“无既有客户端链路”}
- 本次改动：{新增/修改的分支与做法；仅当差异为「无」且基座方法已经能做验收时写“无，沿用基座既有分支，不新增客户端判定”，并写出该符号和它已经能做的验收句}
- 本地落点：{Class.method，用、分隔；无则“无；客户端只按服务端结果渲染”}

#### 断言与依赖

- 合并策略：`stacked-listen` / `rename` / `merge-body` / `overload-extend` / `add-new` / `replace-declared`；无同名写“无”
- 监听事件：{解析该消息的 Cmd 所派发的事件；点击、开局、重置、重连不要求与参数消息同名；实时和重连同时存在时写两个。无则“无”}
- blocked_by：{前置原子 ID 或 `2-arch`；无则“无”}
- 依赖符号：{已经存在、本次不新声明的调用；新声明的字段/getter/私有方法/辅助类型/接口新字段禁止只写在这里；无则“无”}

不写断言表。

#### 链路

| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |
| --- | --- | --- | --- | --- | --- |
| 1 | {消息名/事件名/玩家操作} | {cmd/define/game-data/protocol/interaction/ui/none} | {Class.method 或 无（原因）} | {写哪个字段、调哪个方法、派发哪个事件、切哪个节点/控制器} | {基座/新增} |
| 2 | {消息名/事件名/玩家操作} | {cmd/define/game-data/protocol/interaction/ui/none} | {Class.method 或 无（原因）} | {具体行为} | {基座/新增} |

#### 机器契约（可选：省略后由 contract-migrate --only-missing 生成）

```yaml
contract_version: 1
steps:
  - step: 1
    category: {cmd/define/game-data/protocol/interaction/ui/none}
    target:
      file: {assets/<client_res_id>#script/...ts}
      symbol: {Class.method / Enum.Member / ConstName}
    action: {edit/create/delete/no-change}
    change: {add/modify/delete/override-baseline}
    current_state: {absent/baseline/extension}
    owner: {归属键}
    guard: {守卫常量 / 空}
    merge_mode: {stacked-listen/rename/merge-body/overload-extend/add-new/replace-declared/空}
    events: []
    field_writes: []
    dependencies: []
    blocked_by: []
    how: {具体写哪个字段、调哪个方法、派发哪个事件}
```

### `{atom_id}` {atom_name}〔{无改动 | 有改动：N}〕

#### 原子需求

| 字段 | 内容 |
| --- | --- |
| 变更 | {无（全部为基座，可跳过） | 有：N 条新增/修改链路（见链路 `归属=新增` 行）} |
| 触发条件 | {触发条件} |
| 客户端交互 | {客户端交互} |
| 限制禁止 | {限制禁止} |
| 异常重连 | {异常重连} |
| 职责域 | {client | both} |
| 验收 | {验收} |

#### 实现方式

- 客户端职责：{...}
- 相关链路：{...}
- 本次改动：{...}
- 本地落点：{...}

#### 断言与依赖

- 合并策略：{...}
- 监听事件：{...}
- blocked_by：{...}
- 依赖符号：{...}

不写断言表。

#### 链路

| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |
| --- | --- | --- | --- | --- | --- |
| 1 | {消息名/事件名/玩家操作} | {cmd/define/game-data/protocol/interaction/ui/none} | {Class.method 或 无（原因）} | {具体行为} | {基座/新增} |
