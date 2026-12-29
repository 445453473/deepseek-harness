---
name: structure-diff
description: 按顺序执行差异结构化。先推荐基线并等确认，再拆原子点、并行写卡、检测覆盖。逻辑问题、漏项和自动推荐先反问，确认后再修订。用于差异化需求、新玩法差异。
---

# 差异结构化

按 `references/yaml/flow.yaml` 的 `phases[]` 执行。`mode: sequential` 走完再下一步。`mode: parallel` 同时处理各模块。`gate` 的那一步完成后停止，不自动进入下一步。

任一步失败即停。主流程只调度，不代替子技能写产物。

## 调用

整段：

```text
structure-diff
```

单步：直接调用对应子技能。子技能缺前置产物时停，不回头做上一步。

| 顺序 | 技能 | 做什么 |
| --- | --- | --- |
| 1 | `1-diff-baseline-skill` | 推荐基线，等待确认 |
| 2 | `2-diff-atom-skill` | 拆原子点，按阶段收成原句模块稿 |
| 3 | `3-diff-card-skill` | 并行把知识库写成卡片 |
| 4 | `4-diff-check-skill` | 检测原子点是否全部处理 |
| 闸门（按需） | `5-diff-ask-skill` | 仅被第 1 至第 4 步转入或由用户直接调用时，反问逻辑问题、漏项和自动推荐，确认后修订；无人转入且第 4 步通过时流程结束 |

## 执行

1. 读 `references/yaml/flow.yaml`。
2. 按顺序进入子技能目录，只按该子技能的 `SKILL.md` 执行。原文固定放在 `run/<gameId>/spec-structure/source/`（主文档 `requirement.md` 或 `.txt`，首次运行脚本时从工作区 `req/source/` 或 `source/` 复制需求文档与附件），路径定义见 `references/rules.md`。冻结卡按工作区内容包 `packs/<project_profile>/specs/规则检查/frozen-cards.json` 的功能语义过滤，不生成差异卡。
3. 第 1 步结束后停止，用 `ask_user_question` 把推荐贴给用户。用户确认后才从第 2 步继续。确认后运行 `node <技能包根>/scripts/spec-structure/baseline-chain-tool/build-effective-baseline.mjs <game_name>` 生成有效基线。
4. 第 3 步按模块并行；全部阶段卡成功后，由主调度单独汇总并写 `index.md`，并按 `references/rules.md`「条件写全」对账主判定卡、配置行、番型表和牌例卡。范围不一致且原文无法唯一裁定时，转入 `5-diff-ask-skill`，确认前不进入第 4 步。环境只能串行时，在输出说明原因。
5. 第 4 步未通过时，只重跑它点名的阶段上的第 3 步，再跑第 4 步。
6. 任一步发现需求逻辑问题、漏项，或准备把原文没有的内容写成推荐：转入 `5-diff-ask-skill`，确认并修订后才回到原步骤。按「常规补全」能写成唯一做法的，直接写入，不算自动推荐。修订了模块稿时，先回到第 2 步复核原子点与模块稿的一一对应。无人转入第 5 步且第 4 步通过时，流程结束。

## 禁止

调度时不改写子技能的产物。
不跳过确认闸门。
不在用户确认前，把自动推荐写进原子点或差异卡。常规补全能唯一确定的做法除外。
