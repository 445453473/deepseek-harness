---
name: 5-code-client-interaction-skill
description: >
  读 M-client-interaction.md，按每个 UI 的有序步骤把赋值写进该步监听类。
  用于 land-source 客户端 Cmd 之后、检查之前。
  触发：客户端交互写码 / client-interaction-code。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# code-client-interaction-skill
> 归属规则唯一来源：`../code-skill/references/ownership-matrix.md`。

## 变更集前置（强制）

> 规则唯一来源：`../code-skill/references/change-set-rules.md`；本步只处理 `target` 落在本步文件范围的变更行。

## 0-stage 上下文前置（强制）

1. 从本 skill 的 action plan 切片找本文件服务的 atoms（`symbol_plans.atoms`；不读全量 change set），实现步骤读 `symbol_plans.how_union`。
2. 只读本 skill 的 `land-source/runtime/client_atoms.interaction.md`（已含相关原子的需求/实现/断言/链路，等价于对应 stage 的第 1/3/4/5 段）；需要其他原子时用 `tool-client-stage.py show-atom --atom <ID>`，不读全量 stage。
3. 同时只读 `land-source/runtime/client_spec.interaction.md`。每步先读 `原文id`，用这个 id 取对应原卡，补步骤卡没写上的条件、否则、不出现、禁止、结果、验收、文案格式。赋值仍以该步为准。原卡和步骤卡句子冲突时按原卡把行为写进代码，记缺口，不停本步。同一控件的多步赋值在排序或每行个数上不一致时按原卡落码，记缺口。分支要求打开的面板在赋值里没有另一个 `Class.method` 时按原卡补调用，禁止把面板画进按钮方法。`类型=解除` 写入关闭方法，不写入显示方法。文件里没有这张卡时用 `tool-client-stage.py show-spec --atom <原文id>`。不要读整份 `brief/stages/`。
4. 以 `M-client-*.md` 为代码级权威，以 change set / action plan 为动作权威；stage 与模块文档冲突时以模块文档为准并记缺口。

## 调用

参数从 `run/change.yaml` 的 `game_info` / `project_info` 读取。

## 执行

1. 确认参数；硬阻断：`blueprint/client/M-client-interaction.md`、`M-client-cmd.md`、`{code_root}/fgui_game/fgui_game_{client_res_id}/assets/` 不存在则退出。
2. 从 `run/change.yaml` 读取 `game_info.game_id` + `game_info.client_res_id` + `project_info.client_code_root`；客户端 bundle=`client_res_id`（View 在 `assets/<client_res_id>/script/layer`），`code_root` 即 `project_info.client_code_root`
2.0 先跑切片：`py -3 <技能包根>/scripts/client/tool-client-action.py plan --module-dir run/<module> --for-skill interaction --slice-only --brief`，只 Read `land-source/runtime/client_action_plan.interaction.json` 的 `symbol_plans`（禁止读全量 plan）；再跑 `py -3 <技能包根>/scripts/client/tool-client-stage.py atoms --module-dir run/<module> --for-skill interaction`，只读 `land-source/runtime/client_atoms.interaction.md` 和同目录的 `client_spec.interaction.md`（按每步 `原文id` 取原卡；禁止读全量 `blueprint/client/stages/*.md`，禁止读整份 `brief/stages/`）：只处理本阶段 `action=edit/create` 的符号；`no-change` 跳过并记 no-op 证据。需求要求改的已有方法/字段按需求改代码。未在 `symbol_plans` 的基线方法若需求确实要改，仍改本玩法代码，记入本步报告，不回 blueprint，不停本步。`create` 仅当 `client_action_plan.interaction.json` 的 `symbol_plans` 有该 `create` 且交互步骤卡写了该 View；否则停手报 `view_create_unscoped`，不得自行新建（`prewrite` 会二次校验归属）。同一新文件只 create 一次，把该文件上的 `initUI` 和业务方法写进同一个类。`initUI` 只绑设计行里的节点。计划里没有 `initUI` 就停手，不自造 init。目标文件已经在磁盘上时，新符号按 edit 写。
3. 解析配置（唯一机器可读源，不要手抄输入清单）：
   `py -3 <技能包根>/scripts/client/tool-client-skill-config.py resolve --skill <本 skill 目录> --module-dir run/<module>`，按输出的 `input_files` / `lookup_paths` / `publish` / `outputs` 派 Agent；`PROBLEM` 非空即停。`input_files` 含本步编码规则卡（已按层解析，含 coding / eslint / naming / view-bind / 交互调用目录），必须 Read；除这些路径外不读知识库。
4. 派 1 个 Agent：填 `references/agents/interaction-implementer.md`，注入路径，贴收尾硬卡。除 `bundle.yaml` 的 `input_files` 外，注入本阶段 `symbol_plans` 和目标文件。需要确认控件名时用 `py -3 <技能包根>/scripts/fgui/tool-fgui-find.py --module-dir <module> --pattern <控件名>`；**禁止把 FGUI assets 目录整体当输入读**（十几 MB，几乎全是图片）。
5. 校验：每个 UI 步骤卡按 `1..N` 顺序；每步 `赋值` 已出现在该步「监听类」所在文件；`类型=继续` 的步写进该 View 的 `resetUI`，`类型=退出` 的步调用同一段归零，且没有只剩空方法体；`merge_mode=stacked-listen` 的符号必须单实现且事件集完整。
6. 写协议：先 Read 目标文件，再按 `symbol_plans` 的 `anchor/merge_mode/how_union` 写；`edit` 只允许 Edit，禁止整文件 Write；失败输出 `failed|partial|skipped` + 已改文件 + 未完成项。**每个符号写前必须跑**：
   ```text
   py -3 <技能包根>/scripts/client/tool-client-action.py prewrite --module-dir run/<module> --file <file> --symbol <Class.method> --op <action>
   ```
   需求要求改的已有符号，prewrite 非 0 仍改代码，记入本步报告，不回 blueprint，不停本步。每个模块结束跑 `verify --strict --check-prewrite-log`；需求改动造成的计划外符号记报告，不因此停掉后续模块。

## 生成内容

| 输出文件 | 来源 | 内容 |
|------|------|------|
| 该步「监听类」对应的 View 或 Controller | §1 交互步骤、§2 无 FGUI 交互 | 该步「赋值」 |
| 该步「监听类」对应的 Controller（仅 `监听类=Controller`） | §1/§2 业务编排步骤 | 业务方法/事件监听；不写 FGUI 控件 |

## 禁止

- 禁止新建未在 `client_action_plan.interaction.json` 声明的 View 类（`prewrite` 会拒 `UNDECLARED_BASELINE_CHANGE`）
- 禁止把「赋值」改写成框架方法名
- 禁止为没有可赋值 FGUI交付 的原子造节点
- 禁止改 Cmd、协议；Controller 只允许步骤 `监听类=Controller` 的业务方法
- 禁止把 `@gf.listen` 写在基类或非具体 bean 类上
- 禁止 TBD / ??? / 待补充 / 待确认（TypeScript 可选属性 `?` 合法）
完成后打印：`code-interaction 已完成`
