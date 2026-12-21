---
name: design-detail-client-interaction-skill
description: >
  把和界面有关的需求都展开成有序交互步骤卡。有可赋值 FGUI交付 的按原子写 §1；没有 FGUI交付 的可见界面写 §2。
  链路分类是 game-data 只说明数据在哪组装，不免除界面步骤。赋值抄 FGUI交付，不改写成框架方法。
  用于 design-detail 客户端协议之后、Cmd 之前。
  触发：客户端交互 / client-interaction。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# design-detail-client-interaction-skill
## 0-stage 前置与写后校验（强制）

1. 跑 `py -3 <技能包根>/xc/tools/client/tool-client-stage.py verify-done --module-dir xtemp/<module> --strict`；非 0 即停，回 `0-design-detail-client-stage-skill`。
2. 跑 `py -3 <技能包根>/xc/tools/client/tool-client-stage.py verify-filter --module-dir xtemp/<module> --module interaction --strict`；非 0 先回 0-stage `accept` 重新生成。Read `3-design/runtime/stages/by_module/interaction-requirements.md`：这是全部 client/both 原子的触发条件、客户端交互、限制禁止、验收。步骤按「客户端交互」拆。每步写 `原文id：` `V-FAN-01`，只替换「原句照录」整段。条件、动作、控件和已拆开的分支照旧。Read `3-design/runtime/stages/by_module/interaction.md`：只取 `归属=新增` 且分类含 interaction 的行，用来填顺序和类方法；该文件为空不代表无变更。需要回查时用 `py -3 <技能包根>/xc/tools/client/tool-client-stage.py show-atom --module-dir xtemp/<module> --atom <原卡 ID>`，不读整份 stage。全文里的「见 `<原子>`」再 show-atom；那一步的 `原文id` 写该原子，或单独成卡。条件、动作照旧写入，不另贴「原句照录」。
3. 和界面有关的都要设计。`FGUI交付` 写了组件、控制器或挂载实例的，按原子写 §1，一张卡一个原子，顺序与 1-spec 出现顺序一致。块里没有这三项的不写步骤、不造节点。没有 `FGUI交付`、但「客户端交互」写了位置、文案、颜色、显隐、底板或控件的，写入 §2，含无改动原子。控件和赋值抄该段原文，不私造控制器名。链路 `分类` 只有 `game-data` 时仍要写界面步骤。没有新增交互行时，`赋值` 写沿用的方法，或 `无（原因）`。仅当没有任何可赋值 `FGUI交付`、也没有上述可见界面时才写 `> 本次无变更`。
4. 行 ID：§1 用 `{原子ID}-{n}`，§2 用 `I-{组名}-{n}`；`n` 与步骤序号一致。不另编 `UI-*`。业务表只加 `ID` 列，不写需求覆盖索引/变更索引。
5. 写完跑 `py -3 <技能包根>/xc/tools/client/tool-client-stage.py module-check --module-dir xtemp/<module> --module interaction --strict`；非 0 只补缺口行。

## 步骤展开（强制）

- 步骤按「客户端交互」全文拆。一件显示或解除是一步，`1..N` 不按新增行数截断。位置、画面、文案格式的主句写入 `动作`，分叉写入已拆开的 `分支`。条件、动作、控件照旧。只把「原句照录」整段改成 `原文id`。新增行只填这些步骤的 `事件 → 监听` 和 `赋值` 里的类方法。
- 文案里的计数口径写在这一步的 `分支`。客户端是否重算见 `data/fw-data-model.md`「服务端结果」。展示规则不删。
- 一个 UI 内多分支、多控件、多状态时，按 `1..N` 拆成独立步骤，不要把多个动作塞进一行。
- 每步必须有 `原文id / 条件 / 动作 / 赋值 / 事件 → 监听 / 控件`。分叉用 `分支` 子 bullet，一句一条。缺 `原文id`、id 不在关联原子项，或带位置、文案格式、控件、画面的原子没有步骤引用，报 `interaction_source_id_missing`。
- 赋值为设页 0，或页名是「不显示 / 隐藏」的那一行，类型写 `解除`。先后关系可以写在 `条件` 里，控件用组件加联动节点，参数用来源。不把「设页」改写成框架方法。
- 没有 `FGUI交付` 的可见需求写 §2。位置、文案、颜色、显隐、底板都算界面，不得因为没有可赋值控件或链路被标成 `game-data` 就跳过。不得私造节点或事件。有 `FGUI交付` 但没有组件、控制器或挂载实例的，不写步骤。
- 同一控件的排序、每行个数、入口只由一步写。动作卡只写何时直发、何时打开哪一个 `Class.method`；排序和行序只写在表现卡。分支写了打开面板，赋值必须调用另一个类的方法。`类型=解除` 写关闭方法，不与显示步共用一个方法。监听与消息的对应见 `step/fw-step-event.md`「监听时序」。对不上报 `interaction_listen_message_mismatch` / `interaction_layout_conflict` / `interaction_open_call_missing` / `interaction_dismiss_uses_show`。

## 调用

参数从 `xtemp/change.yaml` 的 `game_info` / `project_info` 读取。

## 执行

1. 确认参数；硬阻断：`1-spec/stages/` 或 `3-design/client/M-client-protocol.md` 不存在则停
2. 解析配置（唯一机器可读源，不要手抄输入清单）：
   `py -3 <技能包根>/xc/tools/client/tool-client-skill-config.py resolve --skill <本 skill 目录> --module-dir xtemp/<module>`，按输出的 `input_files` / `lookup_paths` / `publish` / `outputs` 派 Agent；`PROBLEM` 非空即停。`lookup_paths` 按题检索，路径必须存在，不整份读，不贴正文。
3. 读 `<module>/change.yaml`（缺失则 `xtemp/change.yaml`）：`play_mode_id` 存在且不同于 `game_id` 为 overlay。overlay=yes 时 `baseline_code` 取 `project_info.template_client_code`（空或目录不存在则停）。把 `overlay` / `baseline_label` / `game_name` / `baseline_code` / `ResBundle` 注入子 Agent（`ResBundle` 取 `game_info.client_res_id`，客户端资产路径一律 `assets/<ResBundle>`，禁止用 `game_id` 代替）。
3.1 跑 `tool-client-scope.py evidence --module-dir xtemp/<module> --doc interaction --strict`；`missing/ambiguous` 非空即停（该工具的 interaction 解析已按有序步骤格式更新）。
4. 派 1 个 Agent：填 `references/agents/interaction-designer.md` 标准模板（注入路径 + overlay 四字段 + evidence / baseline_index），贴收尾硬卡
5. 校验 `M-client-interaction.md` 存在、非空、无占位；§1 每个可赋值 `FGUI交付` 原子一张 `### {原子ID}` 步骤卡，顺序与 1-spec 一致；§2 的 `UI-*` 按交互发生顺序，不受 §1 约束；步骤是连续 `1..N` 有序列表；每步有 `原文id / 条件 / 动作 / 赋值 / 事件 → 监听 / 控件`；每个 §1 卡至少一个 `类型=解除|继续|退出` 步骤

完成后打印：`✅ interaction 已完成`。字段与清单以 `bundle.yaml` 为准。

## 禁止

- 不改 `stages/`、`M-client-protocol.md`。
- 禁止新造协议字段、类名、方法名。
- 禁止生成 TypeScript 代码。
