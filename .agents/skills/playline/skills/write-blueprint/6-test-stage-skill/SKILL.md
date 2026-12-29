---
name: 6-test-stage-skill
description: 规格期出派生阶 / new 用例 index.md（元信息、管线改什么；FAN 业务继承 KB Index段）。全程无人审。出稿在 3-test-data-skill。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 6-test-stage-skill

runner: `agent` · agent: [`agents/stage-specifier.md`](agents/stage-specifier.md)

规则索引：`../test-design-skill/references/rules.md`（所有权、匹配分流、**Agent↔脚本分工**、质量推进）。全程无人审。
**本步**：阶目录 + **new** 用例管线规格；**exact** 免写用例业务节。FAN 业务真源 = KB **Index段**（`data-schema.md`）。出稿见验证面 `3-test-data-skill`。

## 目录

```text
blueprint/test/6-stages/KB-*/index.md（CLI）
blueprint/test/6-stages/{stage_id}/index.md  {case_id}/index.md
```

子目录集合 = 该批次 / 阶 `in` 用例（exact 可不建子目录）；只放规格 `index.md`，不放 scenario/settlement/fixture。

`index.md` 头部一律 `## 元信息`（两列表 `| 键 | 值 |`）：

| 文件 | 键 |
| --- | --- |
| 派生阶 | 阶段ID、类型、大类、用例、锚点用例 |
| 派生用例 | 用例ID、需求ID、阶段ID、锚点、维度、基于用例、知识库引用、断言档位、配置引用 |

多余键 → `spec_ready` 红。`check` 若发现设计面 `data.md` 或设计面 fixtures 树 → `spec_ready` 红（layout）。

## 阶 vs 用例

| 文件 | 写什么 |
| --- | --- |
| `{stage}/index.md` | 阶梯 must_see/forbid、assets 更改点、用例表；可选 **win组成摘要**（从锚点 `kb_ref` 的 KB 终局摘一行，禁止另编牌） |
| `{case}/index.md` | **元信息** + **改什么**（管线差分）。`inherits_kb_index`（或遗留 `new_requires_kb`）+`kb_ref`：**不写**验什么/限制（读 KB Index段）。其它类型无 Index段时仍可写限制（抄阶梯） |

## 功能

```bash
py -3 <技能包根>/scripts/xc-test/cli.py draft --module <module> [--stage <stage_id>]
py -3 <技能包根>/scripts/xc-test/cli.py draft --module <module> --fill-defaults
py -3 <技能包根>/scripts/xc-test/cli.py check --module <module>
```

- `draft`：阶更改点按 `assets`（无差异写「无」）。FAN+`kb_ref` 用例草稿 **省略**验什么/限制。
- **分流**：
  - **exact**：名和功能项都相同，或本游戏库已有这句功能。不写用例业务节；验证面程序复制那张卡。
  - **new**：功能不同或无卡。写 index；「改什么」写这句功能项（座位/按钮/补牌/本游绑定等）。不抄 KB 牌面全文，不贴 Action DSL（`take=`/`play=`/…）或 `组成：`（过程链属 KB 场景体）。可 `based_on` 种子。**全绿后** promote add；禁止指定前先落未验证卡。遗留 `new_requires_kb=true`：无 `kb_ref` → `spec_ready` 红。
- `spec_ready` **fail**：空壳/模板「改什么」、assets 更改点该写却「无」、须补卡类型无 KB 的 new、占位未填。
- **主链深挖**：主链 new 先 `specified`；主链 exact 跳过本步。禁止灌「正向触发」凑绿。
- 本 Skill 结束自检：new「改什么」含可观察管线差分；FAN 业务节未在用例重复。再交 7-check / 验证面。

## 禁止

硬边界 → `../test-design-skill/references/rules.md`。本步额外：禁止阶段目录写 scenario/fixture；禁止 exact 手写业务规格；禁止未绿先落 KB；只认 exact|new；遗留 `new_requires_kb` 类型禁止 `new` 无 `kb_ref` 充绿。
