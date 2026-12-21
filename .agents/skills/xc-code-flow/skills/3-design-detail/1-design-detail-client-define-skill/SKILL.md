---
name: design-detail-client-define-skill
description: >
  从 hld + 1-spec stages 提取 {PlayKey}GameDefine.ts 所需全部业务枚举、常量、番型映射、事件定义，写入 M-client-define.md。
  用于 design-detail 客户端第 1 步。
  触发：客户端定义 / client-define。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# design-detail-client-define-skill
## 0-stage 前置与写后校验（强制）

1. 跑 `py -3 <技能包根>/xc/tools/client/tool-client-stage.py verify-done --module-dir xtemp/<module> --strict`。
2. 退出码非 0 即停，回 flow 的 `0-design-detail-client-stage-skill`。禁止在本步内嵌执行 0-stage，禁止手改 `.stage-done`。
3. 跑 `py -3 <技能包根>/xc/tools/client/tool-client-stage.py verify-filter --module-dir xtemp/<module> --module define --strict`；非 0 先回 0-stage `accept` 重新生成。Read `3-design/runtime/stages/by_module/define.md`；产物为“本次无新增内容”时写 `> 本次无变更` 并结束本模块；否则只按产物中的原子与 `归属=新增` 行写本模块文档。需要回查时用 `py -3 <技能包根>/xc/tools/client/tool-client-stage.py show-atom --module-dir xtemp/<module> --atom <原卡 ID>` 只读对应原子，不读整份 stage。
4. 只把 `归属=新增` 的链路行写进本模块文档；`归属=基座` 的沿用行不写。若本模块没有新增行，写一行 `> 本次无变更`，不要保留基线表。
5. 为每个业务行分配语义行 ID（`D-{符号}`）；业务表只加 `ID` 列，不写需求覆盖索引/变更索引。
6. 写完跑 `py -3 <技能包根>/xc/tools/client/tool-client-stage.py module-check --module-dir xtemp/<module> --module define --strict`；非 0 只补缺口行。

## 重写展开（强制）

- 只要写“重写/修改”的对象是列表、注册、枚举、番型或字段集合，必须把重写后的具体项逐条列出。
- 例如重写注册清单，必须列出：注册方法、Cmd 类、注册语句、动作（沿用/新增/修改/删除）。
- 不能只写“重写注册清单”一句话。

## 调用

参数从 `xtemp/change.yaml` 的 `game_info` / `project_info` 读取；`project_profile` 是 profile 字段。

## 执行

1. 确认参数；硬阻断：`2-arch/hld_*.md` 不存在则停
1.1 **基线索引前置**：若 `3-design/runtime/client_baseline_index.json` 不存在，先跑
   `py -3 <技能包根>/xc/tools/client/tool-client-scope.py scan --module-dir xtemp/<module>`。
   `scan` 只读工作区文件，禁止调用 git。符号归属只认这份索引，不查知识库。
2. 解析配置（唯一机器可读源，不要手抄输入清单）：
   `py -3 <技能包根>/xc/tools/client/tool-client-skill-config.py resolve --skill <本 skill 目录> --module-dir xtemp/<module>`，按输出的 `input_files` / `lookup_paths` / `publish` / `outputs` 派 Agent；`PROBLEM` 非空即停。`lookup_paths` 按题检索，路径必须存在，不整份读，不贴正文。
3. 读 `<module>/change.yaml`（缺失则 `xtemp/change.yaml`）：`play_mode_id` 存在且不同于 `game_id` 为 overlay。overlay=yes 时 `baseline_code` 取 `project_info.template_client_code`（空或目录不存在则停）。把 `overlay` / `baseline_label` / `game_name` / `baseline_code` / `ResBundle` 注入子 Agent（`ResBundle` 取 `game_info.client_res_id`，客户端资产路径一律 `assets/<ResBundle>`，禁止用 `game_id` 代替），禁止手写玩法名。
3.1 跑 `tool-client-scope.py evidence --module-dir xtemp/<module> --doc define --strict`；`missing/ambiguous` 非空即停。
4. 派 1 个 Agent：填 `references/agents/define-designer.md` 标准模板（注入路径 + overlay 四字段 + evidence / baseline_index 路径），贴收尾硬卡，派发 `Task`（define-designer）；子 Agent 再 Read 本条 `input_files` + yaml 的 publish；overlay 时先 Read 基线 `script/config/{PlayKey}GameDefine.ts`；按 publish 落盘
5. 校验 `M-client-define.md` 存在、非空、无占位，§1–§5 业务表只加 ID 列。

完成后打印：`✅ define 已完成`。字段与清单以 `bundle.yaml` 为准。
