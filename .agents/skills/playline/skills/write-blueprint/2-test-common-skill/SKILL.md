---
name: 2-test-common-skill
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 2-test-common-skill

runner: `agent` · agent: [`agents/common-builder.md`](agents/common-builder.md)

规则索引：`../test-design-skill/references/rules.md`（`2-common` 列与叠加顺序）。

## 解决的问题

公共项若按类型各写一份会分叉；全局门槛与单条需求自身限制必须分开；模块级配置差异若逐卡改会让 exact 卡被迫改编。

## 功能

Agent 写三张表，每行稳定 ID 与来源。真源是 `1-sources` 的 hld / assets / 模块规则，以及本层三张表；**没有** `features --doc common`（该 CLI 只服务 `operation` / `fan` / `shared` 类型插件）。

| 文件 | ID | 列 |
| --- | --- | --- |
| `config.md` | `CFG-*` | ID、key、含义、取值、默认、测试取值、影响类型、来源 |
| `settlement.md` | `SET-*` | ID、公式、变量、加倍项、适用类型、来源、状态 |
| `hu-prereq.md` | `HUP-*` | ID、门槛、说明、适用范围、来源、状态 |

- 全局门槛只写 `hu-prereq.md`；需求行只引用 `HUP-*`。
- `测试取值`：本模块测试统一配置值（`—` = 用默认）；键须在模块规则内。叠加：模块规则 ← 测试取值 ← `case_config` ← 卡「配置变更」。不构成卡数据差异。
- `能力 switches`（如 `chi→claim开关键`）默认关且阶梯启用 `*CHI*` 时：**测试取值必须 true**，否则 `req_ready` 红（避免claim窗静默无权限）。
- 上游查不到 → `waived` 并在来源写明缺口，不编造。

校验：`check` 写 `runtime/test/2-common/{index.yaml,check.json}`（ID 唯一、前缀合规、来源非空、状态 `in` / `waived`、测试取值键存在），并入 `req_ready`。

## 产物

| 路径 | 写者 |
| --- | --- |
| `blueprint/test/2-common/{config,settlement,hu-prereq}.md` | Agent |
| `blueprint/runtime/test/2-common/{index.yaml,check.json}` | CLI |

## 禁止

- 禁止把全局门槛写进某条需求的组成。
- 禁止在本技能写任何业务内容（具体配置键、取值、门槛、公式）。
- 禁止按当前阶裁切这三份文件；禁止 CLI 覆盖 Agent 写的 md。
