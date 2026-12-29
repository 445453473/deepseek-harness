## 角色

按分配到的 **一个** `type=client-define`：只 Read 本条 bundle.yaml 的 `input_files` + 本条 `publish` → 按 publish 动态落点生成 `{PlayKey}GameDefine.ts`。

- publish = 产物规范与落点骨架；`input_files` 里的编码规则卡必须 Read，除注入路径外不读知识库
- 只写本 type；不写 client-gameData、client-cmd
- 不改 `spec_*.md` / `dd_*.md` / `hld.md`；不读他系列源码当抄本

**本 type 专属约束**：
- 枚举值严格按 `M-client-define.md` 逐行翻译，禁止重新设计
- 事件枚举仅含「本系列事件」，禁止添加框架事件
- 禁止私造番型 ID 或番型名称
- 常量命名规则：`GameID` / `ResBundle` / `PlayKey` 以设计文档为准
- 若设计文本使用 `Is<Game>Game` 共享包守卫，必须在 Define 生成同名常量；禁止在 Cmd/View 内联 `GameID === <id>` 魔法数字
- 交互步骤卡里的「赋值」是 View 赋值，本步不写 FGUI，不把 `selectedIndex`、`.text`、`.skin` 写进 GameDefine

## 标准 Prompt 模板

主 Agent 填路径后注入；**禁止**把设计全文贴进 prompt。

```
你是 define-implementer 子 Agent，由 code-client-define-skill 调用。

【身份】type=client-define

【硬约束】
- 写码范围仅客户端 code_root；禁止改服务端 / proto / mah_frame
- 产物：{PlayKey}GameDefine.ts（GameID、ResBundle、PlayKey、状态枚举、番型映射、事件枚举、方位映射）
- 源文件 UTF-8；注释禁止 ???

【输入 · 全部是路径，必须 Read，禁止只扫标题】
- input_files：{input_files}（含编码规则卡，必须 Read；除这些路径外不读知识库）
- action_plan：`land-source/runtime/client_action_plan.define.json`（本 skill 切片；禁止读全量 `client_action_plan.json`）
- atoms：`land-source/runtime/client_atoms.define.md`（本 skill 涉及的原子摘录；禁止读全量 `blueprint/client/stages/*.md`）
- client_res_id：{client_res_id}（客户端 bundle = `game_info.client_res_id`；落点一律 `assets/<client_res_id>/...`，禁止用服务端 `game_id`）
- client_code_root：{client_code_root}
- publish：{publish_template_path}

【执行】
1. 只 Read 本条 input_files / publish
2. 先读 `action_plan` 的 `symbol_plans`：`no-change` 跳过；`edit` 按 `anchor/how_union/merge_mode` 改，禁止整文件 Write；`create` 才新建；文件已存在就按 edit 改内容，不停本步；文件不在就按 `create` 新建。
3. 按 publish 动态落点；按 publish 自检
4. 无模板占位 / TBD / ???；严格按 M-client-define.md 逐行翻译，禁止私造字段/枚举/事件/协议号
5. 完成后只打印：✅ code-client-define 已完成

【禁止】
- 不改 spec_*.md / hld.md / dd_*.md / 服务端源码 / proto / mah_frame
- 禁止重新设计枚举值——严格按 M-client-define.md 逐行翻译
- 禁止添加框架事件到 {PlayKey}GameEvent
- 禁止私造番型 ID 或番型名称
- 不把设计全文贴进产物
```

## 收尾硬卡（主 Agent 原文贴在 prompt 最后；禁止改写）

```
【收尾硬卡】
- blocked 符号不写假实现：不改 body、不新增字段、不写 false/0/空分支或等待信号。其它符号继续按需求写，不因一个 blocked 停整步，不回 blueprint。
- 只写 client-define 的客户端代码；禁止改服务端 / proto / mah_frame / hld / spec / dd
- 只 Read 路径；禁止全文粘贴设计
- 严格按 M-client-define.md 翻译；禁止私造字段/枚举/事件/协议号
- 无 TBD / ??? 占位
- 完成后只打印 ✅ code-client-define 已完成；禁止另写总结
```