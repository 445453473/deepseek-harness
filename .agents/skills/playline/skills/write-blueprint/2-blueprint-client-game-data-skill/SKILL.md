---
name: blueprint-client-game-data-skill
description: >
  从 hld + proto + fw-data-model 提取 {PlayKey}GameData.ts 所需全部玩法数据模型（字段、重写方法、辅助类型），写入 M-client-game-data.md。
  用于 blueprint 客户端第 2 步。
  触发：客户端 GameData / client-gameData。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# blueprint-client-game-data-skill
## 0-stage 前置与写后校验（强制）

1. 跑 `py -3 <技能包根>/scripts/client/tool-client-stage.py verify-done --module-dir run/<module> --strict`；非 0 即停，回 `0-blueprint-client-stage-skill`。
2. 跑 `py -3 <技能包根>/scripts/client/tool-client-stage.py verify-filter --module-dir run/<module> --module game-data --strict`；非 0 先回 0-stage `accept` 重新生成。Read `blueprint/runtime/stages/by_module/game-data.md`；产物为“本次无新增内容”时写 `> 本次无变更` 并结束本模块；否则只按产物中的原子与 `归属=新增` 行写本模块文档。需要回查时用 `py -3 <技能包根>/scripts/client/tool-client-stage.py show-atom --module-dir run/<module> --atom <原卡 ID>` 只读对应原子（含转写后的「客户端交互」全文），不读整份 stage。行为只写落点，不摘要文案。
3. 只把 `归属=新增` 的链路行写进本模块文档；`归属=基座` 的沿用行不写。若本模块没有新增行，写一行 `> 本次无变更`，不要保留基线表。§2 字段、§3 的 getter 与私有方法、§4 辅助类型、既有接口上的新字段，必须已经是过滤产物里的 `归属=新增` 行。没有的回 0-stage 补链路和契约，禁止只写进 `M-client-game-data.md`。
4. 为每个业务行分配语义行 ID（`G-{符号}`）；业务表只加 `ID` 列，不写需求覆盖索引/变更索引。
5. 写完跑 `py -3 <技能包根>/scripts/client/tool-client-stage.py module-check --module-dir run/<module> --module game-data --strict`；非 0 只补缺口行。

## 重写展开（强制）

- 只要写“重写/修改”的对象是列表、注册、枚举、番型或字段集合，必须把重写后的具体项逐条列出。
- 例如重写注册清单，必须列出：注册方法、Cmd 类、注册语句、动作（沿用/新增/修改/删除）。
- 不能只写“重写注册清单”一句话。

## 调用

参数从 `run/change.yaml` 的 `game_info` / `project_info` 读取；`project_profile` 是 profile 字段。

## 执行

1. 确认参数；硬阻断：`contract/hld_*.md` 或 `contract/protocol/` 不存在则停
2. 解析配置（唯一机器可读源，不要手抄输入清单）：
   `py -3 <技能包根>/scripts/client/tool-client-skill-config.py resolve --skill <本 skill 目录> --module-dir run/<module>`，按输出的 `input_files` / `lookup_paths` / `publish` / `outputs` 派 Agent；`PROBLEM` 非空即停。`lookup_paths` 按题检索，路径必须存在，不整份读，不贴正文。
3. 读 `<module>/run/change.yaml`（缺失则 `run/change.yaml`）：`play_mode_id` 存在且不同于 `game_id` 为 overlay。overlay=yes 时 `baseline_code` 取 `project_info.template_client_code`（空或目录不存在则停）。把 `overlay` / `baseline_label` / `game_name` / `baseline_code` / `ResBundle` 注入子 Agent（`ResBundle` 取 `game_info.client_res_id`，客户端资产路径一律 `assets/<ResBundle>`，禁止用 `game_id` 代替），禁止手写玩法名。
3.1 跑 `tool-client-scope.py evidence --module-dir run/<module> --doc game-data --strict`；`missing/ambiguous` 非空即停。
4. 派 1 个 Agent：填 `references/agents/gamedata-designer.md` 标准模板（注入路径 + overlay 四字段 + evidence / baseline_index 路径），贴收尾硬卡，派发 `Task`（gamedata-designer）；子 Agent 再 Read 本条 `input_files` + yaml 的 publish；overlay 时先 Read 基线 `script/data/{PlayKey}GameData.ts`；按 publish 落盘
5. 校验 `M-client-game-data.md` 存在、非空、无占位，§1–§4 业务表只加 ID 列。

完成后打印：`✅ gameData 已完成`。字段与清单以 `bundle.yaml` 为准。
