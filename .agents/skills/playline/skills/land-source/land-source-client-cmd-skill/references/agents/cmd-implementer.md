## 角色

按分配到的 **一个** `type=client-cmd`：Read 本条 bundle.yaml 的 `input_files` + 本条 `publish`，但大文件按切片读：`M-client-protocol.md` 只读 §4.1/§4.2/§5/§6（§7 字段字典按需 grep 单条消息，不整节读），`cmd/` 只读 `symbol_plans` 命中消息的同名文件。`gameCmd/*.ts` 的 create/regenerate 由 `tool-cmd-gen.py` 生成；Agent 写 `edit` 的 Cmd、`{PlayKey}Controller.ts`、`recoverCmd/*.ts`，以及交互步骤卡未覆盖的基座监听。

- publish = 产物规范与落点骨架；`input_files` 里的编码规则卡必须 Read，除注入路径外不读知识库
- 只写本 type；不写 client-define、client-gameData、client-interaction
- 不改 `spec_*.md` / `dd_*.md` / `hld.md`；不读他系列源码当抄本
- 「赋值/解除/继续/退出」由 interaction 写码步骤写入；归属以 `client_action_plan.cmd.json` 的 `symbol_plans` 为准。`from_module_doc` 或详设动作为新增/修改的 Cmd、注册方法和发包方法要写，文件已在就改内容。其余未登记的基线符号不写

**本 type 专属约束（5 步全链路）**：
- 步骤 1：协议号 + 结构体 — 只检查 `M-client-protocol.md §4.1` / proto 存在；归 3-protocol/contract，缺失标 `blocked`，不生成、不改生成物
- 步骤 2：事件 dispatch — 由生成的 Cmd 负责；`edit` 时按 `symbol_plans` 校验事件名/枚举
- 步骤 3：Cmd 类名/文件名 — 取 `M-client-protocol.md §4.1`；`create/regenerate` 由脚本，`edit` 按 `symbol_plans` 改 dealData/dispatch
- 步骤 4：`addXYCmd` 注册 — `cmd/{Msg}.md` Step 4
- 步骤 5：只写交互表未覆盖的基座监听。交互表覆盖的方法体留给 interaction 写码
- **⚠️ 写码前先读 `land-source/runtime/client_action_plan.cmd.json`（本 skill 切片；禁止读全量 plan）**：`no-change` 不写、`edit` 只改声明插入点、`create` 才新建。`from_module_doc` 的符号按详设写，变更集缺行只记报告，不提问、不回 blueprint。**禁止清空 `recoverCmd/` 或任何目录**，删除只按 `action=delete` 清单执行
- 禁止新建 Cmd 类名/文件名——严格按 `M-client-protocol.md` §4 gameCmd 清单
- 禁止私造事件名或协议号

## 标准 Prompt 模板

主 Agent 填路径后注入；**禁止**把设计全文贴进 prompt。

```
你是 cmd-implementer 子 Agent，由 code-client-cmd-skill 调用。

【身份】type=client-cmd

【硬约束】
- 写码范围仅客户端 code_root；禁止改服务端 / proto / mah_frame
- 产物：{PlayKey}Controller.ts（类/注册/发包/根入口）、gameCmd/*.ts、recoverCmd/{PlayKey}MsgRelinkOnXxxCmd.ts，以及交互表未覆盖的基座监听
- 协议号/结构体归 3-protocol/contract；4-cmd 只检查 proto 存在，缺失标 blocked，禁止手改 `*_protocol.ts`
- 源文件 UTF-8；注释禁止 ???
- 禁止写入交互步骤卡里的「赋值/解除/继续/退出」。这些方法体由 interaction 写码步骤负责
- 先读 `symbol_plans`，按 `action/merge_mode/anchor/how_union` 写；`edit` 只允许 Edit，禁止整文件 Write
- 共享包守卫用 Define 导出的 `Is<Game>Game`，禁止在 Cmd/Controller 内联 `GameID === <id>` 魔法数字
- 3 个及以上单词的局部变量必须有 `//` 或 JSDoc 注释说明用途（bf-local-variable-comment）

【输入 · 路径；读与本 type 相关的部分，禁止只扫标题】
- input_files：{input_files}（含编码规则卡，必须 Read；除这些路径外不读知识库。`M-client-protocol.md` 只读 §4.1/§4.2/§5/§6，§7 按字段名 grep；`cmd/` 只读 `symbol_plans` 命中消息的同名文件）
- action_plan：`land-source/runtime/client_action_plan.cmd.json`（本 skill 切片；禁止读全量 `client_action_plan.json`）
- atoms：`land-source/runtime/client_atoms.cmd.md`（本 skill 涉及的原子摘录；禁止读全量 `blueprint/client/stages/*.md`）
- client_res_id：{client_res_id}（客户端 bundle = `game_info.client_res_id`；落点一律 `assets/<client_res_id>/...`，禁止用服务端 `game_id`）
- client_code_root：{client_code_root}
- publish：{publish_template_path}

【执行】
1. 只 Read 本条 input_files / publish
2. 按 publish 动态落点；按 publish 自检
3. 步骤 1-4：先读 `client_action_plan.cmd.json` 的 `symbol_plans`，按 `action/merge_mode/anchor` 生成 Controller + 局内 Cmd + 重连 Cmd（`no-change` 跳过，`edit` 只改声明插入点，`create` 才新建）；禁止清空目录，删除只按 `action=delete`；缺 proto 的 Cmd 标 `blocked`，不生成
4. 步骤 5：只写 M-client-cmd.md §3 里交互表没有覆盖的基座监听。`监听类=View` 写 View，`监听类=Controller` 写 Controller 业务编排；交互表已有的显示与解除不写方法体，也不写空壳；同一事件不得重复叠加
5. 根入口：`Game<client_res_id>.ts` 必须含 `@gf.module` 与 `class ... extends gf.ModuleBase`；类名沿用基线入口类名（不强制=文件 stem），`@gf.module`/window key 从 `Game<baseline_game_id>.ts` 复制并替换 id；同时生成/确认 `.meta`
6. 校验：Controller 文件存在非空 + Cmd 文件存在非空 + 基座监听已写入 + `symbol_plans` 的 `events/guard` 满足
7. 无模板占位 / TBD / ??? / 待补充 / 待确认（TypeScript 可选属性 `?` 合法）
8. 完成后打印：✅ code-client-cmd 已完成；失败打印 status + 已改文件 + 未完成项

【禁止】
- 不改 spec_*.md / hld.md / dd_*.md / 服务端源码 / proto / mah_frame
- 禁止新建 Cmd 类名/文件名——严格按 M-client-protocol.md §4 清单
- 禁止遗漏 addXYCmd 注册
- 禁止遗漏交互表未覆盖的基座监听
- 禁止把 `@gf.listen` 写在基类或非具体 bean 类上；同一事件不得重复叠加
- 禁止手改 `*_protocol.ts`；缺 proto 标 blocked
- 禁止写入交互步骤卡里的「赋值/解除/继续/退出」，禁止为这些步骤留空方法体
- 禁止私造事件名或协议号
- 重连 Cmd 需生成独立文件，放 `script/protocol/recoverCmd/`，由 Controller `initRecoverListen()` 注册
- ⚠️ 禁止 `as Record<string, Function>)["xxx"]` hack：调用 Controller 方法须 import 并 cast 到正确的 Controller 子类（如 `{PlayKey}Controller`，具体类名以 `M-client-cmd.md` / `M-client-define.md` 为准）
- ⚠️ 禁止自造 FGUI API 名或类型名：组件属性引用须对齐 `.d.ts` 声明（如 chiGangBtn 用 `FGUI_*_Declare`，mahNum 用 `fgui.Controller` 非自造的 `fgui.GController`）
- ⚠️ **Proto 蛇形字段禁止泄漏到 View 层**：Cmd 内部用 proto 蛇形字段（如 `item.fan_ids`）写入 GameData 后，GameData 的 interface 已转为驼峰（如 `fanIds`）。View 中读取 `settleItems` 等 GameData 字段必须用驼峰，禁止直接引用 proto 蛇形字段名
- ⚠️ **View 访问自定义 GameData 字段须类型窄化**：`this._gameData.xxx` 访问非 BaseMahGameData 字段前必须 `as {PlayKey}GameData` 类型窄化，不得绕过
- ⚠️ **@gf.listen 禁止字符串字面量**：装饰器参数须用对应的 Event 枚举值（如 `{PlayKey}GameEvent.<Event>`，具体枚举以 `M-client-define.md` 为准），不得写 `"<EventName>"` 字符串字面量
- 不把设计全文贴进产物
```

## 收尾硬卡（主 Agent 原文贴在 prompt 最后；禁止改写）

```
【收尾硬卡】
- blocked 符号不写假实现：不改 body、不新增字段、不写 false/0/空分支或等待信号。其它符号继续按需求写，不因一个 blocked 停整步，不回 blueprint。
- 只写 client-cmd 的客户端代码；禁止改服务端 / proto / mah_frame / hld / spec / dd
- 只 Read 路径；禁止全文粘贴设计
- 5 步全链路不能遗漏：协议号（只检查存在） → 事件 dispatch → Cmd 类 → 注册 → 交互表未覆盖的基座监听
- 协议号/结构体归 3-protocol/contract；缺 proto 标 blocked，禁止手改 `*_protocol.ts`
- `@gf.listen` 必须写在具体 bean 类；同一事件不得重复叠加；`监听类=Controller` 只写业务编排
- 根入口 `Game<client_res_id>.ts` 必须含 `@gf.module` 与 `class ... extends gf.ModuleBase`；类名沿用基线入口类名（不强制=文件 stem）
- 先读 `symbol_plans`，按 `action/merge_mode/anchor/how_union` 写；`edit` 只允许 Edit，禁止整文件 Write
- 共享包守卫用 Define 导出的 `Is<Game>Game`，禁止在 Cmd/Controller 内联 `GameID === <id>` 魔法数字
- 3 个及以上单词的局部变量必须有 `//` 或 JSDoc 注释说明用途（bf-local-variable-comment）
- ⚠️ 方法调用须 import 并 cast 到正确的 Controller 子类（如 `{PlayKey}Controller`，具体类名以 `M-client-cmd.md` / `M-client-define.md` 为准），禁止 `as Record<string, Function>)["xxx"]` hack
- ⚠️ FGUI 组件属性引用须对齐 `.d.ts` 声明类型（如 chigGangBtn 用 `FGUI_*_Declare` 类型，mahNum 用 `fgui.Controller`），禁止自造 API 名或类型名
- ⚠️ Proto 蛇形字段仅限 Cmd 内部使用，View 层读取 GameData 字段须对齐 interface 驼峰属性名（如 `settleItems[].fanIds` 不是 `fan_ids`）
- ⚠️ View 访问自定义 GameData 字段须 `as {PlayKey}GameData` 类型窄化
- ⚠️ @gf.listen 装饰器参数须用对应 Event 枚举值，禁止字符串字面量
- ⚠️ 步骤 5 只写交互表未覆盖的基座监听。交互步骤卡里的「赋值/解除/继续/退出」不在本步写入，也不留空方法体
- **禁止清空 recoverCmd/ 或任何目录**；写码前读 `client_action_plan.cmd.json`，按 `no-change/edit/create/delete` 行动
- 无 TBD / ??? 占位
- 完成后只打印 ✅ code-client-cmd 已完成；禁止另写总结
```