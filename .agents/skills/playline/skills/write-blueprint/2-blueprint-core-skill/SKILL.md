---
name: 2-blueprint-core-skill
description: >
  读 packs/<profile>/stage-yaml/<本skill目录名>/core.yaml，按 modules[] 的 wave 派 core-designer，
  同波并行，按配置的依赖顺序生成。
  用于 write-blueprint core、单类重跑 --type context|algorithm|fantype。
  触发：dd_context / dd_algorithm / dd_fantype。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# blueprint-core-skill

读 `packs/<profile>/stage-yaml/<本skill目录名>/core.yaml` 的 `modules[]` → 按 `wave` 分批 → **同波每条派 1 个 Agent** → 该条只读自己的 publish / rules + `input_files` 写 `output`。
子 Agent 角色：[`agents/core-designer.md`](agents/core-designer.md)（**禁止**注入 `architect.md`）。

本步按 `core.yaml` 的波次与输入生成。不加中间产物。编号从本条 yaml 准读的 spec 按 how 分析，写完由 `--file` 登记。禁止预分配、禁止注入 owned_ids。

## 调用

```text
blueprint-core-skill --module <module> [--profile <profile>] [--type <类>]
```

--module 缺省读 run/change.yaml.game_info.game_id。
--series 缺省读 run/change.yaml.game_info.logic_series。
--game 缺省读 run/change.yaml.game_info.logic_game。
--profile 缺省读 run/change.yaml.project_profile。
--type 取 context / algorithm / fantype；缺省用 core.yaml `modules[]` 的全部 type。

参数未传入直接使用默认项。禁止反问！

> `<profile>` 取 `req/xc_spce_info.json` 的 `project_profile`；须与 `run/change.yaml` 的 `project_profile` 一致，缺失或不一致即停。读取 `packs/<profile>/stage-yaml/<本skill目录名>/core.yaml`。

## 执行

1. 读 `packs/<profile>/stage-yaml/<本skill目录名>/core.yaml`；有 `--type` 则按 `--type` 过滤 `modules[]`；未传入则用 `modules[]` 全部，禁止反问
2. 每条展开路径（替换 `<module>` / `<type>` / `<series>` / `<game>` / `<profile>`（YAML 里的 `<...>` 代码路径变量从 `packs/<profile>/profile.yaml` 的 `code_root` / `layout` / `files` / `ai` 取）；`knowledge/` → `<工作区>/packs/<project_profile>/`；本条 `publish` / `rules` 以本 skill 根展开成完整路径；`output` → `run/<module>/blueprint/server/`）。同时展开本 yaml 根上的 `lookup_paths`，每个文件或目录必须存在。注入给子 Agent 的路径一律是展开后的完整路径，禁止给相对路径。完整路径必须落在工作区 `packs/<project_profile>/`，禁止写成 `knowledge/` 相对路径。Read 失败先核对自己拼的路径，禁止改猜目录。禁止注入 owned_ids
3. 缺对应 input：该条停手并注明，不静默忽略；同波其它类继续。原卡只保留已有 ID，不注入正文，不把 `unit_inputs` 的 `text` 当需求。原卡、协议和基线只在已展开的 `lookup_paths` 里检索：原卡按 ID，协议按消息短名，基线按符号；ID 不新增、不修改、不拆新编号。`how-data` / `how-config` 也在这份检索里：本篇要写过程袋口或创房 key 时才打开，不整包读。`lookup_paths` 不列入 `input_files`，不整包读取。单跑某 type 时，先验其来自本 skill 其他 type 的输入：存在、非空、已在本轮运行清单登记且输入摘要有效，并通过本步第 6 步 `--file`；缺失、失效或未通过即停并回对应 type，禁止采用旧稿或猜补。
4. 按 `wave` 升序分批（缺省 1），同波一次派完；上一波第 5～6 步未齐不得派依赖它的下一波。每条派 1 个 Agent：prompt 填 `agents/core-designer.md`，注入本条 `input_files`、已展开的 `lookup_paths`、`blueprint/runtime/code_ownership.yaml` 与本 yaml 的 `code_root`；子 Agent 按切片覆盖全部必读 `input_files`，`lookup_paths` 按需定位并读必要上下文；禁止读另一 type 的模板/规则。prompt 末贴本 agent「收尾硬卡」；按 publish 落盘。本条 rules 有落盘顺序的 type：先落合同；长篇不超过单次上限就一次写完，超过再分批补、最后收口；禁止再派第二只
5. 校验各 `output` 存在、非空、无占位；新增行都有原子项 ID 和一句话。子 Agent 打印的 ✅ / `path=` **不算**完成。「已探索 N 次读取」**不算**进度。缺文件或空：只重派该条一次做首写。已有非空正文：禁止删除全文，禁止整份 Write，禁止兜底覆盖；只按报告锚点 StrReplace。禁止主 Agent 自判缺编号 / 缺格子 / 缺符号。必须先跑第 6 步 `--file`；只认该分报告里的 type / 符号。未跑脚本 / 无报告 / 报告正文「无」→ 禁止派补跑。禁止把闸门怎么验反推成待写清单，禁止用对话分析加符号，禁止因「两篇要对齐」绑派其它 type。闸门 `REDISPATCH` / 【补跑】一律只修该分报告缺口。同一缺口最多 5 波，到顶仍不齐则停手并报告剩余缺口，禁止再派，禁止兜底重写。未失败禁止代写
6. 对各已落盘 `output` 分别验（禁止扫其它 type；禁止读脚本源码）：
   `py -3 <技能包根>/skills/write-blueprint/6-blueprint-check-skill/scripts/tool-dd-check-blueprint.py --module-dir run/<module> --file <该条 output 绝对路径>`
   非 0 → Read 该分报告，只按报告 `- 缺` / `- 须补符号` / `- 原文` 重派只修该条，再验一次。补跑必须带 6-blueprint-check-skill【补跑】段，禁止套首写「knowledge 必读且全读」，禁止贴补法 / hint。禁止用第 5 步自判清单。同一缺口最多 5 波；到顶仍不齐则停手并报告，禁止兜底重写全文
   退出码 0 = 该条结构完成。禁止在编号 skill 并进未点名（留给第五步整包收口）
   若本条 output 被另一条 `input_files` 引用，验收后：缺本轮清单先运行 `py -3 <技能包根>/scripts/common/tool-common-run-manifest.py create --module-dir run/<module> --stage blueprint`；逐项运行 `py -3 <技能包根>/scripts/common/tool-common-run-manifest.py link --module-dir run/<module> --stage blueprint --artifact <文件路径>` 登记 output 与全部展开输入。单跑依赖它的 type 前运行 `py -3 <技能包根>/scripts/common/tool-common-run-manifest.py verify --module-dir run/<module> --stage blueprint`，并核对 `meta.run_id` 为当前阶段 start 的 run_id，`artifacts` 覆盖该上游 output 与全部展开输入；未登记或摘要不符即回对应 type。
7. 本波通过后派下一波，重复第 4～6 步。

完成后打印：`✅ dd-<type> 已完成`。字段与清单以 `core.yaml` 为准；各条模板与规则以该条 yaml 字段为准。

本 skill **无** `scripts/`。

## 禁止

前置：yaml `input_files` 已齐。
禁止 `mark_phase`。
主 Agent 只读 `core.yaml`（含 `code_root`）；禁止探目录；禁止读 publish / rules / input 正文。禁止再去翻 `scaffold.yaml`。
产物只认 `run/<module>/`。同名文件若出现在 `run/` = 写飞，删掉且本条未完成。
