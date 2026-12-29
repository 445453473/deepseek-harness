---
name: baseline-update
description: 检查和维护知识库基线自身的结构与能力完整性，并在父基座变更后自动同步基座型差异库的元数据。它不处理变体 requirement 文档，也不生成变体差异卡。
---

# 基线检查与同步

两件事：

1. **检查**基线与能力契约、规则清单的差距（只读，产出报告与维护问题）
2. **同步**：父基座改了以后，刷新基座型差异库（目录名含「基座」且有父基线声明）的「父基线指纹 / 同步状态」。只改元数据，不改任何规则正文；发现真冲突（父基座删了 B 标「修改」的卡）时只报告不自动处理。

只检查工作区内容包 `packs/<project_profile>/specs/<基线名>/` 及其向上声明的基线链。和 `structure-diff` 完全独立：后者只消费已确认基线处理某个变体 `source/requirement.md`，不得修复共享基线。

## 调用

```text
baseline-update <基线目录名>
```

先运行确定性检查：

```text
node skills/structure-spec/baseline-update/scripts/check-baseline-health.js <基线目录名>
```

## 输入与输出

- 输入：工作区内容包 `packs/<project_profile>/specs/<基线名>/`、`references/baseline-contract.md`、`structure-diff/references/rules.md`。
- 输出：`run/baseline-health/<基线名>/baseline-health.md`、`baseline-health.json`；基座同步结果写 `run/baseline-health/sync/sync-report.md`。
- 唯一允许写 `knowledge/<基线型差异库>/index.md` 的场景：`check-baseline-sync.js` 刷新该库的「父基线指纹」与「同步状态」两行元数据。
- 不读：任何 `source/requirement.md`、`run/<gameId>/spec-structure/diff/atoms.md`、变体 `questions.md`。
- 不写：任何 `knowledge/<变体名>/` 或变体临时产物。

## 使用 hzmj 固化规则基准

本 skill 内置了从 `PrdGameSkill/rule-baselines/hzmj` 复制的只读快照：

```text
references/rule-baselines/hzmj/
```

规则基准约 1425 个原子检查点来源，当前先由确定性脚本抽取 1066 条稳定种子（流程列表/表格、PRD 功能点表和编号条款）。运行：

```text
node skills/structure-spec/baseline-update/scripts/extract-hzmj-checkpoints.js
node skills/structure-spec/baseline-update/scripts/prepare-hzmj-rule-review.js 杭州麻将
```

随后逐条对照 `run/baseline-health/<基线名>/hzmj-rule-review/checkpoints.json` 与固定的 `target-baseline.json`。每条必须产生：`pass / missing / incomplete / partial / conflict / ambiguous / na` 之一；`na` 必须说明该基线范围为什么不适用。所有 non-pass（有明确范围理由的 na 除外）都写进独立的基线维护 `questions.md`，不得混进任何变体 questions。

## 执行

1. 运行总编排脚本。它按固定顺序调用三个只读子脚本：

   ```text
   check-structure.js <基线名>     第一步 结构完整性
   check-capabilities.js <基线名>  第二步 基础流程能力
   check-rules.js <基线名>         第三步 细粒度业务规则
   ```

   总命令仍为：

   ```text
   node skills/structure-spec/baseline-update/scripts/check-baseline-health.js <基线目录名>
   ```

2. 先处理结构错误，再处理基础能力缺失，最后处理细粒度规则缺失。三个子检查各自写 JSON，汇总脚本写 Markdown 与总 JSON。
3. 能力缺失或细粒度规则缺失不自行发明规则。每个缺失能力写入 `run/baseline-health/<基线名>/questions.md`：编号 `BH-Q-01` 起，类别为「基线能力缺失」或「基线规则缺失」，位置写基线目录与阶段，反问说明契约能力和已有候选，状态「待确认」。
4. 对 hzmj 基线执行固化规则逐条审查时，先运行 prepare-hzmj-rule-review.js；只能读取其固定快照和 references rule baselines，不能读取变体 workspace。逐条判定后写 `verdicts.json`、`stats.json`、`report.md` 与必要的基线维护 questions。
5. 用户确认基线规则后，才在**目标基线库**中补卡；不得把答案写入任何变体的 `questions.md`、`atoms.md` 或 `knowledge/<玩法名>/`。
6. 补完后重跑总脚本，直到三层检查均为 0。能力或规则契约中未定义的业务能力不猜、不问。

## 基座变更自动同步（R7 P4）

父基线改了以后，基座型差异库（目录名含「基座」且有父基线声明的库）需要知道「我落后了」。运行：

```text
node skills/structure-spec/baseline-update/scripts/check-baseline-sync.js [--dry-run] [--json]
```

判定与动作：

| 情形 | 判定 | 动作 |
|---|---|---|
| 父基线指纹与 B 记录的相同 | `same` | 不动 |
| 父基线内容变了，且 B 标「修改」的卡都还在父基线 | `outdated` | **自动同步**：刷新 B 的「父基线指纹」与「同步状态」 |
| B 标「修改」的卡在父基线已不存在 | `conflict` | **只报告**，退出码 1，等人工决定 |
| B 声明的父基线库不存在 | `missing-parent` | 只报告，退出码 1 |
| B 的元数据里没有「父基线指纹」 | `no-fingerprint` | 自动补上（视为首次登记） |

**自动同步的边界（这条线不能越）**：

- ✅ 只刷新元数据（`父基线指纹` / `同步状态`），**不改任何规则正文**
- ✅ 差异库语义决定了「父基线有、B 没写的卡」本来就自动继承，所以刷指纹是如实记录，不是掩盖差异
- ❌ B 标「修改」的卡在父基线被删/改名 → 冲突，绝不自动改 B 的卡
- ❌ 不自动把父基线新增的规则**抄进 B**——那会破坏「差异库只记不同」的语义

「B 有、父基线没有」的卡不算冲突：那是 B 自己的「新增」卡，差异库的正常形态。只有 B 标「修改」的卡才依赖父基线存在。

退出码：0 = 无冲突；1 = 有冲突或父基线缺失（便于定时任务/CI 报警）；2 = 脚本异常。

跑完把结论写进 `run/baseline-health/sync/sync-report.md`（含每个库的判定、自动同步了哪些、冲突清单与处理建议）。

## 问答确认

`questions.md` 存在「待确认」条目时，用 DSH 的 `ask_user_question` 反问（与 `structure-diff` 的 5-diff-ask-skill 同一套机制）：

1. 算前沿贴对话：答复不被本轮任何未答问题影响的问题才算前沿；被「与 R07-004 同一问题」这类引用关联的主问题先问，跟随条目放下一轮。每条用固定格式：

   ```text
   ❓ **BH-Q-01 - 标题**：反问正文
   ➡️ 建议原文（推荐答案）
   ```

   贴出前沿后立即停止回合等答复，用 DSH 的 `ask_user_question` 反问，禁止打开画布或外部页面。
2. 答复来自 `ask_user_question`。`questions.md` 的唯一作者是模型。
3. 收到答复后把对应条目状态改成「已确认」并记下答复，保存 `questions.md`；前沿答完仍有「待确认」时重算前沿进入下一轮。基线问题多（如 hzmj 审查一次产出几十条），每轮前沿按 missing → conflict → incomplete/partial 的优先级分组贴出，每组控制在 10 条以内。
4. 全部确认后按上一节第 5 步补卡：答复说「补卡」的写进目标基线库对应阶段卡，说「范围外」的只把范围理由记回 questions 状态或基线不写清单，不得写入任何变体工作区。补完后重跑总脚本。

## 禁止

- 不读取、修改或根据变体 `requirement.md` 推断基线规则。
- 不把基线维护问题混入 `structure-diff` 的 `questions.md`。
- 不因某个变体的回答修改共享基线。
- 不绕过 `references/baseline-contract.md` 凭空认定业务能力缺失。
- 存在「待确认」条目时不以总结或汇报收尾，必须贴出前沿反问。
- 不越过用户确认直接补卡；确认答复只来自 `ask_user_question`。
