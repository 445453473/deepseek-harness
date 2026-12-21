---
name: 2-code-core-skill
description: >
  按 family core.yaml 的 modules[] 和 wave 派 core-implementer，同波并行；
  是否含 fantype 由 modules[] 决定。用于 4-code core、单类重跑 --type context|algorithm|fantype。
  触发：context / algorithm / fantype。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# code-core-skill

读 `references/yaml/<profile>/core.yaml` 的 `modules[]` → 按 `wave` 分批 → **同波每条派 1 个 Agent** → 该条整份读自己的 publish / rules + `input_files` 写码。本条 `lookup_paths` 只检索，不整份注入。
子 Agent 角色：[`agents/core-implementer.md`](agents/core-implementer.md)（**禁止**注入 `architect.md`）。

本步按家族 `core.yaml` 的 `modules[]` 写 context / algorithm / fantype 代码；模块集合由家族 yaml 决定，未列出的 type 不派发。

## 调用

```text
code-core-skill --module <module> [--profile <profile>] [--type <类>]
```

--module 缺省读 change.yaml.game_info.game_id。
--series 缺省读 change.yaml.game_info.logic_series。
--game 缺省读 change.yaml.game_info.logic_game。
--profile 缺省读 change.yaml.project_profile。
--type 取 context / algorithm / fantype；缺省用 core.yaml `modules[]` 的全部 type。

参数未传入直接使用默认项。禁止反问！

> `<profile>` 取 `doc/xc_spce_info.json` 的 `project_profile`；须与 `xtemp/change.yaml` 的 `project_profile` 一致，缺失或不一致即停。读取 `references/yaml/<profile>/core.yaml`。

## 执行

1. 读 `references/yaml/<profile>/core.yaml`；有 `--type` 则按 `--type` 过滤 `modules[]`；未传入则用 `modules[]` 全部，禁止反问
2. 每条展开路径（替换 `<module>` / `<series>` / `<game>` / `<profile>`（YAML 里的 `<...>` 代码路径变量从 `xc/profiles/<profile>/profile.yaml` 的 `code_root` / `layout` / `files` / `ai` 取）；`knowledge/` → `xc/knowledge/`；本条 `publish` / `rules` 相对本 skill 根）。`code_root` 只取本份 `core.yaml` 顶栏。落点相对 `{code_root}/src/`，由 publish + 本条详设产物动态决定，禁止 yaml 写死业务文件路径
3. 缺对应 `input_files` 或 `lookup_paths`：该条停手并注明，不静默忽略；同波不依赖它的条目可继续。`lookup_paths` 存在也不整份注入。检查本条 `depends_on`：依赖须在 yaml 中且属于更早波次；其对应详设的调整 / 新增符号必须在对应目标源码真实落盘。复用项必须有已核实的基线依据。缺失或无法核实即停本条，禁止用空壳或仅有文件代替。单跑 `--type` 同样核验依赖，不自动重写依赖模块。验收结论记录 `4-code/runtime/code_wave_core.yaml`：`run_id` 取 `runtime/stage_runs/4-code.start.json`，每 type 记录 `result`（成功取 pass/passed/ok）、详设及每个目标文件的路径与 SHA-256；复用时逐项核对当前 run_id、摘要和详设。缺失、过期、`result` 非成功或失败不放行。
4. 按 `wave` 升序分批，缺省为 1；每波只派依赖已通过第 5 步的条目，前置未通过不派依赖条目。**同波每条派 1 个 Agent**：
**调度硬卡**：按预估体量从大到小先发。`runner=main` 或单独调用时直接并发派子 Agent，每批最多 8；`runner=workflow` 且条目数 > 8 时用 `plugins/index/workflow/sdd_pool.js`，`args={phase: "code-core", concurrency:8, items:[{key,prompt,files}]}`，等待结果并检查 `failed`。派发前核对 `files` 不重叠；并行或 workflow 不可用时停止并报告，禁止串行代跑。
每条 prompt **只填** `agents/core-implementer.md` 的「标准 Prompt 模板」代码块（注入本条路径，**必须**注入 `code_root` / `series` / `game`）+ 末贴「收尾硬卡」原文。禁止把 `agents/core-implementer.md` 全文 / 角色段 / rules / spec 正文贴进 prompt。漏注入 = 该条未派成功，禁止当完成、禁止派。子 Agent 整份只 Read **本条** publish / rules 与 `input_files`（禁止读另一 type 的模板/规则）。本条 `lookup_paths` 写入检索段、不贴正文：旁边详设和规则账按本条详设点到的符号查，协议按消息短名查，专题卡在本条详设写到该题时再查，禁止整份读取；落盘相对 `{code_root}/src/`
5. 校验各落点文件存在、非空、无占位；该条详设 ②/③ 清单每个 `符号` 必须出现在落点代码里。落盘不认文件非空。与 `game_simple` 同名文件零差、清单符号未齐、该条 how 判定仍是脚手架、或落点仍含 how 反例 = **未落盘**。子 Agent 收尾带实际路径。返回为空仍以磁盘**符号**为准。文件缺失/空、或未落盘：**只重派该条一次**，整份 Write。已按 how 落盘、只漏符号：**只重派该条一次**，只补缺失符号，禁止整文件覆盖。第二次仍不齐 = 禁止再派；主 Agent 按同一套已展开路径兜底落盘一次。兜底后仍不齐才停手。未失败禁止代写。子 Agent 未返回但磁盘已按 how 落盘且符号齐 = 以磁盘为准，不要干等「思考中」。禁止把脚手架当交卷
   若同波预计写入同一文件，依次派各自 type 的 Agent，禁止并发覆盖。context 在本波通过第 6 步发包通道校验后才算验收；本波验收完毕后派下一波，依赖失败的条目记录阻塞。只重跑不含 context 的 type 时，先按第 3 步核实其依赖，再执行本步骤；若 context 是其依赖，仍须先跑第 6 步。
6. 发包通道校验（禁止读脚本源码）：

```bash
py -3 <技能包根>/skills/4-code/2-code-core-skill/scripts/tool-ci-check-send-channel.py \
    --code-root <code_root> --series <series>
```

非 0 → context 未落盘，只重派 context 一次。第二次仍红 = 禁止再派；主 Agent 按同一套已展开路径兜底修 context 一次。

完成后打印：`✅ code-<type> 已完成`。字段与清单以 `core.yaml` 为准；各条模板与规则以该条 yaml 字段为准。

## Wave 证据规范与迁移

`4-code/runtime/code_wave_core.yaml` 顶层 `run_id`（取 `runtime/stage_runs/4-code.start.json`）；`types` 下每 type 至少：

- `result`：该 type 验收结论，成功只认 `pass` / `passed` / `ok`（大小写不敏感）；`fail` / `skip` / 缺失 / 其他一律视为未成功；
- `dd`：该 type 详设路径（单文件或列表），据此重算摘要；
- `dd_sha256`：单文件为其内容 sha256，多文件为各内容哈希换行拼接后再 sha256；
- `files`：目标文件路径 → sha256（绝对，或相对模块目录 / 仓库根）。

人工回修或新 run 时，仅成功且哈希全匹配的 type 可机械迁移旧 run 证据：

```text
py -3 <技能包根>/xc/tools/common/tool-common-migrate-wave.py --module-dir <module> --wave core [--dry-run]
```

迁移只带 `result` 成功且哈希全匹配的 type 写入新 `run_id` 并记 `migrated_from=<旧run>`；其余 `result` 非成功、缺失、哈希不匹配或字段不全的 type 不迁移，记入 `redo` 交回重派，不猜。原地迁移（默认，源即目标）写前把当前文件按代备份为 `<name>.pre_migrate.<old_run_id>.yaml`（用旧 run_id，同名已存在不覆盖）。连续多批 A→B、B→C 各留其写入前那一代（A、B），可按 run_id 恢复：`--restore <old_run_id>`（或把该备份复制回 `<name>.yaml`）。备份仅本模块 runtime 历史快照，非校验产品、不新增独立账本，随阶段清理或人工清理。非原地目标已存在则拒绝；`--dry-run` 只报不写、不产备份。迁移只证内容未变，不替代按 §11.2 复核。

## 禁止

前置：yaml `input_files` 已齐。
禁止 `mark_phase`。
主 Agent 只读 `core.yaml`（含 `code_root`）；禁止探目录；禁止读 publish / rules / input 正文。禁止再去翻 `scaffold.yaml`。
校验只认磁盘上的目标文件；禁止 `git status` / `git diff` / `git log` 当落盘证据。
