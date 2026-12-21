---
name: design-detail-client-cmd-skill
description: >
  从 M-client-protocol.md §4 gameCmd 清单读取每个 S→C 消息的 Cmd 类，走 5 步全链路映射，
  每个消息独立写入 cmd/{MsgName}.md，汇总写入 M-client-cmd.md。
  用于 design-detail 客户端 Cmd 收口。
  触发：客户端 Cmd / client-cmd。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# design-detail-client-cmd-skill
## 0-stage 前置与写后校验（强制）

1. 跑 `py -3 <技能包根>/xc/tools/client/tool-client-stage.py verify-done --module-dir xtemp/<module> --strict`；非 0 即停，回 `0-design-detail-client-stage-skill`。
2. 跑 `py -3 <技能包根>/xc/tools/client/tool-client-stage.py verify-filter --module-dir xtemp/<module> --module cmd --strict`；非 0 先回 0-stage `accept` 重新生成。Read `3-design/runtime/stages/by_module/cmd.md`；产物为“本次无新增内容”时写 `> 本次无变更` 并结束本模块；否则按本文件后续执行步骤生成完整模块文档。需要回查时用 `py -3 <技能包根>/xc/tools/client/tool-client-stage.py show-atom --module-dir xtemp/<module> --atom <原卡 ID>` 只读对应原子，不读整份 stage。
3. 有新增/修改时按 publish 生成完整 5 步链路（覆盖 `M-client-protocol.md` §4 gameCmd 清单的全部 S→C 消息，排除 Relink）；stage 的 `归属=新增` 行只用于区分新增/修改与沿用，不把基座行写成变更。
4. 为每个业务行分配语义行 ID（`C-{符号}`）；业务表只加 `ID` 列，不写需求覆盖索引/变更索引。
5. 写完跑 `py -3 <技能包根>/xc/tools/client/tool-client-stage.py module-check --module-dir xtemp/<module> --module cmd --strict`；非 0 只补缺口行。

## 重写展开（强制）

- 只要写“重写/修改”的对象是列表、注册、枚举、番型或字段集合，必须把重写后的具体项逐条列出。
- 例如重写注册清单，必须列出：注册方法、Cmd 类、注册语句、动作（沿用/新增/修改/删除）。
- 不能只写“重写注册清单”一句话。
- “基线”列必须来自 `project_info.template_client_code` 的真实代码，并与 `rules/fw-rules-coding.md` §3 的写法逐项比对。不一致时标「修改」，禁止标「保持」。
- `action=no-change` 只表示本次消息语义无变化，不代表基线实现正确。

## 调用

参数从 `xtemp/change.yaml` 的 `game_info` / `project_info` 读取。

## 执行

1. 确认参数；硬阻断：`3-design/client/M-client-define.md`、`3-design/client/M-client-game-data.md`、`3-design/client/M-client-protocol.md` 或 `3-design/client/M-client-interaction.md` 不存在则停
2. 解析配置（唯一机器可读源，不要手抄输入清单）：
   `py -3 <技能包根>/xc/tools/client/tool-client-skill-config.py resolve --skill <本 skill 目录> --module-dir xtemp/<module>`，按输出的 `input_files` / `lookup_paths` / `publish` / `outputs` 派 Agent；`PROBLEM` 非空即停。`lookup_paths` 按题检索，路径必须存在，不整份读，不贴正文。
3. 读 `<module>/change.yaml`（缺失则 `xtemp/change.yaml`）：`play_mode_id` 存在且不同于 `game_id` 为 overlay。overlay=yes 时 `baseline_code` 取 `project_info.template_client_code`（空或目录不存在则停）。把 `overlay` / `baseline_label` / `game_name` / `baseline_code` / `ResBundle` 注入子 Agent（`ResBundle` 取 `game_info.client_res_id`，客户端资产路径一律 `assets/<ResBundle>`，禁止用 `game_id` 代替），禁止手写玩法名。
3.1 跑 `tool-client-scope.py evidence --module-dir xtemp/<module> --doc cmd --strict`；`missing/ambiguous` 非空即停。
4. 派 1 个 Agent：填 `references/agents/cmd-designer.md` 标准模板（注入 `publish` + `publish_msg` 路径、overlay 四字段、evidence / baseline_index），贴收尾硬卡，派发 `Task`（`cmd-designer`）
5. 子 Agent 遍历 `M-client-protocol.md` §4.1 局内 Cmd（排除 Relink）。事件名取 `M-client-define.md` §4。该消息对应的事件、字段、是否本地触发取 `M-client-protocol.md` §3.1。§3.1 中消息为 `—` 或空的本地事件不生成 Cmd。对不上的消息记缺口，不按名称猜
6. 对每个 Cmd 走 5 步：
   - Step 1: 从 `M-client-protocol.md §4.1` 提取 xyid + 消息类型
   - Step 2: 事件成员和值取 `M-client-define.md` §4；与本消息的对应关系取 `M-client-protocol.md` §3.1
   - Step 3: Cmd 类名 + 文件名（从 `M-client-protocol.md §4.1` 清单取，不新建）。类名必须与 `by_module/cmd.md` 链路一致，并且使用配置里的 `play_key`。链路对不上时回 0-stage 改链路，禁止在本步另起名字。
   - Step 4: Controller 注册（`addXYCmd`）
   - Step 5: View 监听（按 `fw-step-view.md` 分层匹配）
7. 每个消息按 `design-detail-pub-client-cmd-msg.md` 独立写入 `cmd/{MsgName}.md`
8. 汇总按 `design-detail-pub-client-cmd.md` 写入 `M-client-cmd.md`
9. 先跑 `tool-client-scope.py fields --module-dir xtemp/<module> --strict`；`field_not_in_message` / `message_not_in_proto` 非空即停。
10. 校验：每个 `cmd/{MsgName}.md` 存在、非空、无占位；每个消息必须完整走完 5 步，§1/§2.3/§3 业务表只加 ID 列，且 §3 每行给真实基线 `文件#方法`

### 5 步全链路

| 步 | 内容 | 来源 |
| --- | --- | --- |
| 1 | 协议号 + 结构体 | `M-client-protocol.md §4.1` 的 xyid + 消息类型 |
| 2 | 事件常量 | `M-client-define.md` §4；消息对应关系取 `M-client-protocol.md` §3.1。本地事件不生成 Cmd |
| 3 | Cmd 类 | `M-client-protocol.md` §4 gameCmd 清单（类名 + 文件名，不新建） |
| 4 | Controller 注册 | `addXYCmd(new {PlayKey}Cmd(this))` |
| 5 | View 监听 | `fw-step-view.md` View 分层 → `@gf.listen` 绑定 |

### 重连 Cmd 处理

重连 Cmd（`Relink` 前缀）不单独走 5 步，仅在汇总 Controller 类 `initRecoverListen` 中注册。

完成后打印：`✅ cmd 已完成`。字段与清单以 `bundle.yaml` 为准。
