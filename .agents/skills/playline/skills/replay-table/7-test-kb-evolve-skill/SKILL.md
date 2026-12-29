---
name: 7-test-kb-evolve-skill
description: 通过用例回写知识库：定 confirm/fix/add/pending，卡格式合 data-schema，有证据才 apply，一事一地。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 7-test-kb-evolve-skill

**回写标准（必读）**：`references/policies/promote-writeback.md`（含**卡格式标准** + KB 优先）
编排指针：`../test-gamelogic-rule-skill/references/rules.md`「promote」。后置于 fixed；不改本次 run 证据。
卡分节真源：`_common/<feature>/rules/data-schema.md`（Index段 + 场景体）。

## 步骤与完成条件

1. **逐条定种**。先认名和功能项（promote-writeback「名和功能」）。说不清 = `pending`，不进 `--apply`。
   - 名和功能项都与已有卡相同 → 过滤，不另开。正文也一致 → `confirm`（含 base/reuse exact；不写库）
   - 同名、功能项不同，本游戏库还没有这句功能 → `add` 到**本游戏库**。用例维度写成 `原名：功能项`；`kb_id` 合类型标准
   - 本模块基座卡需覆盖且已通过，且差分要覆盖这张卡 → `fix`（不覆盖通用基座里别的游戏还在用的卡）
   - 派生表仍挂 exact → **先**收口覆盖/迁 base（`derived_exact`），再定种
   - 只改来源措辞，或只改手牌张序、验什么没变 → `pending`。不覆盖通用基座
2. `promote --kind CASE=…` → `promote.json` 里这些用例有 kind，`kind_by=agent`。没有 `--kind` 的 promote 直接退出，不生成计划。
3. 对照 **promote-writeback** 清单；证据齐则 `promote --apply` → applied，或跳过原因入报告。同名同功能已有卡时 `--apply` 不再开卡。`pending` 不进这次回写。
4. `kb --check` + 抽查刚写 data / index → 无 `[kb]` 红；Index段齐、无管线垃圾；本阶有用途时用例维度=用途句；settlement/knowledge/composition **未被**本次改动。
5. 若 CLI 给出 `coverage_tips`，或 `add` 新增本游 KB 卡导致重跑 `check` 时 `case_ready` 回红（`kb_available`/`kb_match`/`base_cover`）：下轮在 `4-test-case-skill` 将对应行迁入 `base-cases`（3-req 覆盖改复用）、调整派生 `new` 行及 `based_on`，再跑 `5-plan → 7-check` 复绿。

| 种类 | 何时 | 写什么 |
| --- | --- | --- |
| `confirm` | 同名同功能，正文与卡一致 | **不写** KB |
| `fix` | exact 绿、本模块基座卡需覆盖 | 只覆盖 `data`（齐 Index段+场景体）；本阶有用途时，用例维度写成这句用途 |
| `add` | 同名、功能项不同，本游戏库还没有这句 | 新 `data`（合 data-schema）+ index 一行；用例维度写成 `原名：功能项`；kb_id 合 pattern |
| `pending` | 说不清功能项 | **不写盘** |

```bash
py -3 <技能包根>/scripts/xc-test/cli.py promote --module <module> --kind CASE=confirm|fix|add
py -3 <技能包根>/scripts/xc-test/cli.py promote --module <module> --apply
py -3 <技能包根>/scripts/xc-test/cli.py kb --check
```

## 硬边界（正说）

- **仅** census 全绿且 `program-defects.json` items 空（无未复验 handed_off 失败）才可 promote；缺陷未清禁止回写。
- 只回写 **scenario → `*/data` Index段+场景体**；index 只登记列。
- 类型插件ID/期望结算只在 settlement；倍数在 knowledge；组合在 composition——promote **不写**。
- 读序对齐 `_common/README.md` 学习脊柱；禁止把 CONSUME/families 当教材入口。
- 同名同功能用 `confirm`，不另开卡。同名不同功能 `add` 到本游戏库。基座口径用 `fix`。
- 不写实跑证据、管线 case_id、Agent 备注进 KB。
- 新卡分节与 `kb_id` 必须合 data-schema / `ids.kb_id_problem`。

细节与清单 → `references/policies/promote-writeback.md`。
