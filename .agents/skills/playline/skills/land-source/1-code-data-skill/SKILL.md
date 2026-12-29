---
name: 1-code-data-skill
description: >
  读 packs/<profile>/stage-yaml/<本skill目录名>/data.yaml，按 modules[] 的 wave 派 data-implementer，
  同波并行，按依赖顺序写代码。
  用于 land-source data、单类重跑 --type define|data|config。
  触发：define / data / config。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# code-data-skill

读 `packs/<profile>/stage-yaml/<本skill目录名>/data.yaml` 的 `modules[]` → 按 `wave` 分批 → **同波每条派 1 个 Agent** → 该条整份读自己的 publish / rules + `input_files` 写码。本条 `lookup_paths` 只检索，不整份注入。
子 Agent 角色：[`agents/data-implementer.md`](agents/data-implementer.md)（**禁止**注入 `architect.md`）。

本步按家族 yaml 的波次和 `depends_on` 写码。

## 调用

```text
code-data-skill --module <module> [--profile <profile>] [--type <类>]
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
2. 每条展开路径（替换 `<module>` / `<series>` / `<game>` / `<profile>`（YAML 里的 `<...>` 代码路径变量从 `packs/<profile>/profile.yaml` 的 `code_root` / `layout` / `files` / `ai` 取）；`knowledge/` → `packs/<project_profile>/`；本条 `publish` / `rules` 相对本 skill 根）。`code_root` 只取本份 `data.yaml` 顶栏。落点相对 `{code_root}/src/`，由 publish + 本条详设产物动态决定，禁止 yaml 写死业务文件路径
3. 缺对应 `input_files` 或 `lookup_paths`：该条停手并注明，不静默忽略；同波不依赖它的条目可继续。`lookup_paths` 存在也不整份注入。检查本条 `depends_on`：依赖须在 yaml 中且属于更早波次；其对应详设的调整 / 新增符号必须在对应目标源码真实落盘。复用项必须有已核实的基线依据。缺失或无法核实即停本条，禁止用空壳或仅有文件代替。单跑 `--type` 同样核验依赖，不自动重写依赖模块。验收结论记录 `land-source/runtime/code_wave_data.yaml`：`run_id` 取 `runtime/stage_runs/land-source.start.json`，每 type 记录 `result`（成功取 pass/passed/ok）、详设及每个目标文件的路径与 SHA-256；复用时逐项核对当前 run_id、摘要和详设。缺失、过期、`result` 非成功或失败不放行。

   **落点互斥（硬卡）**：先按各条 publish 算出预计落点文件；同波 type 命中同一个头/源文件时，禁止并发，依次派各自 type 的 Agent；禁止合并越过角色写入范围。同波内两个 Agent 同写一个文件必产生重复定义。
4. 按 `wave` 升序分批，缺省为 1；每波只派依赖已通过第 5 步的条目，前置未通过不派依赖条目。**同波每条派 1 个 Agent**：
**并发硬卡**：同一波互不重叠的任务一次消息并发派满 8 个（不足 8 全派），禁止一条一回合、禁止无原因逐条串行；同文件单写者按第 3 步处理。退化串行必须在本步输出显式说明（AGENTS 第 3 条）。
每条 prompt **只填** `agents/data-implementer.md` 的「标准 Prompt 模板」代码块（注入本条路径，**必须**注入 `code_root` / `series` / `game`）+ 末贴「收尾硬卡」原文。禁止把 `agents/data-implementer.md` 全文 / 角色段 / rules / spec 正文贴进 prompt。漏注入 = 该条未派成功，禁止当完成、禁止派。子 Agent 整份只 Read **本条** publish / rules 与 `input_files`（禁止读另一 type 的模板/规则）。本条 `lookup_paths` 写入检索段、不贴正文：旁边详设和规则账按本条详设点到的符号查，协议按消息短名查，专题卡在本条详设写到该题时再查，禁止整份读取；落盘相对 `{code_root}/src/`
5. 校验各落点文件存在、非空、无占位；落点列 ② 验本 type 系列头、③ 验本 type 玩法头，只在另一层出现 = 未落盘；① 不验。禁止用其它 type 的源码交差。落盘不认文件非空。与 `game_simple` 同名文件零差、清单符号未齐、该条 how 判定仍是脚手架、或落点仍含 how 反例 = **未落盘**。文件缺失/空、或未落盘：**只重派该条一次**，整份 Write。已按 how 落盘、只漏符号：**只重派该条一次**，只补缺失符号，禁止整文件覆盖。第二次仍不齐 = 禁止再派；主 Agent 按同一套已展开路径兜底落盘一次。兜底后仍不齐才停手。未失败禁止代写。子 Agent 未返回但磁盘已按 how 落盘且符号齐 = 以磁盘为准，不要干等「思考中」。禁止把脚手架当交卷
6. 本波验收完毕后派下一波；依赖失败的条目记录阻塞。

完成后打印：`✅ code-<type> 已完成`。字段与清单以 `data.yaml` 为准；各条模板与规则以该条 yaml 字段为准。

## Wave 证据规范与迁移

`land-source/runtime/code_wave_data.yaml` 顶层 `run_id`（取 `runtime/stage_runs/land-source.start.json`）；`types` 下每 type 至少：

- `result`：该 type 验收结论，成功只认 `pass` / `passed` / `ok`（大小写不敏感）；`fail` / `skip` / 缺失 / 其他一律视为未成功；
- `dd`：该 type 详设路径（单文件或列表），据此重算摘要；
- `dd_sha256`：单文件为其内容 sha256，多文件为各内容哈希换行拼接后再 sha256；
- `files`：目标文件路径 → sha256（绝对，或相对模块目录 / 仓库根）。

人工回修或新 run 时，仅成功且哈希全匹配的 type 可机械迁移旧 run 证据：

```text
py -3 <技能包根>/scripts/common/tool-common-migrate-wave.py --module-dir <module> --wave data [--dry-run]
```

迁移只带 `result` 成功且哈希全匹配的 type 写入新 `run_id` 并记 `migrated_from=<旧run>`；其余 `result` 非成功、缺失、哈希不匹配或字段不全的 type 不迁移，记入 `redo` 交回重派，不猜。原地迁移（默认，源即目标）写前把当前文件按代备份为 `<name>.pre_migrate.<old_run_id>.yaml`（用旧 run_id，同名已存在不覆盖）。连续多批 A→B、B→C 各留其写入前那一代（A、B），可按 run_id 恢复：`--restore <old_run_id>`（或把该备份复制回 `<name>.yaml`）。备份仅本模块 runtime 历史快照，非校验产品、不新增独立账本，随阶段清理或人工清理。非原地目标已存在则拒绝；`--dry-run` 只报不写、不产备份。迁移只证内容未变，不替代按 §11.2 复核。

本 skill **无** `scripts/`。

## 禁止

前置：yaml `input_files` 已齐。
禁止 `mark_phase`。
主 Agent 只读 `data.yaml`（含 `code_root`）；禁止探目录；禁止读 publish / rules / input 正文。禁止再去翻 `scaffold.yaml`。
校验只认磁盘上的目标文件；禁止 `git status` / `git diff` / `git log` 当落盘证据。
