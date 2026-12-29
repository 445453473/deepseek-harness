---
name: 3-code-client-game-data-skill
description: >
  读 M-client-game-data.md，按 publish 模板生成 {PlayKey}GameData.ts。
  用于 land-source 客户端第 3 步。
  触发：客户端 GameData / client-gameData-code。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# code-client-game-data-skill
> 归属规则唯一来源：`../code-skill/references/ownership-matrix.md`。

## 变更集前置（强制）

> 规则唯一来源：`../code-skill/references/change-set-rules.md`；本步只处理 `target` 落在本步文件范围的变更行。

## 0-stage 上下文前置（强制）

1. 从本 skill 的 action plan 切片找本文件服务的 atoms（`symbol_plans.atoms`；不读全量 change set），实现步骤读 `symbol_plans.how_union`。
2. 只读本 skill 的 `land-source/runtime/client_atoms.game-data.md`（已含相关原子的需求/实现/断言/链路，等价于对应 stage 的第 1/3/4/5 段）；需要其他原子时用 `tool-client-stage.py show-atom --atom <ID>`，不读全量 stage。
3. 以 `M-client-*.md` 为代码级权威，以 change set / action plan 为动作权威；stage 与模块文档冲突时以模块文档为准并记缺口。

## 调用

参数从 `run/change.yaml` 的 `game_info` / `project_info` 读取。

## 执行

1. 确认参数；硬阻断：`blueprint/client/M-client-game-data.md`、`M-client-define.md` 不存在则退出。
2. 从 `run/change.yaml` 读取 `game_info.game_id` + `game_info.client_res_id` + `project_profile` + `project_info.client_code_root`（缺失回退 `xc_spce_info.json`）；客户端 bundle = `client_res_id`（ResBundle），落盘路径 = `<client_code_root>/assets/<client_res_id>/script/data/{PlayKey}GameData.ts`。禁止用服务端 `game_id` 当客户端 bundle。
2.0 先跑切片：`py -3 <技能包根>/scripts/client/tool-client-action.py plan --module-dir run/<module> --for-skill game-data --slice-only --brief`，只 Read `land-source/runtime/client_action_plan.game-data.json` 的 `symbol_plans`（禁止读全量 plan）；再跑 `py -3 <技能包根>/scripts/client/tool-client-stage.py atoms --module-dir run/<module> --for-skill game-data`，只读 `land-source/runtime/client_atoms.game-data.md`（禁止读全量 `blueprint/client/stages/*.md`）：`no-change` 跳过不写；`edit` 按 `anchor/how_union/merge_mode` 只改声明插入点，禁止整文件 Write；`create` 才允许新建。文件已存在就按 edit 改内容，不停本步；文件不在就按 `create` 新建；同名方法按 `merge_mode` 合并/改名，不得自行选择。每个符号写前必须跑 `tool-client-action.py prewrite --module-dir <module> --file <file> --symbol <Class.member> --op <action>`。需求或详设要求改这个已有符号时，prewrite 非 0 仍改代码，记入本步报告，不回 blueprint，不停本步。prewrite 只校验本次要写的符号。别的行已经由协议步做完，不回 blueprint。
3. 解析配置（唯一机器可读源，不要手抄输入清单）：
   `py -3 <技能包根>/scripts/client/tool-client-skill-config.py resolve --skill <本 skill 目录> --module-dir run/<module>`，按输出的 `input_files` / `lookup_paths` / `publish` / `outputs` 派 Agent；`PROBLEM` 非空即停。`input_files` 含本步编码规则卡（已按层解析，含 coding / eslint / naming / new-struct），必须 Read；除这些路径外不读知识库。
4. 派 1 个 Agent：填 `references/agents/gamedata-implementer.md` 标准模板（只注入路径；额外注入 `client_res_id` / `client_code_root`，`client_res_id` 取 `game_info.client_res_id`），贴收尾硬卡，派发 `Task`；子 Agent 先 Read `M-client-game-data.md` 全文。View 赋值由 interaction 步骤卡定义，本步不写 FGUI、不读 M-client-interaction.md，也不按赋值新造字段。再 Read bundle.yaml 的 publish；按 publish 模板生成 TypeScript 代码
5. 校验 `{PlayKey}GameData.ts` 存在、非空、无占位；不通过输出 `failed|partial|skipped` + 已改文件 + 未完成项，禁止静默完成。

## 生成内容

| 章节 | 输入源 | 输出 |
|------|------|------|
| 类声明 | §1 | `class {PlayKey}GameData extends BaseMahGameData` |
| 新增字段 | §2 | 本玩法独有字段定义 |
| 重写方法 | §3 | `calcCanTingInfo()`/`calcTingInfo()` 等覆写 |
| 辅助类型 | §4 | 局部 enum/interface（如有） |

## 禁止

- 禁止重复定义 `BaseMahGameData` 已有字段
- 禁止修改父类方法签名
- 你是纯翻译器：字段名从 `M-client-game-data.md` **逐字符复制**，禁止任何修改（即使认为有语法错误也必须原样使用）
- 禁止 TBD / ??? / 待补充 / 待确认（TypeScript 可选属性 `?` 合法）
完成后打印：`code-gameData 已完成`
