---
name: 3-code-step-skill
description: >
  读 references/yaml/<profile>/step.yaml，按 dd_init ②/③ 的 StepKey 展开，
  按 target_h 分组派 step-implementer。
  用于 4-code steps、单类重跑 --type。
  触发：steps。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# code-step-skill

读 `references/yaml/<profile>/step.yaml` 的 `modules[]` → 按 `dd_init.md` 全表 ②/③ 的 **StepKey** 展开 type → **同一 `target_h` 派 1 个 Agent**（不同路径按调度硬卡并发）→ 按 publish 写该组代码。
子 Agent 角色：[`agents/step-implementer.md`](agents/step-implementer.md)（通用收口，知识在 input；**禁止**注入 `architect.md`）。

本步只做 Steps。input 不同才开专条；相同走 `type: <type>` 模板条。

## 调用

```text
code-step-skill --module <module> [--profile <profile>] [--type <类>]
```

--module 缺省读 change.yaml.game_info.game_id。
--series 缺省读 change.yaml.game_info.logic_series。
--game 缺省读 change.yaml.game_info.logic_game。
--profile 缺省读 change.yaml.project_profile。
--type 缺省用展开后的全部 type。

参数未传入直接使用默认项。禁止反问！

> `<profile>` 取 `doc/xc_spce_info.json` 的 `project_profile`；须与 `xtemp/change.yaml` 的 `project_profile` 一致，缺失或不一致即停。读取 `references/yaml/<profile>/step.yaml`。

## 执行

1. 读 `references/yaml/<profile>/step.yaml`；按其中 `dd_init.md` 全表展开（层级列：优先取「策略」列的 ②/③；若「策略」不是 ②/③，再取「落点」列的 ②/③。层级命中 **且 StepKey 以 `Step` 结尾** 的每一行：去掉末尾 `Step` 再小写作为 type，如 `HuStep` → `hu`、`CKongStep` → `ckong`）。不以 `Step` 结尾的行跳过并注明，不派 Agent；有 `--type` 则过滤，未传入则用展开后全部，禁止反问。详设只认 `xtemp/<module>/`，禁止 `xtemp/`。层级 ① 的 StepKey 不展开、不派、不因 how-log 新建类
2. 先读 yaml input_files 里的 `ref-step-map.yaml`，按 `type_aliases`/`kind_map` 查表；映射只认知识库，禁止在 SKILL.md 写死。框架已有 Step 以本份 `step.yaml` 的 `framework_steps` 为准；未列出才回退 `ref-step-map.yaml`，禁止写死框架类名单。
2. 每条同时展开 `lookup_paths`：路径必须存在，不整份注入。每条 type 选 yaml 模块：先按 `modules[].type` 等于该 type；`mkong`/`ckong`/`tkong` 用 `type: kong`；`nexttake`/`selftake`/`zhuangselftake` 用 `type: take`；都没有才用 `type: <type>` 模板条。选模块只用别名；替换 `<type>`、注入 `dd_step_<type>.md` 仍用本条展开 type，禁止用 `kind` / 模块名 `kong` / `take` 替换。展开该条路径（替换 `<module>` / `<type>` / `<series>` / `<game>` / `<profile>`（YAML 里的 `<...>` 代码路径变量从 `xc/profiles/<profile>/profile.yaml` 的 `code_root` / `layout` / `files` / `ai` 取）；`knowledge/` → `xc/knowledge/`；本条 `publish` / `rules` 相对本 skill 根）。`code_root` 只取本份 `step.yaml` 顶栏，缺则本 skill 失败。按下面公式把本条三条落盘路径算死并注入 prompt，禁止让子 Agent 自己找根，禁止 yaml 写死业务文件路径：
   - `kind`：查 `ref-step-map.yaml` 的 `kind_map`；未命中用 type 本身。
   - 文件名前缀：取 `ref-step-map.yaml.conventions.series_com_prefix`（缺省 `common_game`）与 `play_com_prefix`（缺省 `game`）。
   - 系列一对：**禁止按 kind 拼头文件**。取 `dd_init` 该行「系列类」，跑本 skill `scripts/tool-ci-resolve-step-header.py --code-root <code_root> --series <series> --class <系列类>`，用返回的 `header` / `cpp` / `include`；返回非 0 即停。系列收头：`{common_dir}/com_game/include_{series_com_prefix}_com.h`
   - 玩法：`{game_dir}/com_game/{play_com_prefix}_com_{kind}.*` 与 `include_{play_com_prefix}_com.h`；基类 include 同样用 resolver 对 `dd_init` 该行「系列类」解析，禁止猜 `common_game_com_<kind>.h`
   - 系列类为 `—`（自建玩法类）时不解析系列头，只在玩法层落盘
   - **目标文件优先认 dd**：`dd_init` / `dd_step` 行有 `target_h` / `target_cpp` 时按 dd 落盘；落盘前校验目标在 `code_ownership.writable` 且与落点一致（③ `<game>_server` / ② `common_game` / ① 框架）。dd 无 target 才按 resolver 算；禁止把玩法类写进 `common_game`。
3. 缺对应 input：该条停手并注明，不静默忽略；失败不阻断其它行

   **命名与详设同源（硬卡）**：`InitStep` 里建 Step 的局部变量名必须写成 `<dd_init.StepKey 去 Step 后缀>_step`（如 StepKey 为 `xxx_yyy` → 变量 `xxx_yyy_step`；禁止用类名小写当变量名）。`tool-ir-extract` 用变量名对照 `dd_init.md` 焊装表，写成类名小写会不一致。

   **§2 步骤清单（硬卡）**：派写前从该 `dd_step_<type>.md` §2 抽出「编号步骤 → 方法名」清单，写码完成后按清单逐条核对函数存在且非空；只对符号不叫完成。

4. **同一 `target_h` 合成一条、派 1 个 Agent**（不同路径按调度硬卡并发，禁止按条串行，禁止对同一对连派）：prompt 只注入该组第 1 步已展开的 ②/③ `dd_step_<type>.md` + 该组共用其余 `input_files` / publish / rules；禁止把同 `kind` 的 ① 篇一并注入。**必须**注入 `code_root`、`series`、`game`、`target_h`、`target_cpp`、`include_h`。超出按 `dd_init` 全表从上到下切下一批。上一批以磁盘收口：该组 `.h/.cpp` 已完整视为回来，不要干等「思考中」；磁盘没有才等返回。每条 prompt **只填** `agents/step-implementer.md` 的「标准 Prompt 模板」代码块 + 末贴「收尾硬卡」原文。禁止把 `agents/step-implementer.md` 全文 / 角色段 / rules / spec 正文贴进 prompt。漏注入或一批里任一 Task 缺上述路径 = 该条未派成功，禁止当完成、禁止派。子 Agent 整份只 Read **本条** publish / rules 与注入的 `input_files`。本条 `lookup_paths` 写入检索段、不贴正文：旁边详设和规则账按本条详设点到的符号查，协议按消息短名查，专题卡在本条详设写到该题时再查，禁止整份读取。按注入的三条路径写盘
5. 校验按 `target_h` 验这一对 `.h` / `.cpp`，存在、非空、无占位。重派仍只注入该组第 1 步已展开的 ②/③ `dd_step_<type>.md`。落盘不认文件非空。文件缺失/空、本条 how 判定仍是脚手架、或落点仍含 how 反例：**重派一次**，第二次 prompt 只贴收尾硬卡，并加一句「立刻按注入的 target_h / target_cpp Write 整份，禁止 Grep / Glob / Shell / 再读引擎」。已按 how 落盘、只漏符号（占位或缺符号）：**重派一次**，只修缺口，禁止整文件覆盖。已按 how 落盘且完整的 type 不要重派。第二次仍不齐 = 禁止再派；主 Agent 按同一套已展开路径兜底落盘一次。兜底后仍不齐才停手。未失败禁止代写。子 Agent 未返回但磁盘已按 how 落盘且 `.h/.cpp` 完整 = 以磁盘为准，视为完成，不要干等「思考中」。子 Agent 未返回且磁盘没有目标文件 = 本条失败，不要干等。返回为空仍以磁盘为准
5.1 落盘后跑机械检查（阻断）：
   `py -3 <技能包根>/skills/4-code/3-code-step-skill/scripts/tool-ci-check-step-code.py --code-root <code_root> --series <series> --game <game> --report <module>/4-code/runtime/step_code_check.md`
   非 0 只修报告点名的缺 include / 重复类，禁止整份重写；仍红停。
5.2 state 唯一（阻断）：每个 `GetStateEnum()` 必须是本 Step 独有；派生类必须与基座语义一致（`MKongStep`=直杠 / `CKongStep`=暗杠 / `TKongStep`=补杠），禁止两个 `CreateStep<T>` 共用同一 state。落盘后跑
   `py -3 <技能包根>/skills/4-code/7-code-coverage-skill/scripts/tool-ir-extract.py --code-root <code_root> --series <series> --init <code_root>/src/game_<series>/<game>_server/game_init.cpp --module-dir xtemp/<module> --check-state --gate`
   非 0 即停，先改 state 或基类，禁止带病编译。
5.3 归属（阻断）：落盘前读 `4-code/runtime/code_ownership.yaml`。`readonly`（系列/框架）禁止写码：写 `4-code/runtime/compile_escalation.md`、记 `status=upstream_blocked`，不询问、不授权、不改共享层。只有 `writable`（本玩法目录；`series_state=new` 才含系列公共层）可写；改已有文件前必须有 `4-code/runtime/code_auth_allow.yaml` 对应行。子 Agent 每次写/改前跑 `tool-ci-check-existing-code.py --check-file <target> --action modify`；非 0 即停。

**调度硬卡**：按预估体量从大到小先发。`runner=main` 或单独调用时直接并发派子 Agent，每批最多 8；`runner=workflow` 且条目数 > 8 时用 `plugins/index/workflow/sdd_pool.js`，`args={phase: "code-step", concurrency:8, items:[{key,prompt,files}]}`，等待结果并检查 `failed`。派发前核对 `files` 不重叠；并行或 workflow 不可用时停止并报告，禁止串行代跑。
6. 全部展开 type **磁盘已有**完整 `.h/.cpp` 后 **再派 1 个 Agent**（yaml `type: include-com`，并发 1；不必等子 Agent 返回；**不进**第 1 步 StepKey 展开）。只改本层收头 `include_*_com.h`。prompt 填本 skill「include 收口」段，注入该条 yaml 展开后的 `input_files` 与 `code_root`（禁止写死 how 路径）。收头路径按该条 `input_files` 里的 how 只算一次。读 `dd_init` 全表每个系列类，把对应 `#include` 写齐；禁止删已有头，禁止改任何 Step `.h/.cpp`。校验：全表每个系列 `CreateStep` 类都能在收头文件找到对应 include

完成后打印：`✅ code-<type> 已完成`。字段与清单以 `step.yaml` 为准；各条模板与规则以该条 yaml 字段为准。收头 include 以第 6 步磁盘为准。

scripts/：`tool-ci-resolve-step-header.py`（按基类名解析真实头，禁拼文件名）、`tool-ci-check-step-code.py`（缺 include / 重复类检查）。

## 禁止

前置：yaml `input_files` 已齐。
禁止 `mark_phase`。
主 Agent 只读 `step.yaml`（含 `code_root`）、以及取参用的 `xc_spce_info.json` / `change.yaml` 的 `game_info`。禁止探目录；禁止读 publish / rules / input 正文。禁止再去翻 `scaffold.yaml`。
校验只认磁盘上的目标文件；禁止 `git status` / `git diff` / `git log` 当落盘证据。

## include 收口

主 Agent 第 6 步原文贴给子 Agent；禁止改写。只注入路径，禁止贴 `dd_init` 全文。

```
你是 include-com 收口子 Agent，由 code-step-skill 第 6 步调用。

【硬约束】
- 只改本层收头 include_*_com.h；禁止改任何 Step .h/.cpp、禁止改 frame。
- 收头路径按本条 input_files 里的 how 只算一次。禁止 Glob / dir 探存在；Read 失败就按该路径新建。
- 禁止 AskQuestion、禁止 Shell；Grep/Glob 最多 1 次，path 只能是本条 input_files 里只读 how 的白名单。
- 禁止读另一 type 的 publish / rules / 源码。

【输入 · 必须 Read，禁止只扫标题】
- input_files：{input_files}
- code_root：{code_root}

【执行】
1. 读 input_files 里的 dd_init 全表：每个有系列类名的行（非 —、非框架类）必须有对应 #include
2. 按本条 input_files 里算收头的 how 算出本层 include_*_com.h，Read 一次；没有就新建
3. 补齐缺失头，禁止删已有 #include
4. 完成后只打印：✅ code-include-com 已完成 并列出实际写入路径
```
