---
name: fan-regen-skill
description: 清理或重生模块 FAN 用例；需求番型表未齐、清库后夹具或回放失败时，按已裁剪阶梯重落结算正向用例。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# fan-regen-skill

> **恢复编排**（contract 类型插件表 缺口 / 清库后按枚举重生）。**不是**单卡小修入口。
> **业务知识** → `_common/fan/rules/case-authoring.md`
> 单卡 `case_defect`：默认 `case-authoring` + `3-test-data` / `6-test-fixed`；**勿**整包 regen。
> 写卡/limits → `3-test-data-skill`；编码 → `4-test-fixture-skill`；回放 → `5-test-run-skill`；分类 → `6-test-fixed-skill`；promote → `7-test-kb-evolve-skill`（本 skill ⑨ 只提醒，不替代）。

## 何时用

- 清了 `3-data` / `4-fixtures` / run 态，要按本游枚举重新造齐 FAN
- `in` 类型插件大面积缺卡/缺稿，encode/回放红，需要按既定序推进而不是按 ladder 全表开造

## 何时不用

- 单阶/单卡失败 → `6-test-fixed` + 改 3-data
- 仅 promote / 回写 KB → `7-test-kb-evolve-skill`
- 设计匹配未定 → 先设计面 `4-case` / `6-stage`，再造数

## 范围（流程裁决）

1. 只收 `requirements` honor **类型插件 + status=in**（对齐 `contract 类型插件表`）。
2. **跳过** `waived` / `no_fan_in_stage`（设计裁切，不是验证 `blocked`）；不要 draft 已替换的阶名。
3. 验收：每条 `in` → `exec=passed`；仅当能力/硬规则永久禁止时 `blocked`+reason（见下）。
4. 新 KB 卡须过 `kb --check`；优先经设计表 `kb_ref` 挂上再 draft。

## 重生序

```text
① 列 in 清单（阶段去重；允许多 REQ 同阶）
② KB：先按名和功能项查库（番型名或用例维度冒号前 = 名，验什么的规则句或冒号后 = 功能项）。同名同功能 → exact 那张，不新写。同名不同功能且本游戏库没有 → 写入本游戏库，用例维度 `原名：功能项`，再 `kb --check`。功能项相同就 exact，不因管线差别另开卡
③ 删 scenario/verified 后 data --draft → 3-data
④ 按 case-authoring.md 手修牌面/垫牌/模式/配置变更/结算win法行
⑤ limits
⑥ fixtures --stage（须 data_ready）
⑦ env → so-prep → run --stage
⑧ 失败：fixed 分类 → 改 3-data（业务）→ fixtures → run --rerun
⑨ 稳定后交 kb-evolve / promote（settlement 不 promote）
```

- 跟 `check` 的 `next:`：该 fixtures/run 时不要空转 draft。
- 批量：按 `order.yaml` 拓扑只跑 **未 passed 的 in 阶**；单卡失败单卡 rerun。

## 闸与旁路

| 现象 | 正确 | 紧急旁路（须标明；清理后禁止依赖） |
| --- | --- | --- |
| data_ready 红但卡已可编 | 修 settlement/limits | **仅紧急**：软 patch check+status 后 fixtures；事后必须全量 `check` + 重 encode |
| fixture_ready 未刷新 | check 或 fixtures 成功后刷新 | 跑前写 status fixture_ready=pass（事后重 encode） |
| case_ready/baseline 挡 draft | 修设计面匹配 | draft 不代替设计闸绿 |
| requires 未 passed | 先跑依赖 | 禁止假 passed |

旁路后清理重跑：**以 scenario/KB 重 encode**，不信任先前 status；禁止把软 patch 当常规流程。

## failed → 谁改

| 症状 | 流程动作 | 业务改哪里 |
| --- | --- | --- |
| 超张 / 中途pengwin窗 / 缺win法行 | `case_defect` → 改 3-data → fixtures → rerun | `case-authoring.md` §2–5 |
| 摸win张仅 power=4，开关可开 | 同上，先开模式/配置 | `case-authoring.md` §4 |
| 摸win张仅 power=4，规则永久禁 | `record` **blocked**+reason；不计空转 failed | — |
| 有win权仍无结算 | 疑 `server_defect`；带 evidence | 不改期望凑绿 |
| 成win但对拍类型分 | 断言跳过表字段；不改 SO | `fixture.md` |

## 自检

```text
□ in 条数对齐 contract 类型插件表 应对测项
□ 每条 in 有 scenario；结算启用则win法行非空
□ fixture.rule 与卡模式/配置变更一致
□ in 阶 exec=passed 或合法 blocked
□ waived 无 case_ids
```

## 禁止

- 禁止按 ladder 全表重生 waived 阶。
- 禁止手改 `4-fixtures` 掩盖 case_defect。
- 禁止把业务牌面规则只写在本 skill、不写回 `case-authoring.md`。
- 禁止 env 未过就 run；禁止跳过 3/4 技能边界（本 skill 只编排）。
