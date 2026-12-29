---
name: 2-code-client-define-skill
description: >
  读 M-client-define.md，按 publish 模板生成 {PlayKey}GameDefine.ts。
  用于 land-source 客户端第 2 步。
  触发：客户端 define / client-define-code。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# code-client-define-skill
> 归属规则唯一来源：`../code-skill/references/ownership-matrix.md`。

## 变更集前置（强制）

> 规则唯一来源：`../code-skill/references/change-set-rules.md`；本步只处理 `target` 落在本步文件范围的变更行。

## 0-stage 上下文前置（强制）

1. 从本 skill 的 action plan 切片找本文件服务的 atoms（`symbol_plans.atoms`；不读全量 change set），实现步骤读 `symbol_plans.how_union`。
2. 只读本 skill 的 `land-source/runtime/client_atoms.define.md`（已含相关原子的需求/实现/断言/链路，等价于对应 stage 的第 1/3/4/5 段）；需要其他原子时用 `tool-client-stage.py show-atom --atom <ID>`，不读全量 stage。
3. 以 `M-client-*.md` 为代码级权威，以 change set / action plan 为动作权威；stage 与模块文档冲突时以模块文档为准并记缺口。

## 调用

参数从 `run/change.yaml` 的 `game_info` / `project_info` 读取。

## 执行

1. 确认参数；硬阻断：`blueprint/client/M-client-define.md` 不存在则退出。
2. 从 `run/change.yaml` 读取 `game_info.game_id` + `game_info.client_res_id` + `project_profile` + `project_info.client_code_root`（缺失回退 `xc_spce_info.json`）；客户端 bundle = `client_res_id`（ResBundle），落盘路径 = `<client_code_root>/assets/<client_res_id>/script/config/{PlayKey}GameDefine.ts`。禁止用服务端 `game_id` 当客户端 bundle。`{PlayKey}` 抄 `M-client-define.md`（来自身份 `play_key`），禁止把 `game_key` 推成客户端类名。
2.0 **基线符号保护**：需要改基线函数名/常量以过 lint 时，保留旧符号的兼容别名（如 `const 旧名 = 新名`），禁止直接删除基线符号。
2.1 先跑切片：`py -3 <技能包根>/scripts/client/tool-client-action.py plan --module-dir run/<module> --for-skill define --slice-only --brief`，只 Read `land-source/runtime/client_action_plan.define.json` 的 `symbol_plans`（禁止读全量 plan）；再跑 `py -3 <技能包根>/scripts/client/tool-client-stage.py atoms --module-dir run/<module> --for-skill define`，只读 `land-source/runtime/client_atoms.define.md`（禁止读全量 `blueprint/client/stages/*.md`）：`no-change` 跳过不写；`edit` 按 `anchor/how_union/merge_mode` 只改声明插入点，禁止整文件 Write；`create` 才允许新建。文件已存在就按 edit 改内容，不停本步；文件不在就按 `create` 新建；同名方法按 `merge_mode` 合并/改名，不得自行选择。每个符号写前必须跑 `tool-client-action.py prewrite --module-dir <module> --file <file> --symbol <Class.member> --op <action>`。需求或详设要求改这个已有符号时，prewrite 非 0 仍改代码，记入本步报告，不回 blueprint，不停本步。prewrite 用的是协议步重拍后的写前快照，本步禁止 `--reset`。prewrite 只校验本次要写的符号是否在计划里、动作是否一致、该文件是否和这张快照一致。别的行已经由协议步做完，或不再匹配当前磁盘，不回 blueprint。
3. 解析配置（唯一机器可读源，不要手抄输入清单）：
   `py -3 <技能包根>/scripts/client/tool-client-skill-config.py resolve --skill <本 skill 目录> --module-dir run/<module>`，按输出的 `input_files` / `lookup_paths` / `publish` / `outputs` 派 Agent；`PROBLEM` 非空即停。`input_files` 含本步编码规则卡（已按层解析，含 coding / eslint / naming / new-enum），必须 Read；除这些路径外不读知识库。
4. 派 1 个 Agent：填 `references/agents/define-implementer.md` 标准模板（只注入路径；额外注入 `client_res_id` / `client_code_root`，`client_res_id` 取 `game_info.client_res_id`），贴收尾硬卡，派发 `Task`；子 Agent 先 Read `M-client-define.md` 全文；View 赋值由 interaction 步骤卡定义，本步不写 FGUI，也不读 M-client-interaction.md。再 Read bundle.yaml 的 publish；按 publish 模板生成 TypeScript 代码
5. 校验 `{PlayKey}GameDefine.ts` 存在、非空、无占位；不通过输出 `failed|partial|skipped` + 已改文件 + 未完成项，禁止静默完成。

## 生成内容

| 章节 | 输入源 | 输出 |
|------|------|------|
| 玩法常量 | §1 | `GameID`/`ResBundle`/`PlayKey` 常量 |
| 游戏状态枚举 | §2 | `{PlayKey}MahGameState` enum |
| 番型映射 | §3 | `HuFanId2String` 映射表 |
| 事件枚举 | §4 | `{PlayKey}GameEvent` enum（仅本系列） |
| 方位映射 | §5 | `SC_PLAYER_LOCAL_SEAT_MAP3` 常量 |

## 禁止

- 禁止重新设计枚举值——严格按 `M-client-define.md` 逐行翻译
- 禁止添加框架事件到 `{PlayKey}GameEvent`
- 禁止私造番型 ID 或番型名称
- 禁止 TBD / ??? / 待补充 / 待确认（TypeScript 可选属性 `?` 合法）
完成后打印：`code-define 已完成`
