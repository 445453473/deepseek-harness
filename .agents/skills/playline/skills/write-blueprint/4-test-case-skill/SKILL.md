---
name: 4-test-case-skill
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 4-test-case-skill

runner: `agent` · agent: [`agents/case-matcher.md`](agents/case-matcher.md)

规则索引：`../test-design-skill/references/rules.md`（来源四类、ID、闸、`4-case` 双文件、Agent↔脚本分工、质量推进方法）。
**无可用卡 / 派生场景怎么写**：只读 `cli.py features --doc <type>` 与 KB `ladder/req-coverage`、`new-game-onboarding`，禁止在本技能复述类型业务口径。

## 解决的问题

用例范围不清：基座已有的用例重复造，扩张项没先找现成卡，知识库卡被硬套进阶梯。基座决策与派生挂阶混在一张表里推进困难。

## 产物

| 文件 | 写入来源 |
| --- | --- |
| `blueprint/test/4-case/base-cases.md` | `基座` / `复用`（含 `excluded`） |
| `blueprint/test/4-case/derived-cases.md` | `派生` |

禁止创建或编辑 `4-case/cases.md`。两文件列集相同；允许仅有表头、0 行。

## 功能

**优先脚手架（机械表行）：**

```bash
py -3 <技能包根>/scripts/xc-test/cli.py cases scaffold --module <module> [--force]
```

- 基座全覆盖 + 派生维表 + 锚点链。本游戏库已有同名功能项 → exact 那张，父卡不出 `-M01`。
- **分流（硬 · KB 优先 · 全类型）**：身份=`名：功能项`。`exact` = 同名同功能、免定义、**程序复制** KB；`new` = 功能不同或无卡（含同名不同功能、异名近邻），可 `based_on` 种子；**只认 `exact`|`new`**（`-M01`/adapt 须迁 exact 或 new）。口径：`ladder/new-game-onboarding.md`。
- **起点阶**：有同名同功能卡 → exact；否则 new + 依据。
- 脚手架：库存行只 exact；模块差分不产 `-M01`。`quality_exact_conflict`：仍 exact 但 assets 迫使功能变 → 红，须改 new。
- 已有表须 `--force` 覆盖。功能项不同不得标 exact。只差措辞/张序等非功能差，仍 exact。

一次写齐，**写序固定**，按序判定来源：

1. 基座 → 写入 `base-cases.md`：`kb-catalog.json` 中本基座 `extends` 链上各库、启用类型的每张卡恰好一行，来源 `基座`、状态 `in`。父库在前，当前基座在后。需求没写不等于冲突，默认纳入。链外库的卡不进基座全覆盖。
2. 逐卡定去向。名 = 用例维度冒号前（没有这格时用番型名或动作），功能项 = 冒号后。识别见 `replay-table/gamelogic/7-test-kb-evolve-skill/references/policies/promote-writeback.md`「名和功能」。
   - 名和功能项都与库里某张卡相同 → `exact`，`kb_ref` 指那张。本游戏库已有这句功能时指本游戏库，不指只有同名的通用基座卡。
   - 同名、功能项不同，或异名近邻，本游戏库还没有同名同功能句 → `new`（覆盖=派生；可 `based_on` 同名旧卡）。只认 `exact`|`new`。
   - 功能本游不存在，或与本游需求冲突、模式 / 人数未启用 → `excluded`，「依据」写出处 + 原因。
   - 来源措辞、手牌张序、验什么没变的牌面重排不算功能项差，仍 `exact`。
3. 复用 → 追加 `base-cases.md`：覆盖=复用的需求，在他基座卡中按名和功能项找（判据见 `cli.py features --doc <type>`；类型插件先 `fan-match`）。名和功能项都相同 → `exact`。功能项不同 → 本游戏库已有同名同功能则 `exact` 那张，还没有则 `new`（派生）。
4. 派生 → 写入 `derived-cases.md`：**仅**覆盖=派生且库中无同名同功能的需求；按 ladder 启用阶一阶一锚点。有卡需求应在 3-req 写成复用/基座，进 `base-cases`。脚手架对「仍标派生但有卡」的种子**迁入 base**（tips 提示改覆盖）；派生表挂 exact → `case_ready` 硬红。

| CASE_ID | 来源 | 状态 | REQ_ID | 类型 | 阶段ID | 锚点 | 用例名称 | 条件 | 维度 | 基于用例 | 知识库匹配 | 知识库引用 | 组合差异 | 改什么 | 依据 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |

知识库来源行（基座 / 复用，仅 `base-cases.md`）：

- `exact`：CASE_ID = 知识库ID，改什么 `—`；**免定义**；验证面 `data` **程序复制** KB 卡（不写 6-stages 用例 index）。
- 只认 `exact`|`new`；表上 `adapt`/`-M01` → 硬红，迁 exact 或 new。
- 阶段ID / 锚点 / 基于用例写 `—`；维度取卡/挂阶「边界」列中文：`正向`→`POS`，`边界`→`BND`，`多候选`/`多个`→`MULTI`（人读「负向」一律 `POS`）；**禁止**新写 `NEG`；进批次 `KB-*`。
- 基座行 `kb_ref` 限本基座 `extends` 链，复用行限链外库。REQ_ID 可空；可挂任一 `in` 需求。
- `组合差异`：有组合列的类型写相对引用卡的组合键差，否则 `—`。
- 跑后 `inherit_conflict`：改 `excluded` 写依据，或转 `new`（功能不同进派生）。

派生行（仅 `derived-cases.md`）：

- CASE_ID 前缀 = 阶段ID；人数不进 ID；废弃保留 ID，改挂阶段 = 新用例。
- 每阶恰好一个锚点；每个 `in` 需求 × 每个维度至少一行。`unstaged` / `waived` 需求不写用例。
- **改什么单差分（硬）**：只读 KB `ladder/req-coverage` §3 指针 → `fan-stages`「派生改什么单差分」与 `composition-vocab`；禁止在本技能复述组合键/大类口径。
- 基于用例：锚点取阶梯「基于阶」用例（或基座覆盖后的 KB 用例 / 基准例）；非锚点同阶或依赖闭包内或 KB 来源；禁止成环。
- 可选：有近邻/同名旧卡可 `based_on` 作种子；多卡交集（`A+B`）一律派生 `new`。
- **`知识库匹配=new`（按插件）**：默认 `new_requires_kb=false`：Agent 写验什么/限制/改什么与后续 scenario（只在 run）；**禁止**指定前先落未验证 KB 卡；全绿后 promote `add`。遗留 `new_requires_kb=true` 类型才须先补卡再 exact。禁止有卡仍标 new，也禁止盲 copy 非同名同功能卡为 exact。

校验：`check` 合并两表 → `runtime/test/4-case/{index.yaml,relations.yaml,check.json}`（`case_ready`：基座全覆盖；行错挡本阶及下游；解析/ID/成环挡整模块）。

## 落表后自检（进 check 前）

- [ ] 每个覆盖=派生且对应 `in` 的需求，在 `derived-cases.md` 有维度行
- [ ] 每阶恰好一个锚点
- [ ] 无可用卡阶：`知识库匹配=new`，依据非空；有卡阶不得仍为强制 new（见 KB `req-coverage` §3）
- [ ] 未再写 `cases.md`；基座/派生未写错文件

## 回流

| 变更 | 改哪个文件 |
| --- | --- |
| `excluded`  / `BD-*` 依据 | `base-cases.md` |
| 派生锚点、`基于用例`、阶维度行 | `derived-cases.md` |

## 禁止

硬边界与匹配分流 → `../test-design-skill/references/rules.md`。本步额外：禁止再写 `cases.md`；禁止派生行写入 `base-cases.md`、基座/复用行写入 `derived-cases.md`；禁止本技能复述类型业务口径。
