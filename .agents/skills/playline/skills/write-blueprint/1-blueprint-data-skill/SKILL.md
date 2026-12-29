---
name: 1-blueprint-data-skill
description: >
  读 packs/<profile>/stage-yaml/<本skill目录名>/data.yaml，按 modules[] 的 wave 分批派 data-designer，
  先 define ∥ config，齐后再 data。
  用于 write-blueprint data、单类重跑 --type define|data|config。
  触发：dd_define / dd_data / dd_config。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# blueprint-data-skill

读 `packs/<profile>/stage-yaml/<本skill目录名>/data.yaml` 的 `modules[]` → 按 `wave` 分批 → **同波每条派 1 个 Agent**（同消息并发）→ 该波齐了再下一波。该条只读自己的 publish / rules + `input_files` 写 `output`。
子 Agent 角色：[`agents/data-designer.md`](agents/data-designer.md)（**禁止**注入 `architect.md`）。

本步先做 `define ∥ config`，齐后再 `data`。不加中间产物。编号从本条 yaml 准读的 spec 按 how 分析，写完由 `--file` 登记。禁止预分配、禁止注入 owned_ids。

## 调用

```text
blueprint-data-skill --module <module> [--profile <profile>] [--type <类>]
```

--module 缺省读 run/change.yaml.game_info.game_id。
--series 缺省读 run/change.yaml.game_info.logic_series。
--game 缺省读 run/change.yaml.game_info.logic_game。
--profile 缺省读 run/change.yaml.project_profile。
--type 取 define / data / config；缺省用 data.yaml `modules[]` 的全部 type。

参数未传入直接使用默认项。禁止反问！

> `<profile>` 取 `req/xc_spce_info.json` 的 `project_profile`；须与 `run/change.yaml` 的 `project_profile` 一致，缺失或不一致即停。读取 `packs/<profile>/stage-yaml/<本skill目录名>/data.yaml`。

## 执行

1. 读 `packs/<profile>/stage-yaml/<本skill目录名>/data.yaml`；有 `--type` 则按 `--type` 过滤 `modules[]`；未传入则用 `modules[]` 全部，禁止反问
2. 每条展开路径（替换 `<module>` / `<type>` / `<series>` / `<game>` / `<profile>`（YAML 里的 `<...>` 代码路径变量从 `packs/<profile>/profile.yaml` 的 `code_root` / `layout` / `files` / `ai` 取）；`knowledge/` → `<工作区>/packs/<project_profile>/`；本条 `publish` / `rules` 以本 skill 根展开成完整路径；`output` → `run/<module>/blueprint/server/`）。同时展开本 yaml 根上的 `lookup_paths`，每个文件或目录必须存在。注入给子 Agent 的路径一律是展开后的完整路径，禁止给相对路径。完整路径必须落在工作区 `packs/<project_profile>/`，禁止写成 `knowledge/` 相对路径。Read 失败先核对自己拼的路径，禁止改猜目录。禁止注入 owned_ids
3. 承接认 `units.yaml` 里的原卡 ID 和消息引用。不读 `unit_data.md`。原卡只保留已有 ID，不注入正文，不把 `unit_inputs` 的 `text` 当需求。原卡、协议和基线只在已展开的 `lookup_paths` 里检索：原卡按 ID，协议按消息短名，基线按符号；ID 不新增、不修改、不拆新编号。`lookup_paths` 不列入 `input_files`，不整包读取。其余 input 缺失同样停该条，不静默忽略；失败不阻断其它类。下一波要读的上一波 `output` 未落盘 = 缺 input，禁止先派下一波
4. 按本条 `wave` 升序分批（缺省 1）。同一波 type 同消息一次派完，禁止波内按条串行。上一波未齐（缺文件 / 第 6 步仍红）禁止派下一波。`--type` 只派过滤后的条，仍守波序。
   **每条派 1 个 Agent**：prompt 填 `agents/data-designer.md`，注入本条 `input_files`、已展开的 `lookup_paths`、`blueprint/runtime/code_ownership.yaml` 与本 yaml 的 `code_root`；子 Agent 按切片覆盖全部必读 `input_files`，`lookup_paths` 按需定位并读必要上下文；禁止读另一 type 的模板/规则。prompt 末贴本 agent「收尾硬卡」；按 publish 落盘
5. 本波回来后校验本波各 `output` 存在、非空、无占位；新增行都有原子项 ID 和一句话。子 Agent 打印的 ✅ / `path=` **不算**完成。「已探索 N 次读取」**不算**进度。缺文件或空：只重派该条一次做首写。已有非空正文：禁止删除全文，禁止整份 Write，禁止兜底覆盖；只按报告锚点 StrReplace。禁止主 Agent 自判缺编号 / 缺格子 / 缺符号。必须先跑第 6 步 `--file`；只认该分报告里的 type / 符号。未跑脚本 / 无报告 / 报告正文「无」→ 禁止派补跑。禁止把闸门怎么验反推成待写清单，禁止用对话分析加符号，禁止因「两篇要对齐」绑派其它 type。闸门 `REDISPATCH` / 【补跑】一律只修该分报告缺口。同一缺口最多 5 波，到顶仍不齐则停手并报告剩余缺口，禁止再派，禁止兜底重写。未失败禁止代写
6. 对本波已落盘 `output` 分别验（禁止扫其它 type；禁止读脚本源码）：
   `py -3 <技能包根>/skills/write-blueprint/6-blueprint-check-skill/scripts/tool-dd-check-blueprint.py --module-dir run/<module> --file <该条 output 绝对路径>`
   非 0 → Read 该分报告，只按报告 `- 缺` / `- 须补符号` / `- 原文` 重派只修该条，再验一次。补跑必须带 6-blueprint-check-skill【补跑】段，禁止套首写「knowledge 必读且全读」，禁止贴补法 / hint。禁止用第 5 步自判清单。同一缺口最多 5 波；到顶仍不齐则停手并报告，禁止兜底重写全文。本波仍红 → 停手，禁止派下一波
   退出码 0 = 该条结构完成。禁止在编号 skill 并进未点名（留给第五步整包收口）
7. 本波第 6 步过了才派下一波，重复第 4～6 步

完成后打印：`✅ dd-<type> 已完成`。字段与清单以 `data.yaml` 为准；各条模板与规则以该条 yaml 字段为准。

本 skill **无** `scripts/`。

## 禁止

前置：yaml `input_files` 已齐。
禁止 `mark_phase`。
主 Agent 只读 `data.yaml`（含 `code_root`）；禁止探目录；禁止读 publish / rules / input 正文。禁止再去翻 `scaffold.yaml`。
产物只认 `run/<module>/`。同名文件若出现在 `run/` = 写飞，删掉且本条未完成。
