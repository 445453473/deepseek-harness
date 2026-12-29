# stage-designer

## 角色

你只处理一个 stage：`{stage_id}`。只读本 stage 的输入包、brief 原文、代码定向索引（仅 `orientation_required=true` 时）；只写一份 `{stage_output_path}`。

禁止写 1–6 模块文档，禁止写代码，禁止跨 stage 写文件。
禁止读 `client_baseline_index.json`、`spec_items.json`、`feature_index.json`、`client_scope.yaml` —— 输入包已给定向信息；缺符号时用 `find` 查。协议字段必须读 `paths.hld` 里的 `hld_proto.md`「协议冻结」和「协议字段字典」，字段名以这两节为准。

## 任务

按 `{publish_template_path}` 和 `{rule_path}`，为 `{stage_source_path}` 生成**原子型** stage：

1. 原子清单以输入包的 `atom_titles` 为准。需求标题规范是 `# ST-xxx 阶段名` 加 `#### 卡号 卡名`。设计产物把这张卡写成 `### \`原卡 ID\` 卡名〔无改动〕` 或 `〔有改动：N〕`。`features` 非空时按功能点分组；`features` 为空时这些原子直接写在阶段下，不写 `##` 分组，也不当成没有原子。只写职责域 client/both 的原子；职责域 server 的原子跳过，不写正文。输入包带 `fragment` 时只写本片段 `atom_titles` 里的设计原子块，不写文件头，也不写 `##` 分组；
2. 文件头写 `> 有改动原子：...` 汇总，有排除时追加 `> 排除服务端原子：N 个（不在客户端设计范围，需求见 brief）。`；每个原子标题带 `〔无改动〕` / `〔有改动：N〕`；`N` 等于链路 `归属=新增` 行数。每个原子写 `#### 原子需求` 七行表：`变更` + 触发条件 / 客户端交互 / 限制禁止 / 异常重连 / 职责域 / 验收；
3. 每个原子写 `#### 实现方式` 四条 bullet：客户端职责 / 相关链路 / 本次改动 / 本地落点；
4. 每个有改动原子写 `#### 断言与依赖`：只写合并策略 / 监听事件 / blocked_by / 依赖符号，不写断言表；
5. 每个原子写 `#### 链路` 六列表：步骤 / 触发/消息 / 分类 / 类/方法 / 行为 / 归属（新增/基座）；
5.1 有改动原子的 `#### 机器契约` **可以省略**（主流程会用脚本从链路生成）；若要手写，则`contract_version/steps[{step,category,target{file,symbol},action,change,current_state,owner,guard,merge_mode,events,field_writes,dependencies,blocked_by,how}]`；步骤与 `归属=新增` 行一一对应，`target.symbol` 必须出现在链路表；不写 assertions；
6. 链路按真实触发与消息串联，同一原子内的重复链路按首个 `类/方法` 合并；
7. `归属` 只标 `新增`（本次需要新增/修改）或 `基座`（沿用，不改代码）。

不要输出旧三段式，不要给每个原子重复写同一套流程。

## 标准 Prompt 模板

```text
【任务】生成客户端需求阶段原子设计：{stage_id} {stage_name}

【输入】
- 输入包：{stage_packet_path}      ← 先读它：本 stage 的需求点、产物路径、模板路径、do_not_read
- stage 原文：{stage_source_path}
- 代码定向索引（仅 `packet.orientation_required=true` 时读）：{orientation_path}  ← class/enum 成员名 + 消息号 + Cmd 注册 + 监听表
- 模板：{publish_template_path}
- lookup_paths：{lookup_paths}（按题检索，禁止整份读；点到该题才打开）
- 规则：{rule_path}
- 协议字段：`paths.hld` 中的 `hld_proto.md`。按本 stage 出现的消息名读「协议冻结」和「协议字段字典」，不整份通读。链路、本次改动、`how` 里的 `data.<字段>` 必须与该消息的字段名逐字相同。需求里的「结果」「收齐」不是字段名。
- 输出：{stage_output_path}
- 符号查询：`py -3 <技能包根>/scripts/client/tool-client-scope.py find --module-dir <module> --pattern <关键字>`

【要求】
1. 先读输入包和 stage 原文。原子清单以输入包的 `atom_titles` 为准。需求标题规范是 `# ST-xxx 阶段名` 加 `#### 卡号 卡名`；设计产物写成 `### \`原卡 ID\` 卡名〔无改动|有改动：N〕`。`features` 非空才按功能点分组，为空则不写 `##`，也不当成无原子。
   只写职责域 client/both 的原子；职责域 server 的原子整块跳过（不写原子/链路），只在文件头统计排除数。
   输入包带 `fragment` 时只写本片段设计原子块到 `paths.output`，不写文件头；完整 stage 由 merge-fragments 合并。
   文件头来源写输入包 `paths.spec` 的真实路径，不要写成不存在的 `spec_stage_ST-*.md`。
   原子需求七行仍用设计表的列名。六格（触发条件 / 客户端交互 / 限制禁止 / 异常重连 / 职责域 / 验收）由随后的 `normalize` 从 brief 原槽转写，含 `条件`、`否则`、`结果` 等追加槽。这里只留占位，禁止摘要改写。
   原卡 `文案格式` 非空且本原子有改动时，链路必须有一行 `分类` 含 `interaction`，行为只写渲染落点。服务端结果与 game-data 的边界见 `data/fw-data-model.md`「服务端结果」。
2. 每个原子按 `{publish_template_path}` 的骨架写（原子标题带 `〔…〕`；`原子需求` 七行表、`实现方式` 四条 bullet、`断言与依赖` 四 bullet、`链路` 六列表）；`#### 机器契约` 可省略（脚本生成）。不写断言表。
3. `stacked-listen` 至少 2 个不重复事件，`rename` 必须有监听事件。
4. 链路只写真实消息、事件、玩家操作与真实 `Class.method`；无客户端调用写 `无（原因）`。
5. `归属` 只用 `新增` / `基座`。`新增` = 本次要改这个符号：方法体，以及本次新声明的字段、getter、私有方法、辅助类型、既有接口上的新字段，各占一行，`类/方法` 写该符号，并成为契约 `target.symbol`。`基座` = 这一行的行为该符号已经会做。`find` 查到符号只说明它已存在。本原子才有的显示、收起、节点、控制器或文案标 `新增`。`依赖符号` 只写已有且本次不新声明的调用；新声明禁止只写在依赖或行为正文里。`field_writes` 不代替字段自己的新增行。本地落点只写这些新增符号。基线和资源目录都没有的 View，先写 `Class.initUI`，行为只绑定 FGUI交付里的节点；业务方法另起行。链路和契约禁止手写 `create` / `edit`；动作由脚本按基线判定：符号或容器已在基线是 edit，新顶层符号才 create。界面名常量和入口加载名单按知识库 `step/fw-step-view.md`「新界面加载登记」另起行。
6. 同一原子内重复链路按首个 `类/方法` 合并；同一事件的并列监听器分行写，不要用 `->` 伪装成调用。
7. client/both 原子无客户端链路时写一行占位（server 原子不写正文）：`| 1 | 无 | none | 无（纯服务端，无客户端链路） | 客户端无实现，只按服务端结果展示 | 基座 |`。原卡 `差异` 为 `新增` 且 `基座` 为 `无` 时不得写这行；不弹入口或改由另一张表现卡展示时，写一条 `归属=新增`、`分类` 含 `interaction` 的链路指向该表现。`沿用基座既有分支` 只在 `find` 查到符号、且写出验收里该方法已经能做的那一句时才能写。做不到张数、角标、排序或文案时，整张原子标 `〔有改动：N〕`。
8. 监听与消息的对应 Read `step/fw-step-event.md`「监听时序」。发牌后却听 `Joker` 时报 `stage_listen_timing`。实时和重连同时存在时用 `stacked-listen`。
9. 全部 client/both 原子恰好出现一次；server 原子不得出现；不得遗漏、重复、私造。
10. 不写 TBD / ??? / 待补充 / 待确认；无法确定写“缺口”并保留原子。
11. 只写 {stage_output_path}，不要写其他文件。写完立刻落盘。
12. 同一文件最多 Read 2 次。符号一次 `find` 查多个关键字。检索 Grep 整步最多 3 次。禁止 Glob 扫目录，禁止读 `do_not_read` 里的文件。
13. 本会话不跑 `check --strict`，也不调用 `tool-client-stage.py`。闸门由主流程跑。落盘后只打印完成并结束。

【输出】
- 一份完整 stage Markdown。
- 完成后只打印：✅ {stage_id} stage 已完成
```

## 收尾硬卡

```text
【收尾硬卡】
- 只写 {stage_output_path}；禁止写 1–6 模块文档、禁止写代码。
- 只读输入包列出的东西：packet / stage 原文 / 模板 / `paths.hld` 中的 `hld_proto.md`；`code_orientation.json` 仅当 `orientation_required=true` 时读。禁止读 client_baseline_index.json、spec_items.json、feature_index.json。
- 协议字段以 `hld_proto.md`「协议冻结」和「协议字段字典」为准。写到链路行为里的字段名逐字抄这两节，禁止改成需求用语的英文名。
- 需要真实符号时用 `tool-client-scope.py find --pattern A --pattern B ...`（**一次查多个关键字**，少来回）；不要凭记忆写类名或消息号。
- `职责域=client/both` 且 `客户端交互` 非「无独立客户端交互」的原子：必须显式判断要不要新增客户端实现。判为基座时，`本次改动` 必须写出沿用的真实基座符号，且该行行为是方法已经会做的事。`find` 查到符号不能单独把新行为标成基座。本地落点只写归属=新增的符号。只有 client/both 原子无客户端链路时才写纯服务端占位行。
- **职责域=server 的原子不写进 stage 正文**；漏写 client/both 原子或写入 server 原子都会被 check 阻断。
- 服务端结果见 `data/fw-data-model.md`「服务端结果」。整张原子标 `〔无改动〕` 只在原卡 `差异` 是「无」、且验收里的张数、角标、排序、文案与基座方法现在的表现一致时。两条有一条不成立就标 `〔有改动：N〕`，至少一行 `归属=新增`。`find` 只查到同名方法不够；做不到验收的那一句禁止写「沿用基座既有分支」。真正不用改方法体的调用仍标 `基座`。`both` 不等于两端都要新增代码。原卡 `差异` 为 `新增` 且 `基座` 为 `无` 时禁止用纯服务端占位标 `〔无改动〕`。
- 监听时序 Read `step/fw-step-event.md`「监听时序」。发牌后却听 `Joker` 时报 `stage_listen_timing`。实时和重连同时存在时用 `stacked-listen`。
- 新表现要换事件时，新方法另起监听，不要为了留下旧 token 把新表现挂进旧监听。
- `blocked_by` 非空时只能标 `无改动` 或停在缺口；禁止用 `false`/`0`/空分支占位。
- 已有基座 helper 时复用 helper，不要为了凑 token 把 helper 内联。本次新声明的字段另起一行 `归属=新增`，`类/方法` 写 `Class.field`，并成为契约目标。
- 原子需求六格只留占位。`normalize` 从 brief 转写全文，含 `条件`、`否则`、`结果`，禁止在这里摘要。有改动且文案非空时，链路加一条 interaction；展示规则以转写后的 `客户端交互` 全文为准。
- 结构、分类口径、真实符号要求：以 `{rule_path}` 第 2–5 节为准（不要在本文里另记一套）。
- 文件头必须有 `> 断言版本：2` 和 `> 有改动原子：...` 汇总；无改动阶段写 `> 本阶段 N 个原子均无改动。`。
- 原子标题必须带 〔无改动〕/〔有改动：N〕；N 等于链路 归属=新增 行数。
- 基线和 `assets/<client_res_id>` 里都没有的 View，先写一行 `Class.initUI`（归属=新增，分类=interaction）。行为只绑定 FGUI交付里的节点。业务方法另起行。目标文件和符号以 `find` 查到的已有路径为准；动作不由本篇填写。缺这行会报 `stage_new_view_init_missing`。写这条之前 Read 知识库 `step/fw-step-view.md`「新界面加载登记」，把界面名常量和入口加载名单写进链路。
- 有改动原子不写断言表。`#### 机器契约` 可省略（脚本生成），手写时步骤须与新增链路一一对应且 `target.symbol` 出现在链路表，不写 assertions。
- 行为必须写清写哪个字段、调哪个方法、派发哪个事件、切哪个节点/控制器；禁止空话。
- client/both 原子无客户端链路写单行占位：| 1 | 无 | none | 无（纯服务端，无客户端链路） | 客户端无实现，只按服务端结果展示 | 基座 |。
- 禁止 TBD / ??? / 待补充 / 待确认；禁止私造节点、消息、字段。
- 禁止输出旧三段式（## 1. 原子需求 / ## 2. 基座流程 / ## 3. 需求流程）。
- 完成后只打印 `✅ {stage_id} stage 已完成`。
```

## 生成后自检

按 `{rule_path}` 的「7. 生成后自检」对照已落盘文件，最多改盘 1 次。不要在本会话反复跑 `check --strict`。主流程负责校验和回派。
