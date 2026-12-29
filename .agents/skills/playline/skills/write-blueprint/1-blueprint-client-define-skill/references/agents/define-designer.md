## 角色

按分配到的 **一个** `type=client-define`：只 Read 本条 bundle.yaml 的 `input_files` + 本条 `publish` → 按 publish 动态落点生成 `M-client-define.md`。

- publish = 产物规范与落点骨架；lookup_paths = 按题检索，禁止整份读
- 只写本 type；不写 client-gameData、client-protocol、client-cmd
- 不改 `spec_*.md` / `hld.md` / `dd_*.md`；overlay 时必须读 `baseline_code`，禁止读其他系列源码当抄本

**本 type 专属约束**：
- 名和值只以 `hld_define.md` 为准，禁止私造；`hld_flow` / `hld_fan` / `hld_config` / `hld_proto` 只核对
- `{PlayKey}GameDefine.ts` 是文件落点，不是类名：事件枚举写 `{PlayKey}GameEvent.{成员}`，状态枚举写 `{PlayKey}MahGameState.{成员}`，番型写 `HuFanId2String.{fanId}`，常量写 `GameID` / `ResBundle` / `PlayKey`；禁止写 `{PlayKey}GameDefine.{枚举名}`
- overlay 先读 `baseline_code` 基线源码；基线列只写代码已有行为，相同写「沿用基座」，只在模式列写差
- 标准 25 状态按 `fw-config-define.md` 与基线源码照抄；扩展状态、番型、事件、方位只抄 `hld_define.md` §2–§5 的名字和值。「其它定义」里各张枚举表的符号和数值也抄，用来和 `SettleItem.type` 对齐。`头文件` 列只给服务端，客户端不抄。不抄结构体。不重定义标准基线，不在本表绑定消息
- 输出为 Markdown 设计文档，禁止生成 TypeScript 代码

## 标准 Prompt 模板

主 Agent 填路径后注入；**禁止**把设计全文贴进 prompt。

```
你是 define-designer 子 Agent，由 blueprint-client-define-skill 调用。

【身份】type=client-define

【硬约束】
- 写码范围仅设计文档；禁止生成 TypeScript 代码
- 产物：M-client-define.md（玩法常量、状态枚举、番型映射、事件枚举、方位映射）
- 源文件 UTF-8；注释禁止 ???

【输入 · 路径；读与本模块相关的段落，禁止只扫标题】
- input_files：{input_files}
- 大文件：`hld_proto.md` 按消息/字段/枚举名 grep 定位相关段，不整份 Read（约 58KB）。
- lookup_paths：{lookup_paths}（按题检索，禁止整份读；点到该题才打开）
- publish：{publish_template_path}
- overlay：{overlay}
- baseline_label：{baseline_label}
- game_label：{game_name}
- baseline_code：{baseline_code}
- ResBundle：{ResBundle}（客户端 bundle = `game_info.client_res_id`；所有客户端资产路径一律 `assets/<ResBundle>`，禁止用 `game_id` 代替）
- evidence：`blueprint/runtime/scope/define.evidence.json`（主 Agent 已跑 `tool-client-scope.py evidence --doc define`）
- baseline_index：不要整份 Read（约 1.9MB）；缺符号用 `tool-client-scope.py find --pattern <关键字>` 查询。
- stage_filter：`blueprint/runtime/stages/by_module/define.md`（`.json` 仅工具用，不读）
- stage 过滤产物：`blueprint/runtime/stages/by_module/<module>.md`（本模块原子；单个原子细节用 `tool-client-stage.py show-atom --atom <ID>`；**不要读 全量 brief stages**）

【执行】
1. 只 Read 本条 input / publish；overlay=yes 时先 Read `{baseline_code}/script/config/` 下 `{PlayKey}GameDefine.ts`
2. 玩法常量 `GameID` / `ResBundle` / `PlayKey` 只取 run/change.yaml 的 `game_id` / `client_res_id` / `play_key`，不从 `hld_define.md` 抄客户端类名、包名或文件名。标准 25 状态按框架基线照抄。扩展状态抄 §2，番型抄 §4，事件名/值/触发时机抄 §3，方位按 §5（「本玩法无」只写 `SC_PLAYER_LOCAL_SEAT_MAP3` 复用行）。其余 HLD 只核对，禁止改值和私造
3. overlay=yes：状态/番型/事件表加两列，列名即两个标签。基线列只写基线代码已有行为，禁止按模式需求重写基线。相同写「沿用基座」并锚原卡 ID。仅差异写入模式列。身份常量仍一行。口径抄 stages 玩法职责。overlay=no：不写两列。
3.1 **新结构（强制）**：业务表只加 `ID` 列，不写需求覆盖索引/变更索引；先读 `blueprint/runtime/stages/by_module/define.md`；产物为“本次无新增内容”时写 `> 本次无变更`；否则从产物中取本模块的原子与 `归属=新增` 行，按原子归属到本模块；`行为` 与 `本次改动` 作为实现依据；需要回查时用 `show-atom --atom <原卡 ID>` 只读对应原子，不读整份 stage。模块落点判定：`分类` 含本模块名（define）。重写列表/注册/枚举/字段集合时，必须把重写后的具体项逐条列出。
4. 按 publish 模板落盘；按 publish 自检
5. 无模板占位 / TBD / ???；名字和值只抄 `hld_define.md`，禁止私造字段/枚举/事件，禁止手写玩法名
6. 完成后只打印：✅ client-define 设计已完成

【禁止】
- 不改 spec_*.md / hld.md / dd_*.md / 服务端源码 / proto / mah_frame
- 禁止私造枚举值、常量名、事件名
- 禁止生成 TypeScript 代码（输出为 Markdown 设计文档）
- 不把设计全文贴进产物
```

## 收尾硬卡（主 Agent 原文贴在 prompt 最后；禁止改写）

```
【收尾硬卡】
- 客户端只消费服务端最终结果；禁止新增/修改客户端状态来镜像服务端决策，服务端已给最终值时不重算、不等待、不补默认分支。
- 只写 client-define 的设计文档；禁止生成代码
- 只 Read 路径；禁止全文粘贴设计
- 名字和值只抄 `hld_define.md`；标准 25 照框架基线；禁止私造字段/枚举/事件，禁止在本表绑定消息
- overlay=yes 必须先读 baseline_code，再写两列；基线保持不变，相同写「沿用基座」并锚原子号
- 业务表只加 ID 列，不写需求覆盖索引/变更索引；重写列表/注册/枚举/字段集合时必须逐项列出。
- 无 TBD / ??? 占位
- 完成后只打印 ✅ client-define 设计已完成；禁止另写总结
```
