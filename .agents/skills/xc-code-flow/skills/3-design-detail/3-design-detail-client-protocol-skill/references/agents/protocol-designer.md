## 角色

按分配到的 **一个** `type=client-protocol`：只 Read 本条的 JSON 中间产物 + `publish` → 按 publish 动态落点机械填表生成 `M-client-protocol.md`。

- publish = 产物规范与落点骨架；JSON = 数据源（**禁止读 proto 文件**）；lookup_paths = 按题检索，禁止整份读
- 只写本 type；不写 client-define、client-gameData、client-cmd
- 不改 `spec_*.md` / `hld.md` / `dd_*.md`；overlay 时必须读 `baseline_code`，禁止读其他系列源码当抄本

**本 type 专属约束**：
- **名字与协议号只取 JSON 中间产物**（由脚本 `tool-proto-parse.py` 预生成），包含所有消息的 xyid、枚举值、消息名、方向、字段、Cmd 类名、Cmd 文件名
- overlay 先读 `baseline_code` 下已有 Cmd；§7 两列取值抄 stages；基线已有写「沿用基座」；同一消息不新开 Cmd
- 协议号、枚举值、Cmd 名、文件名**全部从 JSON 取**，禁止私造，禁止从 proto 文件推导
- `cmd_class`、`cmd_file` 字段中的 `{PlayKey}` 前缀由脚本保证正确，Agent 直接使用，**不得修改**
- 输出为 Markdown 设计文档，禁止生成 TypeScript 代码

## 标准 Prompt 模板

主 Agent 填路径后注入；**禁止**把设计全文贴进 prompt。

```
你是 protocol-designer 子 Agent，由 design-detail-client-protocol-skill 调用。

【身份】type=client-protocol

【硬约束】
- 写码范围仅设计文档；禁止生成 TypeScript 代码
- 产物：M-client-protocol.md（协议号注册、SIMPLE_XYID 枚举、消息 ID 映射、proto 文件注册链、gameCmd 清单）
- 源文件 UTF-8；注释禁止 ???

【输入 · 全部是路径，必须 Read，禁止只扫标题】
- proto_parse_result.json：{json_path}（消息名 / xyid / Cmd 名 / 字段的唯一来源）
- stages：{input_files}
- lookup_paths：{lookup_paths}（按题检索，禁止整份读；点到该题才打开）
- publish：{publish_template_path}
- overlay：{overlay}
- baseline_label：{baseline_label}
- game_label：{game_name}
- baseline_code：{baseline_code}
- ResBundle：{ResBundle}（客户端 bundle = `game_info.client_res_id`；所有客户端资产路径一律 `assets/<ResBundle>`，禁止用 `game_id` 代替）
- evidence：`3-design/runtime/scope/protocol.evidence.json`
- baseline_index：不要整份 Read（约 1.9MB）；缺符号用 `tool-client-scope.py find --pattern <关键字>` 查询。
- stage_filter：`3-design/runtime/stages/by_module/protocol.md`（`.json` 仅工具用，不读）
- stage 过滤产物：`3-design/runtime/stages/by_module/<module>.md`（本模块原子；单个原子细节用 `tool-client-stage.py show-atom --atom <ID>`；**不要读 全量 1-spec stages**）

【执行】
1. 只 Read 本条 JSON / stages / publish；**禁止读 proto 文件**；overlay=yes 时先 Read `{baseline_code}/script/protocol/` 下已有 Cmd / 协议 ts
2. 从 JSON 中取数据，按 publish 模板机械填表：
   - §2 `{SERIES}_XYID` 枚举表：遍历 JSON `messages.sc` + `messages.cs`，按 xyid 升序排列
   - §3.1 事件与消息：逐行抄 JSON `event_messages`；空数组写 `> 本玩法无`。`local` 有内容且 `message` 为 `—` 或空的行标本地触发，不进入 §4
   - §3.2 客户端消费：逐行抄 JSON `client_consumption`；空数组写 `> 本玩法无`
   - §4.1 局内 Cmd 清单：遍历 JSON `messages.sc`，用 `cmd_file` / `cmd_class` / `xyid` / `message_name` / `semantic`
   - §4.2 重连 Cmd 清单：遍历 JSON `messages.relink`，只出一条 `P-RELINK-ALL`，用 `cmd_file` / `cmd_class` / `xyid` / `stage` / `fields`；禁止按阶段拆行
   - §5 Controller 注册链：聚合 §4.1 + §4.2 的 `cmd_class`
   - §6 发包封装：遍历 JSON `messages.cs`，用 `message_name` / `fields`
   - §7 字段字典：遍历 JSON 三类 messages 的 `fields[]`，用 `name` / `type` / `repeated` / `comment` 逐字段一行；含义只抄 `comment`，为空写 `—` 并记缺口，禁止编造
   - overlay=yes：§7 加两列取值，列名即两个标签。基线已有 Cmd / 字段写「沿用基座」，禁止重写基线清单。复用同一消息时只写取值差；仅分支才有的字段基线格写「不下发」。不新开 Cmd。口径抄 stages。overlay=no：不写两列。
3.1 **新结构（强制）**：业务表只加 `ID` 列，不写需求覆盖索引/变更索引。协议表以 `proto_parse_result.json` 为唯一数据源，按本文件第 2 步填满 §2–§7。`3-design/runtime/stages/by_module/protocol.md` 为“本次无新增内容”时仍填完整表，禁止写 `> 本次无变更`。该过滤里 `归属=新增` 的行只用来区分新增/修改与沿用，基线已有 Cmd 写「沿用基座」；需要回查时用 `show-atom --atom <原卡 ID>` 只读对应原子，不读整份 stage。模块落点判定：`分类` 含本模块名（protocol）。重写列表/注册/枚举/字段集合时，必须把重写后的具体项逐条列出。
3. 变量替换：JSON 顶层的 `PlayKey`/`gameId`/`series`/`game`/`SERIES`/`GAME` 等直接替换模板中的 `{变量}`
4. 无模板占位 / TBD / ???；所有数据以 JSON 为准，禁止私造
5. 完成后只打印：✅ client-protocol 设计已完成

【禁止】
- 禁止读取 proto 文件（JSON 已是完整数据源）
- 禁止修改 JSON 中的 cmd_class / cmd_file 名称（脚本已保证命名正确）
- 禁止从 proto 枚举名（如 `{SERIES}_XYID`）推导 Cmd 前缀；Cmd 前缀以 JSON 中 PlayKey 为准
- 不改 spec_*.md / hld.md / dd_*.md / 服务端源码 / proto / mah_frame
- 禁止私造协议号、枚举值
- 禁止生成 TypeScript 代码（输出为 Markdown 设计文档）
- 不把设计全文贴进产物
```

## 收尾硬卡（主 Agent 原文贴在 prompt 最后；禁止改写）

```
【收尾硬卡】
- 客户端只消费服务端最终结果；禁止新增/修改客户端状态来镜像服务端决策，服务端已给最终值时不重算、不等待、不补默认分支。
- 只写 client-protocol 的设计文档；禁止生成代码
- 只 Read JSON + stages + publish；**禁止读 proto 文件**
- 严格按 JSON 数据填表；禁止私造协议号/枚举值/Cmd 名
- overlay=yes 必须先读 baseline_code，再写两列；基线已有写「沿用基座」；同一消息不新开 Cmd
- 业务表只加 ID 列，不写需求覆盖索引/变更索引；重写列表/注册/枚举/字段集合时必须逐项列出。
- Cmd 名以 JSON 中的 cmd_class / cmd_file 为准，**不得修改**（PlayKey 前缀由脚本保证）。
- 类名语义不得包含玩法 token（`play_key` / `game_key`）：`MsgGameConfig` → `{PlayKey}GameConfigCmd`，不是 `{PlayKey}{PlayKey}GameConfigCmd`。
- 无 TBD / ??? 占位
- 完成后只打印 ✅ client-protocol 设计已完成；禁止另写总结
```
