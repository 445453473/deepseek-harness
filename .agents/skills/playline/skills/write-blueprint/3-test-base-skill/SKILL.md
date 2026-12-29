---
name: 3-test-base-skill
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 3-test-base-skill

runner: `agent` · agent: [`agents/req-classifier.md`](agents/req-classifier.md)

规则索引：`../test-design-skill/references/rules.md`（ID、枚举、闸、目录）。

**本技能只建流程方法**：步序、完成定义、每步禁止、产物路径。
**业务口径只在 KB**：经 `cli.py features --doc <type>` 打开 `req-coverage` / `scope` / 组合词表 / stages；禁止在本文件复述数量、waived、挂阶判据、组合键含义。

## 解决的问题

还没锁定「要测哪些需求」就开始造用例；需求与阶脱节；阶梯里没有的需求被静默丢弃；游戏级差异逐卡重复写；验收正文反复读、组合未列齐就挂阶；「组合匹配」先猜 `new` 再手改导致双跑 / 过期。

## 分工（硬）

| 谁 | 写什么 | 不写什么 |
| --- | --- | --- |
| 本技能 | A→E 步序、抽取单列名、校验命令顺序、产物表头 | FAN/OP 数量、有无能力怎么判、组合怎么从验收抽出、挂哪一阶 |
| KB `req-coverage.md` | 一次导出字段、三张单填法、分类与挂阶、覆盖 vs 匹配、合法 waived | Agent 跑哪条命令、REQ_ID 怎么编号 |
| KB `composition-vocab` / `fan-stages` / `operation-stages` / 各 `scope` | 词表、主维、类型纳入排除 | 3-req 文件怎么落盘 |

## 必读（各一次）

1. `cli.py features --doc <type>` → 记下 KB 路径（`req-coverage`、`scope`、组合词表）
2. KB `req-coverage.md` **§5～§7**（导出字段、抽取单、分类）
3. 组合词表（仅有组合列的类型）：键序 / 家族判别 / 关系形
4. `1-sources`：按 §5 一次导出后关闭；禁止写表中途再开 `spec` 验收正文

`fan-stages` / `operation-stages`：**整篇不预读**；仅当某类型对不上任何启用阶签名时，打开该类型对应小节。

## 硬流程（顺序不可跳）

| 步 | 动作 | 完成定义 | 此步禁止 |
| --- | --- | --- | --- |
| A | 按 KB §5 一次导出；按 §6 填齐三张单 | 每个启用 OP 阶、每个 `arch.fans` 各一行；有组合列则组合草稿列齐 | 挂阶、写 `3-req`、跑 `fan-match` / `check` |
| B | 按 KB §7 分类并对签名 | 每类型有家族 + 主阶或合法 waived；对签名无「更具体的禁用套」 | 回头读验收；为挂阶改组合 |
| C | 写 `upstream.md` + `requirements.md` | 锚点一项不漏；每个 enabled 阶有 in/waived/unstaged 去向；组合列已定 | 手猜「组合匹配」终值；样例牌键形 KBCARD 代替 FAN 逐项挂阶；写入 deferred 阶 |
| D | 类型 match（FAN=`fan-match --apply`；他类型按名功能扫库）；按匹配**改覆盖** | `disagree=0`；exact（同名同功能）→ 覆盖=复用或基座；new（功能不同/无卡）→ 派生；**只认 exact|new** | 手改组合/挂阶；异名近邻当 exact；有同名同功能仍写派生 |
| E | `check` 一次 | `req_ready` 绿再进 4-case | 先 check 再 fan-match；跳过 `--apply` |

写表时「组合匹配」可暂填任意合法枚举（如 `new`）作占位；**步 D 必须 `--apply` 回写**，并按 `req-coverage` §7.7 / `new-game-onboarding` **改「覆盖」列**。禁止手抄建议、禁止跳过 apply 直接 check。
不采纳某行建议：apply 之后再手改该行，并在「来源」写理由（闸认）。

校验：

```bash
PYTHONPATH=scripts/xc-test py -3 <技能包根>/scripts/xc-test/cli.py fan-match --module <module> --apply
PYTHONPATH=scripts/xc-test py -3 <技能包根>/scripts/xc-test/cli.py check --module <module>
```

## 产物

### 1. `3-req/upstream.md`

| 上游ID | 类型 | 名称 | 出处 | fan_id |
| --- | --- | --- | --- | --- |

- 上游ID = 插件 `upstream` 锚点形式；闸与 `arch.yaml` / `spec.yaml` 逐项比对，一项不漏。
- `fan_id` 写该行编号，与上游ID 中的编号相同。出稿或数据闸发现结算绑定为空时，按本阶来源或名称用这一列补上；已有编号不改。列空时仍从上游ID 取编号。
- 取哪些 brief 条目：按 KB 纳入范围；无关可 waived 并写依据；禁止静默丢弃插件必扫锚点。

### 2. `3-req/requirements.md`

| REQ_ID | 类型 | 阶段ID | 大类 | 小类 | 功能 | 家族 | 组合 | 关系 | 组合匹配 | 挂阶建议 | 需求说明 | 条件 | 用例维度 | 来源 | 覆盖 | 状态 |

人读列用中文：家族写词表中文名（勿写 `FS`/`FT`）；用例维度写 `正向`/`边界` 等（勿写 `POS`）；状态写 `纳入`/`不做`；大类写 `主链` 等；组合匹配写 `原样沿用`/`本游戏新写`（只认 exact|new）。标题 `# 需求（N）` / `# 上游（N）` 由 `check` 与 `fan-match --apply` 规范化回写；脚本读回自动转机读码。
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |

- 纳入 / 数量 / 覆盖 / waived / 挂阶：**全部按 KB**（`req-coverage` + `new-game-onboarding` + 类型 `scope`）。
- 「组合匹配」终值：**只认** `fan-match --apply`（或不采纳 + 来源理由），禁止凭感觉写 exact/new。
- 「覆盖」（全类型）：**有同名同功能卡 → 复用/基座**；仅无卡 → 派生。禁止「挂阶一律派生」；新插件默认 `kb_first: true`。
- 写表只转写抽取单与分类结果，不重读 sources。
- ID / 维度 / 禁用套不入表：见 `rules.md`。
- 阶梯完整性：每个启用阶须有去向；缺即 `req_ready` 红（硬流程 C）。

### 3. `3-req/base-diff.md`（可选）

| BD_ID | 差异 | 影响卡 | 依据 | 改法 |
| --- | --- | --- | --- | --- |

- 影响卡须在 `kb-catalog.json`；模块配置差异写 `2-common/config.md` 测试取值，不写这里。

## 禁止

- 禁止在本技能正文写业务细则——去 KB。
- 禁止丢弃上游条目：挂不上 `待挂阶`，不测 `waived`。
- 禁止未列完类型插件事实单就挂阶或跑 `fan-match`。
- 禁止写表中途第二次打开 `spec.yaml` 验收正文。
- 禁止跳过 `fan-match --apply` 用手改「组合匹配」对齐建议。
- 禁止把本表写成用例表；禁止给基座 / 复用行挂阶。
- 禁止数字叶阶段、中文 ID、禁用套阶段入表。
- 禁止差异非空写 `exact`；禁止为挂阶改写需求组合。
