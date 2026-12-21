---
name: 3-design-detail-step-skill
description: >
  读 references/yaml/<profile>/step.yaml，按 modules[] 派 step-designer。
  用于 3-design-detail steps、单类重跑 --type。
  触发：steps。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# design-detail-step-skill

读 `references/yaml/<profile>/step.yaml` 的 `modules[]` → 按开号产出的 `runtime/step_roster.md` 展开 type（环上每只都派）→ **每条派 1 个 Agent**→ 写该条 `output`。
子 Agent 角色：[`agents/step-designer.md`](agents/step-designer.md)（**禁止**注入 `architect.md`）。

本步只做 Steps。input 不同才开专条；相同走 `type: <type>` 模板条。编号从本条 yaml 准读的 spec 按 how 分析；比父类头文件决定复用还是重写。禁止预分配、禁止注入 owned_ids。

## 调用

```text
design-detail-step-skill --module <module> [--profile <profile>] [--type <类>]
```

--module 缺省读 change.yaml.game_info.game_id。
--series 缺省读 change.yaml.game_info.logic_series。
--game 缺省读 change.yaml.game_info.logic_game。
--profile 缺省读 change.yaml.project_profile。
--type 缺省用展开后的全部 type。

参数未传入直接使用默认项。禁止反问！

> `<profile>` 取 `doc/xc_spce_info.json` 的 `project_profile`；须与 `xtemp/change.yaml` 的 `project_profile` 一致，缺失或不一致即停。读取 `references/yaml/<profile>/step.yaml`。

## 执行

1. **开号**（禁止读脚本源码；只出 `3-design/runtime/step_roster.md`）。整阶段清过或 roster 不在：**必须先跑本步再派**。禁止预分配编号。
   `py -3 <技能包根>/skills/3-design-detail/6-design-detail-check-skill/scripts/tool-dd-check-blueprint.py --module-dir xtemp/<module> --owned-ids`
2.0 口径表前置（硬卡）：派 `result` 前必须有 `3-design/runtime/settle_matrix.yaml`，派 `zhuang` 前必须有 `zhuang_fsm.yaml`，有变体窗口（亮倒 / 扣牌 / 换牌等）前必须有 `window_matrix.yaml`。缺就先跑：

```bash
py -3 <技能包根>/skills/3-design-detail/6-design-detail-check-skill/scripts/tool-dd-seed-runtime-rules.py \
  --module-dir xtemp/<module>
```

seed 只出 `.seed.yaml` 骨架，由主 Agent 依 spec / hld / 知识库填成正式表；禁止让 `dd_step_result` / `dd_step_zhuang` 用「按配置算」代替逐分项 / 轮庄口径。

2. 先取派发清单（唯一来源 `step_roster.md`）：
   ```bash
   py -3 <技能包根>/skills/3-design-detail/3-design-detail-step-skill/scripts/tool-dd-list-steps.py \
     --module-dir xtemp/<module> --partial
   ```
   读 `references/yaml/<profile>/step.yaml` 与上面命令输出的 `types`；对 `unexpected` 逐项核对阶段链和基线，冲突项填 `blocked`，独立项继续；`missing` 记入卡点并回查名册，不得自行造 Step。**`step.yaml` 只是模板库，不是派发清单**，命令输出的 type **每只都派**，禁止拿「像是复用」当理由少派；输出里没有的 type 一律不派。`step_waivers` 已承接的步骤命令会去掉，旧 `step_roster.md` 仍写着也不派、不补 `dd_step_<type>.md`。文件不存在时，要不要首写由子 Agent 比父类头文件自己定。已有非空正文禁止删掉重写，只定点修复。有 `--type` 则过滤，未传入则用命令输出的全部，禁止反问。清单末尾的「hld 阶段覆盖」段给出每个 hld 阶段的承接方式：`framework` / `waiver` / `default` 不要求 dd，`derived` 必须出 dd（缺即闸门红）。框架类同时被豁免时按 waiver，不按框架必挂。
3. 先读 yaml input_files 里的 `ref-step-map.yaml`，按 `type_aliases`/`kind_map` 查表；映射只认知识库，禁止在 SKILL.md 写死。
3. 每条 type 选 yaml 模块：先按 `modules[].type` 等于该 type，再按已注入映射查对应模块；均无才用 `type: <type>` 模板条。映射只用于选择模块，替换 `<type>` / `output` 仍用本条展开 type。展开该条路径（替换 `<module>` / `<type>` / `<series>` / `<game>` / `<profile>`（YAML 里的 `<...>` 代码路径变量从 `xc/profiles/<profile>/profile.yaml` 的 `code_root` / `layout` / `files` / `ai` 取）；`knowledge/` → `xc/knowledge/`；本条 `publish` / `rules` 以本 skill 根展开成完整路径；`output` → `xtemp/<module>/3-design/server/`，禁止写成 `xtemp/`）。同时展开本 yaml 根上的 `lookup_paths`，每个文件或目录必须存在。注入给子 Agent 的路径一律是展开后的完整路径，禁止给相对路径。禁止注入 owned_ids
4. 每条注入 `3-design/runtime/code_ownership.yaml`。缺对应 input：该条停手并注明，不静默忽略；失败不阻断其它行。承接认 `units.yaml` 里的原卡 ID 和消息引用。不读、不写 `unit_<type>.md`。原卡只保留已有 ID，不注入正文，不把 `unit_inputs` 的 `text` 当需求。原卡、协议和基线只在已展开的 `lookup_paths` 里检索：原卡按 ID，协议按消息短名，基线按符号；ID 不新增、不修改、不拆新编号。`how-data` / `how-config` / `how-tile-encode` 也在这份检索里：本步要写过程袋口、创房 key、牌值字面量时才打开，不整包读。`lookup_paths` 不列入 `input_files`，不整包读取。
5. **每条派 1 个 Agent**：由 Agent 按第 3 步确定的结果写 `3-design/runtime/step_dispatch_plan.json`，格式 `{"lookup_paths":["绝对路径"],"steps":[{"type":"...","input_files":["绝对路径"],"publish":"绝对路径","rules":"绝对路径","code_root":"绝对路径","output":"绝对路径"}],"blocked":[{"type":"...","reason":"..."}]}`；`lookup_paths` 填本 yaml 已展开的检索路径，无阻塞填空数组，单 `--type` 另填顶层 `type`。每个名册 type 必须且只出现一次；按已核实的工作量排序。运行：
   `py -3 <技能包根>/skills/3-design-detail/3-design-detail-step-skill/scripts/tool-dd-step-dispatch.py --module-dir xtemp/<module> --plan xtemp/<module>/3-design/runtime/step_dispatch_plan.json --out xtemp/<module>/3-design/runtime/step_dispatch_args.json`
   退出码 2：计划没写完。`pending` 里是没带逐 type 展开路径的条目，不是 `blocked`，也不是闸门失败。同一轮按第 3 步把 `input_files` / `publish` / `rules` / `code_root` 写成绝对路径后再跑。禁止把 `pending`、`steps=0` 或「没带逐 type 路径」当成阻断，禁止写「要在此处继续」后结束本轮。
   退出码 1：按 stderr 补计划或名册，同一轮再跑。这不是交卷。
   退出码 0：`items` 非空就立刻派，禁止先写进度。`runner=main` 或单独调用按 `items` 原有 prompt 直接并发派子 Agent，每批最多 8，派发前核对 `files` 不重叠；`runner=workflow` 则调用 `plugins/index/workflow/sdd_pool.js`，`args` 为文件内容，等待结果并检查 `failed`。并行或 workflow 不可用时停止并报告，禁止串行代跑。`blocked` 只保留磁盘上确实不存在的绝对路径；这些项按第 5.1 步处理，独立项照派。名册缺项未解决不得交卷。禁止用 `script` 重写清单、路径或派发逻辑。子 Agent 按角色卡读取知识与自检。
5.1 **冲突与缺输入闭环**：先汇总 `blocked`、子 Agent 的冲突与证据；对照需求、概要、基线及已立项详设，由主 Agent 裁定权威口径和受影响文件，不由脚本判断。独立项继续；只阻断依赖缺口的项。
   - 已登记 unit 缺路由：回单元分拣，只补相关路由分片并重新合并，再跑 `tool-dd-check-units.py --module-dir`。不回已删除的单元详设，不跑单篇 `unit_<type>.md`。缺其它 3-design 详设：回对应编号 skill，缺文件首写、已有正文按证据定点修复。禁止改 1-spec / 2-arch 冻结产物。
   - 同阶段文件冲突：编排裁定一次。保留与需求原卡字面一致的那一篇；两篇都不一致时保留先落盘的那一篇。另一篇只改冲突锚点，单文件单写者，不整篇覆盖，不因同一锚点再开一轮。逐篇跑该文件既有 `--file` 校验，unit 或路由变更再跑 unit 闸门；校验失败只按报告继续修，未通过不得重派依赖项。
   - 修后核对受影响调用链和输入；路由变化则重新合并、重新取 roster 并重新核对所有受影响项。按原有 run-manifest 登记修改的产物及输入摘要；将已解除阻塞的 Step 加回计划 `steps`，并由主 Agent 在计划顶层 `redispatch` 列出须重新执行的 type，重新运行第 5 步，仅派这些项；已有非空 Step 在该项填 `repair:{anchors:已裁定锚点,evidence:依据}` 定点补跑，缺文件不填 `repair`、按首写。未受影响且已通过的项不重派。
   - 重复执行「修复→校验→定点重派」最多 5 波；每波将冲突、裁定依据、修改文件、校验结果和待重派 type 记入本轮 `3-design/runtime/step_repair_rounds.md`，重启沿用同一轮记录。文件尚未落盘：即使子任务称要改上游，也不改上游，按第 6 步缺文件重派一次首写。依据不足或 5 波仍未落盘时记录剩余缺口，不进依赖步骤和写码。禁止通过重复首写把已计入的波次清零。
6. 校验各 `output` 存在、非空、无占位；新增行都有原子项 ID 和一句话。子 Agent 打印的 ✅ / `path=` **不算**完成。「已探索 N 次读取」**不算**进度。缺文件或空：只重派该条一次做首写。已有非空正文：禁止删除全文，禁止整份 Write，禁止兜底覆盖；只按报告锚点 StrReplace。禁止主 Agent 自判缺编号 / 缺格子 / 缺符号。必须先跑第 8 步 `--file`；只认该分报告里的 type / 符号。未跑脚本 / 无报告 / 报告正文「无」→ 禁止派补跑。禁止把闸门怎么验反推成待写清单，禁止用对话分析加符号，禁止因「两篇要对齐」绑派其它 type。闸门 `REDISPATCH` / 【补跑】一律只修该分报告缺口。同一缺口最多 5 波，到顶仍不齐则停手并报告剩余缺口，禁止再派，禁止兜底重写。未失败禁止代写
7. **登记**（按已落盘 `dd_step` 写 owned_ids 并刷新 `step_strategy`）。禁止手写 `step_strategy.md`：没有对应 `dd_step_*.md` 的步骤只能是「未产出」，禁止先填焊装类。
   `py -3 <技能包根>/skills/3-design-detail/6-design-detail-check-skill/scripts/tool-dd-check-blueprint.py --module-dir xtemp/<module> --register`
7.0 子 Agent 返回必须带 `lint=0`（落盘后自跑 `tool-dd-check-blueprint.py --file`）；主 Agent 只处理未带 lint 或仍红的条目。
8. 对各已落盘 `output` 分别验（禁止扫其它 type；禁止读脚本源码）。**子 Agent 已带回 `lint=0` 的条目免验**；需复验的多条用一条消息并发跑（多个 bash 调用），禁止 foreach 串行：
   `py -3 <技能包根>/skills/3-design-detail/6-design-detail-check-skill/scripts/tool-dd-check-blueprint.py --module-dir xtemp/<module> --file <该条 output 绝对路径>`
   非 0 → Read 该分报告，只按报告 `- 缺` / `- 须补符号` / `- 原文` 重派只修该条，再验一次。补跑必须带 6-design-detail-check-skill【补跑】段，禁止套首写「knowledge 必读且全读」，禁止贴补法 / hint。禁止用第 6 步自判清单。同一缺口最多 5 波；到顶仍不齐则停手并报告，禁止兜底重写全文
   退出码 0 = 该条结构完成。禁止在编号 skill 并进未点名（留给第五步整包收口）

9. **跨 Step 功能点生成**：全部 roster 对应 Step 已落盘并通过第 8 步后，按 [`agents/step-cross-feature.md`](agents/step-cross-feature.md) 的分析 Prompt 派 1 个只读 Agent，标题使用 `step-cross-feature-analysis`。输入取本轮所有 Step 模块及 `type: <type>` 模板已展开的 `input_files`、已注入的 Data 详设和 roster 对应的全部 Step 文件；按第 3 步展开完整路径，缺必需输入即停。单 `--type` 重跑也须按全部 roster 展开这些只读输入并核对全部基础 Step，缺失时停手，不以局部结果代替全量分析。生成前先确认任务不与已有内容及其他任务重复；业务口径应留在已有权威详设，其他处只按自身职责引用或实现。
10. 回读分析结果。焊环标了复用、父类方法体没有本玩法要的行为：只派原 Step 角色把本篇改成调整，不派 Data。本篇已写调整的，按详设继续，不停止该事项。派 Data 只限第 12 步那一种口，不因这一口停手。两篇已立项详设口径打架：交第 5.1 步裁定保留一篇，不整段停。只读归属没有可覆写钩子、必读输入不在：停止该事项，不改概要；可独立完成的事项继续。空清单须有已核对输入路径，否则不算完成。逐项核对返回的原卡 ID、依据、关联文件、统一口径和每文件行为；缺项或文件不在本轮已展开的 Step 输出清单中即停，不代为猜补。
   将分析返回原文、所核对输入路径及输入文件 SHA-256 写入 `3-design/runtime/cross_step_result.md`；核对末尾 JSON 分组与原文一致，`files` 覆盖全部已核对 Step，`groups` 只写已裁定的关联文件。并在已有运行清单登记结果和所有输入：`py -3 <技能包根>/xc/tools/common/tool-common-run-manifest.py link --module-dir xtemp/<module> --stage 3-design --artifact <文件路径>`；缺运行清单先用 `create`。失败、空结果缺依据或登记失败即停。
   语义分析要复用未受影响的 Step 分片时，运行清单还须登记语义分析共享输入及其目录内文件；无法确认完整性则按全部输入复检。
11. 按 Agent 返回的功能点和文件范围分组：写入文件有交集或共享决策相互依赖的事项合并为同一任务，其余可并行。每组按同一角色卡的生成 Prompt 派 Agent，注入统一口径、依据、对应展开后的 `input_files` / publish / rules 及可写文件；`runner=main` 或单独调用时直接并发派子 Agent，每批最多 8；`runner=workflow` 且有多组时用 `plugins/index/workflow/sdd_pool.js`，`args={phase: "design-detail-step-cross-feature", concurrency:8, items:[{key,prompt,files}]}`，等待结果并检查 `failed`。每项 `files` 必须逐字列全，派发前核对不重叠；并行或 workflow 不可用时停止并报告，禁止同文件并发写。禁止按 Step 数量、关键词或脚本判断是否需要协调。
12. 等全部任务完成，逐项核对返回的功能点、修改文件、锚点和依据；失败、缺项或越界即停。逐项读取涉及的 Step 锚点，按同一口径检查写入、消费和先后是否闭合；不一致只定点处理，无法裁定即停。对涉及的 Step 文件依次跑第 8 步 `--file`，有缺口按该报告定点修复，复验通过后再按第 7 步刷新登记。跨 Step 生成不替代后续语义和结构交卷。
   先按函数名核 Data 详设里的同名口。同名口已经能承接时，形参不一致只派原 Step 角色改本篇调用，不另加口。派 Data 只限这一口：需求里已有字段，相关 Step 蓝图已经点名要调用的写入、读取或清除口，Data 详设没有同名口。由主 Agent 合并同一文件缺口，从 Data skill 的家族 yaml 展开该 type 输入、模板与规则，派原 Data 角色定点修复，禁止覆盖整篇；修后验证 Data 分文件并重新核对相关 Step 的写入、读取和清除。Data 变更后将受影响 Step 交原角色按同一口径定点修复，逐篇复验并刷新第 7 步登记，再更新分析结果及输入摘要。Step 自己的复用或调整问题不派 Data，只派原 Step 角色改本篇。需求里没有这个字段：该行登记缺口，不改概要，不编接口。
   跨步骤生成完成后，重新核对涉及的输入，将最终 SHA-256 更新到结果并重新登记结果及被修改输入；阶段交卷前执行 `py -3 <技能包根>/xc/tools/common/tool-common-run-manifest.py verify --module-dir xtemp/<module> --stage 3-design`，失效即重新核对。

完成后打印：`✅ dd-<type> 已完成`。字段与清单以 `step.yaml` 为准；各条模板与规则以该条 yaml 字段为准。

脚本只跑，不读脚本源码。

## 禁止

前置：yaml `input_files` 已齐。
禁止 `mark_phase`。
禁止在名册 type 还没全部派发或登记成磁盘缺文件之前结束本轮。写一半派发计划、脚本返回 `steps=0` 或退出码 2，都要在同一轮补完再派。
主 Agent 只读 `step.yaml`（含 `code_root`）与 `step_roster.md`；禁止探目录；禁止读 publish / rules / input 正文。禁止再去翻 `scaffold.yaml`。
禁止读 `dd_init.md` 或等它落盘：本步在 Init 之前跑，焊装由 Init 按各 `dd_step` 策略后补。
产物只写 `xtemp/<module>/`，禁止 `xtemp/`。同名文件若出现在 `xtemp/` = 写飞，删掉且本条未完成。

> 每项必须列全写入文件；同一文件同一时刻只允许一个任务，`sdd_pool` 对重叠直接拒派。
