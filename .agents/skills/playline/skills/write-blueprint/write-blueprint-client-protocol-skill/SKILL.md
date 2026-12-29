---
name: blueprint-client-protocol-skill
description: >
  协议号注册、SIMPLE_XYID 枚举、消息 ID 映射、proto 文件注册链、gameCmd 目录 Cmd 文件清单，写入 M-client-protocol.md。
  用于 blueprint 客户端第 3 步。
  触发：客户端协议 / client-protocol。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# blueprint-client-protocol-skill
## 0-stage 前置与写后校验（强制）

1. 跑 `py -3 <技能包根>/scripts/client/tool-client-stage.py verify-done --module-dir run/<module> --strict`；非 0 即停，回 `0-blueprint-client-stage-skill`。
2. 跑 `py -3 <技能包根>/scripts/client/tool-client-stage.py verify-filter --module-dir run/<module> --module protocol --strict`；非 0 先回 0-stage `accept` 重新生成。`blueprint/runtime/stages/by_module/protocol.md` 为“本次无新增内容”只表示 stage 没有 protocol 新增行，不能据此写 `> 本次无变更` 或结束本模块。继续执行阶段一，再按 `bundle.yaml` 的 `input_files`（`proto_parse_result.json`）生成完整模块文档。需要回查时用 `py -3 <技能包根>/scripts/client/tool-client-stage.py show-atom --module-dir run/<module> --atom <原卡 ID>` 只读对应原子，不读整份 stage。
3. 按 publish 生成完整协议表（§2/§3.1/§3.2/§4.1/§4.2/§5/§6/§7 覆盖 `proto_parse_result.json` 的全部消息、`event_messages` 与 `client_consumption`）。stage 的 `归属=新增` 行只用于区分新增/修改与沿用，不把基座行写成变更；过滤为空时仍按 JSON 填表，基线已有 Cmd 写「沿用基座」。
4. 为每个业务行分配语义行 ID（`P-{符号}`）；业务表只加 `ID` 列，不写需求覆盖索引/变更索引。
5. 写完跑 `py -3 <技能包根>/scripts/client/tool-client-stage.py module-check --module-dir run/<module> --module protocol --strict`；非 0 只补缺口行。

## 重写展开（强制）

- 只要写“重写/修改”的对象是列表、注册、枚举、番型或字段集合，必须把重写后的具体项逐条列出。
- 例如重写注册清单，必须列出：注册方法、Cmd 类、注册语句、动作（沿用/新增/修改/删除）。
- 不能只写“重写注册清单”一句话。

## 调用

参数从 `run/change.yaml` 的 `game_info` / `project_info` 读取；`project_profile` 是 profile 字段。

## 执行

### 阶段一：脚本解析（消除命名歧义）

1. 确认参数；硬阻断：`contract/hld_*.md` 或 `contract/protocol/` 不存在则停
2. 运行脚本：
   ```
   py -3 <技能包根>/skills/write-blueprint/write-blueprint-client-protocol-skill/scripts/tool-proto-parse.py --module <module>
   ```
   脚本输出 JSON 到 stdout，同时将其保存到 `run/<module>/blueprint/client/proto_parse_result.json`；字段含义取自 proto 行尾注释（`fields[].comment`）
3. 校验 JSON 输出非空、`messages.sc` / `messages.relink` 非空、`PlayKey` 不为空

### 阶段二：Agent 填模板（机械填表，禁止推理）

4. 解析配置（唯一机器可读源，不要手抄输入清单）：
   `py -3 <技能包根>/scripts/client/tool-client-skill-config.py resolve --skill <本 skill 目录> --module-dir run/<module>`，按输出的 `input_files` / `lookup_paths` / `publish` / `outputs` 派 Agent；`PROBLEM` 非空即停。`lookup_paths` 按题检索，路径必须存在，不整份读，不贴正文。
5. 读 `<module>/run/change.yaml`（缺失则 `run/change.yaml`）：`play_mode_id` 存在且不同于 `game_id` 为 overlay。overlay=yes 时 `baseline_code` 取 `project_info.template_client_code`（空或目录不存在则停）。把 `overlay` / `baseline_label` / `game_name` / `baseline_code` / `ResBundle` 注入子 Agent（`ResBundle` 取 `game_info.client_res_id`，客户端资产路径一律 `assets/<ResBundle>`，禁止用 `game_id` 代替），禁止手写玩法名。
6. 跑 `tool-client-scope.py evidence --module-dir run/<module> --doc protocol --strict`；`missing/ambiguous` 非空即停。
7. 派 1 个 Agent：填 `references/agents/protocol-designer.md` 标准模板（注入 JSON 路径 + overlay 四字段 + evidence / baseline_index 路径），贴收尾硬卡，派发 `Task`（protocol-designer）
8. 子 Agent 读 JSON + `blueprint/runtime/stages/by_module/protocol.md` + publish（**不传 proto 文件路径**）；overlay 时先 Read 基线 `script/protocol/`。消息名 / xyid / Cmd 名只取 JSON。基线已有 Cmd 写「沿用基座」，只写取值差。按 publish 落盘
9. 校验 `M-client-protocol.md` 存在、非空、无占位、无 `{SERIES}` 前缀以外的 Cmd 名；Cmd 类名必须为 `{PlayKey}{语义}Cmd`（只用 `play_key` 前缀，语义不得含 `game_key`/协议层玩法 token），文件名必须等于类名 + `.ts`；§3.1 / §3.2 行数与 JSON 的 `event_messages` / `client_consumption` 一致，空数组写 `> 本玩法无`；§4.2 只有一条 Relink Cmd；§7 字段字典覆盖 JSON 全部消息，含义无空值（空值必须出现在缺口行），§2/§3.1/§3.2/§4.1/§4.2/§5/§6/§7 业务表只加 ID 列。 生成物使用全局 `protobuf`；项目需 `dts/protobuf-global.d.ts` type shim；设计不为生成物新建运行时 import 行。

完成后打印：`✅ protocol 已完成`。字段与清单以 `bundle.yaml` 为准。
