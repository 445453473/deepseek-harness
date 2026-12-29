---
name: land-source-client-cmd-skill
description: >
  读 M-client-cmd.md + cmd/*.md；Cmd 由 tool-cmd-gen.py 生成，Agent 写 Controller/recover Cmd/基座监听。
  交互步骤卡里的「赋值」由下一步 interaction 写码，本步不写。
  触发：客户端 Cmd / client-cmd-code。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# code-client-cmd-skill
> 归属规则唯一来源：`../code-skill/references/ownership-matrix.md`。

## 变更集前置（强制）

> 规则唯一来源：`../code-skill/references/change-set-rules.md`；本步只处理 `target` 落在本步文件范围的变更行。

## 可空容器写数据（强制）

1. 写 `dealData` 前先读 `script/data/<PlayKey>GameData.ts`：标出声明为 `| null`、或在 `init()` / `_new*()` 中被整体置 null/重建的容器字段。
2. 命中可空容器时**只能整对象重建**（与设计 §3 一致）：`gameData.<容器字段> = { ...data }`；禁止 `gameData.<容器字段>.子字段 = ...` —— 局中首条消息到达时容器仍为 null，必然崩溃。
3. `action=no-change` 的消息也要做「设计 §3 赋值形态 vs 现有代码」一致性核对；形态不一致时不得以「保持基线」放行，本步直接按需求改代码，不回 blueprint。
4. 收尾必须通过 `7-code-client-check-fix-skill` 的 `NULL_01`（可空容器逐字段写入）。

## 0-stage 上下文前置（强制）

1. 从本 skill 的 action plan 切片找本文件服务的 atoms（`symbol_plans.atoms`；不读全量 change set），实现步骤读 `symbol_plans.how_union`。
2. 只读本 skill 的 `land-source/runtime/client_atoms.cmd.md`（已含相关原子的需求/实现/断言/链路，等价于对应 stage 的第 1/3/4/5 段）；需要其他原子时用 `tool-client-stage.py show-atom --atom <ID>`，不读全量 stage。
3. 以 `M-client-*.md` 为代码级权威，以 change set / action plan 为动作权威；stage 与模块文档冲突时以模块文档为准并记缺口。
4. `M-client-cmd.md` §2.2/§2.3、`cmd/*.md`、`M-client-protocol.md` §4.1/§4.2/§6 里动作为新增或修改的 Cmd 类、`initOtherXYListen` / `initRecoverListen` 和发包方法，变更集没有也写。目标文件在基线或写前快照里就改内容，不在就新建。缺行由 plan 补进 `symbol_plans`（`from_module_doc`），只记入本步报告，不向用户提问，不回 blueprint。需求要求改的基线方法按需求改代码；`prewrite` 拒绝时仍改，记报告，不停本步。

## 调用

参数从 `run/change.yaml` 的 `game_info` / `project_info` 读取。

## 执行

1. 确认参数；硬阻断：`blueprint/client/M-client-cmd.md` 不存在则退出。`blueprint/client/cmd/` 仅当 `M-client-protocol.md §4.1` 有局内 Cmd 时必需；为空则跳过 Cmd 生成，仍生成 Controller/根入口。
2. 从 `run/change.yaml` 读取 `game_info.game_id` + `game_info.client_res_id` + `project_info.client_code_root`（缺失回退 `xc_spce_info.json`）；客户端 bundle = `client_res_id`（ResBundle）；`code_root` 即 `project_info.client_code_root`
3. **生成 Cmd 文件**（脚本，内部读 `M-client-protocol.md` + `cmd/{MsgName}.md` + `client_scope.yaml`）：
   ```bash
   py -3 <技能包根>/skills/land-source/land-source-client-cmd-skill/scripts/tool-cmd-gen.py \
     --module-dir run/<module> \
     --scope run/<module>/blueprint/runtime/client_scope.yaml
   ```
   只生成 `代码动作=create/regenerate` 的 Cmd；`no-change` 跳过；`edit` 已存在则保留原文件，按 `symbol_plans` 的 `how_union/anchor` 修改。不在 scope、但 §4.1 已点名且 `cmd/{Msg}.md` 存在时：文件不存在就按详设生成，文件已存在就保留给本步改内容，这不是失败。脚本缺 proto/详设时返回非 0，必须检查 JSON `status`，不得把跳过当成功。
4. **只删声明的文件**：读本 skill 切片 `land-source/runtime/client_action_plan.cmd.json`，仅删除 `action=delete` 列出的文件；**禁止清空 `recoverCmd/` 目录**。默认无删除项。
5. **生成 Controller + 重连 Cmd + 基座 View 监听**（Agent 派发，5 步全链路）：先跑切片：`py -3 <技能包根>/scripts/client/tool-client-action.py plan --module-dir run/<module> --for-skill cmd --slice-only --brief`，只 Read `land-source/runtime/client_action_plan.cmd.json` 的 `symbol_plans`（禁止读全量 plan）；再跑 `py -3 <技能包根>/scripts/client/tool-client-stage.py atoms --module-dir run/<module> --for-skill cmd`，只读 `land-source/runtime/client_atoms.cmd.md`（禁止读全量 `blueprint/client/stages/*.md`），按 `action/merge_mode/anchor` 行动：`no-change` 不写，`edit` 只改声明插入点，`create` 才新建。`from_module_doc` 的符号按详设写：文件已在快照里就改内容，不在就新建。每个 Controller/Cmd/监听符号写前必须跑 `tool-client-action.py prewrite --module-dir <module> --file <file> --symbol <Class.member> --op <action>`。需求或详设要求改这个已有符号时，prewrite 非 0 仍改代码，记入本步报告，不回 blueprint，不停本步，也不要为此向用户提问。再读 `references/agents/cmd-implementer.md` 标准模板，注入以下路径，贴收尾硬卡，派发 `Task`。
   - 先跑 `py -3 <技能包根>/scripts/client/tool-client-skill-config.py resolve --skill <本 skill 目录> --module-dir run/<module>`，按下面取值注入模板变量（禁止手抄 `bundle.yaml`）：
     | 模板变量 | 值来源 |
     | --- | --- |
     | `{input_files}` | `resolve` 输出的 `modules[].input_files`（含编码规则卡：coding / eslint / naming / cmd，必须 Read） |
     | `{publish_template_path}` | `resolve` 输出的 `templates.publish` |
     | `{client_res_id}` | `run/change.yaml game_info.client_res_id`（客户端 bundle；落点 `assets/<client_res_id>`） |
     | `{client_code_root}` | `run/change.yaml project_info.client_code_root` |
   - 读 `M-client-cmd.md` §2 + `M-client-protocol.md` §4。哪些方法归 interaction 由 `client_action_plan.cmd.json` 的 `symbol_plans` 决定。详设标了新增/修改、或带 `from_module_doc` 的符号要写。需求要求改的基线方法按需求改代码。
   - 读 publish 模板 `code-pub-client-controller.md`
   - 按模板生成 `{PlayKey}Controller.ts`（`initOtherXYListen()` 注册步骤 3 生成的 Cmd 类 + `initRecoverListen()` 注册重连 Cmd 类）
   - 按 `M-client-protocol.md` §4.2 + `M-client-cmd.md` §1 的 relink 行生成重连 Cmd 文件，落 `script/protocol/recoverCmd/`；类名逐字取 §4.2 与 `M-client-protocol.md`；禁止用基线重连类名承载玩法新增重连
   - **步骤 5**：只写交互步骤卡没有覆盖的基座监听；`@gf.listen` 必须写在具体 bean 类；同一事件不得重复叠加；步骤卡里的「赋值」留给 `5-code-client-interaction-skill`
   - **禁止用 `console.log` 替代实现步骤**（除非设计文档明确要求仅打日志）
6. 校验：Controller 文件存在非空 + 每个 Cmd 文件存在非空 + 交互表未覆盖的基座监听已写入 + **根入口脚本存在且已入资产库**（见下）；`symbol_plans` 的 `events/guard` 必须满足。

## 根入口脚本（硬要求，交卷前必须满足）

> 新增 `.ts`（Cmd/View/Data）不会自动带 `.meta`；交卷前需在 Cocos 编辑器/accept-build 刷新资源库生成对应 `.meta`，否则资源库不认。


`assets/<client_res_id>/script/Game<client_res_id>.ts` 是 Cocos 资源包的**根入口**，缺它会导致 `run_preview_and_auto.py` 预检直接阻断（退出码 1）：

1. 必须存在 `assets/<client_res_id>/script/Game<client_res_id>.ts`：内容为游戏入口模块（参照模板包 `assets/<template_id>/script/Game<template_id>.ts`；`<template_id>` 取 `run/change.yaml` 的 `project_info.baseline_game_id`，缺失/空或目录不存在 → `assets/10001/script/Game10001.ts`；也可参照同系列既有包）。入口负责初始化 GameController 与 UI；不要另建根目录同名副作用文件。
2. 必须同时入库：同目录存在 `Game<client_res_id>.ts.meta`，且 `cocoscli eval "asset-db.query-asset-info"`（或 `query-asset-info`）能查到该 uuid；查不到时用 `cocoscli eval` 调 `asset-db.refresh-asset`（或刷新资源库）使其入库
3. 只写 `.ts`、不生成 `.meta`＝未交卷；禁止留给 accept-build 临时补建

## 生成内容

| 输出文件 | 来源 | 内容 |
|------|------|------|
| `{PlayKey}Controller.ts` | `M-client-cmd.md` §2 | Controller 类 + `initOtherXYListen()` + `initRecoverListen()` + `addXYCmd`/`addRecoverCmd` 注册 |
| `gameCmd/XxxCmd.ts` | `cmd/MsgXxx.md` 各章 | 局内 Cmd 类（xyid + 事件 dispatch + dealData） |
| `recoverCmd/{PlayKey}MsgRelinkOnXxxCmd.ts` | `M-client-protocol.md` §4.2 | 重连 Cmd 类（xyid + states + dealData），落 `recoverCmd/` |
| `layer/{PlayKey}Mah*View.ts` 或 `script/control/{PlayKey}Controller.ts` | `M-client-cmd.md` §3 中交互表未覆盖的行 | 基座监听；`监听类` 决定落 View 还是 Controller；交互表的显示与解除不在本步 |

## 5 步全链路映射

| 步骤 | 代码生成 | 来源 |
| --- | --- | --- |
| 1 | 协议号 + 结构体 | 3-protocol/contract 生成物；4-cmd 只检查存在，缺失标 `blocked` |
| 2 | 事件 dispatch | `cmd/{Msg}.md` Step 2 |
| 3 | Cmd 类定义 | `cmd/{Msg}.md` Step 3 |
| 4 | `addXYCmd` 注册 | `cmd/{Msg}.md` Step 4 |
| 5 | 交互表未覆盖的基座监听 | `M-client-cmd.md` §3 |

## 禁止

- 禁止新建 Cmd 类名/文件名——严格按 `M-client-protocol.md` §4 gameCmd 清单
- 禁止遗漏 `addXYCmd` 注册
- 禁止遗漏交互表未覆盖的基座监听
- 禁止私造事件名或协议号
- 禁止写入交互步骤卡里的「赋值」
- 禁止遗漏根入口脚本 `Game<client_res_id>.ts` 与其 `.meta`（缺一即未入库）
- 禁止 TBD / ??? / 待补充 / 待确认（TypeScript 可选属性 `?` 合法）
完成后打印：`code-cmd 已完成`
