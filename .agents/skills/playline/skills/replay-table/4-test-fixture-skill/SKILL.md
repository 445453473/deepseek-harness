---
name: 4-test-fixture-skill
description: merge scenario+settlement 后编码 → 4-fixtures/。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 4-test-fixture-skill

规则索引：`../test-gamelogic-rule-skill/references/rules.md`。前置：`data_ready`。**不依赖 SO**（回放才要 so-prep）。

波次：只编 `wave_pool` 里 `kind=execute` 且 `action=fixtures` 的线头（或 `[execute] fixtures`）。

## 判断（Agent）

无。只按已定稿编码。`data_ready` 绿后本步应立即跑；缺 2-so debug SO 时 `fixture_ready` 仍可 pending 提示 env→so-prep，但编码本身可先完成。

FAN 编码红（超张 / 缺win法行 / 规则键）先回改 `3-data`（业务见 `case-authoring.md`）再重编，勿手改 `4-fixtures`。闸旁路见 `fan-regen-skill`。

## 脚本

```bash
py -3 <技能包根>/scripts/xc-test/cli.py fixtures --module <module> --stage <stage_id>
py -3 <技能包根>/scripts/xc-test/cli.py check --module <module>
# 回放前另：env → so-prep → run
```

`load_encode_text`：读 `scenario.md`[+`settlement.md`] → merge → 插件 encode。`--stage` 的值是阶段 id 本身，不要把说明括号拼在 id 后面。

## 产物

`replay-table/4-fixtures/`（及 runtime 镜像）

## 禁止

- 禁止手改 fixture；禁止按文件类型分目录。
- 禁止因缺 SO 而跳过本步（SO 是 run 前置，不是 fixtures 前置）。
