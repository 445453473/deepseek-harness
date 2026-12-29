---
name: land-source-logic-skill
description: >
  读 packs/<profile>/stage-yaml/<本skill目录名>/logic.yaml，按 modules[] 派 logic-implementer，
  并行写 init ∥ logic 代码。
  用于 land-source logic、单类重跑 --type init|logic。
  触发：init / logic。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# code-logic-skill

读 `packs/<profile>/stage-yaml/<本skill目录名>/logic.yaml` 的 `modules[]` → **每条派 1 个 Agent**（同消息并发）→ 该条整份读自己的 publish / rules + `input_files` 写码。本条 `lookup_paths` 只检索，不整份注入。
子 Agent 角色：[`agents/logic-implementer.md`](agents/logic-implementer.md)（**禁止**注入 `architect.md`）。

本步只做 `init ∥ logic` 代码。

## 调用

```text
code-logic-skill --module <module> [--profile <profile>] [--type <类>]
```

--module 缺省读 run/change.yaml.game_info.game_id。
--series 缺省读 run/change.yaml.game_info.logic_series。
--game 缺省读 run/change.yaml.game_info.logic_game。
--profile 缺省读 run/change.yaml.project_profile。
--type 取 init / logic；缺省用 logic.yaml `modules[]` 的全部 type。

参数未传入直接使用默认项。禁止反问！

> `<profile>` 取 `req/xc_spce_info.json` 的 `project_profile`；须与 `run/change.yaml` 的 `project_profile` 一致，缺失或不一致即停。读取 `packs/<profile>/stage-yaml/<本skill目录名>/logic.yaml`。

## 执行

1. 读 `packs/<profile>/stage-yaml/<本skill目录名>/logic.yaml`；有 `--type` 则按 `--type` 过滤 `modules[]`；未传入则用 `modules[]` 全部，禁止反问
2. 每条展开路径（替换 `<module>` / `<series>` / `<game>` / `<profile>`（YAML 里的 `<...>` 代码路径变量从 `packs/<profile>/profile.yaml` 的 `code_root` / `layout` / `files` / `ai` 取）；`knowledge/` → `packs/<project_profile>/`；本条 `publish` / `rules` 相对本 skill 根）。`code_root` 只取本份 `logic.yaml` 顶栏。落点相对 `{code_root}/src/`，由 publish + 本条详设产物动态决定，禁止 yaml 写死业务文件路径
3. 缺对应 `input_files` 或 `lookup_paths`：该条停手并注明，不静默忽略；失败不阻断其它类。`lookup_paths` 存在也不整份注入。
4. **每条派 1 个 Agent**（同消息一次派完，禁止按条串行）：每条 prompt **只填** `agents/logic-implementer.md` 的「标准 Prompt 模板」代码块（注入本条路径，**必须**注入 `code_root` / `series` / `game`）+ 末贴「收尾硬卡」原文。禁止把 `agents/logic-implementer.md` 全文 / 角色段 / rules / spec 正文贴进 prompt。漏注入 = 该条未派成功，禁止当完成、禁止派。子 Agent 整份只 Read **本条** publish / rules 与 `input_files`（禁止读另一 type 的模板/规则）。本条 `lookup_paths` 写入检索段、不贴正文：旁边详设和规则账按本条详设点到的符号查，协议按消息短名查，专题卡在本条详设写到该题时再查，禁止整份读取；落盘相对 `{code_root}/src/`
5. 校验各落点文件存在、非空、无占位；该条详设 ②/③ 清单每个 `符号` 必须出现在落点代码里。落盘不认文件非空。与 `game_simple` 同名文件零差、清单符号未齐、该条 how 判定仍是脚手架、或落点仍含 how 反例 = **未落盘**。子 Agent 收尾带实际路径。返回为空仍以磁盘**符号**为准。文件缺失/空、或未落盘：**只重派该条一次**。type=logic 按该条 rules 刀口，禁止重派时把全部 Load contains 一次写完，禁止套「立刻 Write 整份」。其余 type 整份 Write。已按 how 落盘、只漏符号：**只重派该条一次**，只补缺失符号，禁止整文件覆盖。第二次仍不齐 = 禁止再派；主 Agent 按同一套已展开路径兜底落盘一次。兜底后仍不齐才停手。未失败禁止代写。子 Agent 未返回但磁盘已按 how 落盘且符号齐 = 以磁盘为准，不要干等「思考中」。禁止把脚手架当交卷

完成后打印：`✅ code-<type> 已完成`。字段与清单以 `logic.yaml` 为准；各条模板与规则以该条 yaml 字段为准。

本 skill **无** `scripts/`。

## 禁止

前置：yaml `input_files` 已齐。
禁止 `mark_phase`。
主 Agent 只读 `logic.yaml`（含 `code_root`）；禁止探目录；禁止读 publish / rules / input 正文。禁止再去翻 `scaffold.yaml`。
校验只认磁盘上的目标文件；禁止 `git status` / `git diff` / `git log` 当落盘证据。
