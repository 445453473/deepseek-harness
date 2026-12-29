---
name: blueprint-client-stage-skill
description: >
  blueprint 客户端第 0 步：按 brief stages 生成需求阶段原子设计，作为 1-6 模块设计的共用需求主源。
  每个 stage 一份 spec_stage_ST-*.md：每个原子 = 变更标记 + 原子需求 + 实现方式 + 断言与依赖 + 链路。
  触发：客户端需求阶段设计 / client-stage / 0-stage。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# blueprint-client-stage-skill
**本步是 `flow-client.yaml` 的 phase 0，1–6 的共用需求主源。** 未通过不得进入 1-define。1–6 只核 `verify-done`，禁止在后续 phase 里内嵌重跑本 skill。

## 定位

当前客户端设计按模块组织，一个需求原子的完整链路会散落在 define / game-data / protocol / ui / cmd / interaction 多份文档里。0-stage 先把需求按 `brief/stages` 组织成“原子级全链路”，再由 1–6 从中抽取各自模块内容。

0-stage 只回答：

- 这个阶段有哪些原卡；
- 每个原子的触发、客户端交互、限制、重连、职责域与验收；
- 客户端相关分支与功能落点（实现方式）；
- 每个原子的真实链路：步骤、触发/消息、类/方法、行为、归属（新增/基座）。

0-stage 不写代码，不替代 1–6 的代码级详细设计。

## 目录口径（强制）

- `blueprint/client/stages/spec_stage_ST-*.md`：0-stage 最终产物，1–6 共用需求主源；随设计交付，不放 `runtime`。
- `blueprint/runtime/code_orientation.json`：class/enum 字段与方法名、消息号、Cmd 注册、监听表；16 个 Agent 共用一份，可重生成。
- `blueprint/runtime/stages/packets/<ST>.json`：每 stage 的输入定向包（阶段 `# ST-xxx`、需求点 `#### 卡号 卡名`、产物/模板路径、`do_not_read`），可重生成。
- `blueprint/runtime/stages/.stage-cache.json`：单 stage 增量缓存（输入指纹 = spec 阶段标题与需求点 + hld + `code_orientation.json` + 模板；输出哈希），输入未变则跳过重跑。代码仓变化会重生成 orientation，从而让相关 stage 失效。
- `blueprint/runtime/stages/.stage-done`：模块级接收标记。
- `blueprint/runtime/stages/<ST>/`：仅大 stage（原子数 > 20 或源文件 > 80KB）的 `####` 需求点片段目录，由 `merge-fragments` 合并，合并后可删。
- `blueprint/runtime/stages/by_module/<module>.md/.json` + `.filter-done`：0-stage accept 生成的 6 份模块过滤产物；1–6 只读 `.md`（`.json` 只给 module-check/verify-filter 等工具用），可重生成。
- `blueprint/runtime/client_stage_check.json/md`：0-stage 校验产物，可重生成；`client_change_set.yaml` / `client_scope.yaml` 由 7-check 生成，0-stage 只读。

## 模块消费口径

| 模块 skill | stage_module / 分类 | 消费内容 |
| --- | --- | --- |
| 1-define | `define` | `分类=define` 的 `归属=新增` 行 |
| 2-game-data | `game-data` | `分类=game-data` 的 `归属=新增` 行 |
| 3-protocol | `protocol` | `proto_parse_result.json` 的全部消息；`分类=protocol` 的 `归属=新增` 行只区分新增与沿用 |
| 6-interaction | `interaction` | `分类=interaction` 的 `归属=新增` 行；可赋值的 `FGUI交付` 也由本步写成步骤卡 |
| 5-cmd | `cmd` | `分类=cmd` 的 `归属=新增` 行；改动组件读交互步骤卡的控件和赋值 |

> `by_module/<module>.md` 为空只表示 stage 没有该模块新增行。`3-protocol` 是否写完整协议表以 `proto_parse_result.json` 为准，不能因过滤为空写“本次无变更”。`6-interaction` 是否写步骤以 brief 是否有可赋值的 `FGUI交付` 或可见界面为准，不能由 stage 为空反推。

## 知识库口径

`lookup_paths` 按题检索，不进必读，不参与接收判定。代码事实（符号归属、基线清单）以 `blueprint/runtime/client_baseline_index.json` 为准；KB 只承载规范/方法/流程/功能说明/编码规范，不写需求编号、代码符号或快照。

## 执行

1. **解析配置**（唯一机器可读源，不要手抄输入清单）：
   ```text
   py -3 <技能包根>/scripts/client/tool-client-skill-config.py resolve \
       --skill skills/write-blueprint/0-blueprint-client-stage-skill \
       --module-dir run/<module>
   ```
   `PROBLEM` 非空即停。它读取 `references/yaml/bundle.yaml` 的 `input_files` / `lookup_paths` / `publish` / `output`，只给全局共用项。`run/`、`req/`、`packs/`、`xcodeDev/` 是工作区路径，按会话工作区解析，不是知识卡。`lookup_paths` 按题检索（里程碑表/事件/协议/字段口径），不整份读，不贴正文；**每 stage 的实际输入以第 3 步的 packet 为准**。

   计时起点：
   ```text
   py -3 <技能包根>/scripts/common/tool-common-pipeline-timer.py start \
       --module <module> --stage 3 --step client-0-blueprint-client-stage-skill
   ```

2. **建两份定向产物**：
   ```text
   py -3 <技能包根>/scripts/client/tool-client-scope.py orientation --module-dir run/<module>
   py -3 <技能包根>/scripts/client/tool-client-stage.py packet --module-dir run/<module> --all-stages
   ```
   - 若 `blueprint/runtime/client_baseline_index.json` 不存在，先跑 `tool-client-scope.py scan --module-dir run/<module>`；`scan` 只读工作区文件，禁止调用 git。
   - `blueprint/runtime/code_orientation.json`：class/enum 的字段与方法名 + 消息号 + Cmd 注册 + 监听表（约 100KB，**全部 Agent 共用一份**）
   - `blueprint/runtime/stages/packets/<ST>.json`：每 stage 1–5KB，含阶段标题、需求点清单、产物路径、模板路径、`do_not_read` 清单，以及 `cache.{input_hash,stale,reason}`
   - 打印会给出 `STALE:<reason>` / `fresh`（`no_baseline` / `input_changed` / `output_missing`）
   - 指纹包含 spec 原文、阶段标题、需求点、hld、`code_orientation.json`、三份模板与身份；**改模板或代码仓（orientation 变）会让相关 stage 变 stale**，属预期行为

3. **每个 Agent 只读 packet + 本 stage 原文**：
   - Read `packets/<ST>.json`、它 `paths.spec` 指向的 brief 原文、`paths.orientation`（仅 `orientation_required=true`）、`paths.publish` / `paths.rule` / `paths.agent`；`paths.hld` 里的 `hld_proto.md` 必须读「协议冻结」和「协议字段字典」（按本 stage 消息名定位，不整份通读），其余 hld 按需查；
   - 需要真实代码符号时跑
     `py -3 <技能包根>/scripts/client/tool-client-scope.py find --module-dir run/<module> --pattern <关键字>`
     （一次返回 class/method/file，可直接定位 `Class.method`）。符号已在基线时，目标必须是查到的已有 `file#symbol`；符号不在基线，才允许新文件。链路禁止手写 `create` / `edit`；
   - **禁止**读 `client_baseline_index.json`、`spec_items.json`、`feature_index.json`、`client_scope.yaml`（packet 的 `do_not_read` 已列出）；
   - 消息号只查 `code_orientation.json` 的 `messages`，不要去翻 proto。协议字段名只抄 `hld_proto.md`「协议冻结」和「协议字段字典」，禁止把需求用语改写成协议里没有的字段。
   - 单 Agent 输入预算 ≈ packet 3KB + 原文 40KB +（client 原子 >0 时）orientation 100KB + 模板 25KB ≈ 70–170KB；超过这个量级说明读错了文件。

4. **并发派发**（只派 `cache.stale=true` 的 stage；全部 fresh 时跳过本步，直接进第 7 步）：
   - 直接读 `blueprint/runtime/stages/packets/pool.json`：`items` **只含待派发项**（fresh 在 `skipped_fresh`），已按原子数降序，含 `key` / `files` / `prompt` / `timeoutMs`；
     **不要再自己读 agent 模板拼 prompt**（prompt 已指向 packet + agent 模板，约 200 字节）；
   - 按原有 `prompt` 由当前会话直接并发派子 Agent，每批最多 `pool.concurrency`；`pool.items` 里每一项都要派到，禁止漏派。派出后结束本轮，等子 Agent 完成通知。`items` 为空不派；
   - 派发前核对 `files` 不重叠；并行不可用时停止并报告，禁止串行代跑；
   - `packet --all-stages` 已按阈值自动拆片段（client/both 原子数 `> 20` 或源文件 `> 80KB`）：大 stage 不派父包，只派需求点片段包。需求标题规范是 `# ST-xxx 阶段名` 加 `#### 卡号 卡名`，例如 `# ST-007 吃碰杠胡`、`#### R-CHI-01 吃牌`。拆分单位是这张 `####` 原卡；按原卡顺序切块，每块最多 20 张 client/both 卡，切片尽量不超过 40KB。片段 id 取该块第一张卡号。职责域 server 的卡不进片段。片段包的 `paths.spec` 指向**本片段的 spec 切片**（`#` 阶段标题 + 本块 `####` 卡，全量在 `spec_full`），Agent 只读切片；
   - 片段全部完成后按 `pool.merge_after` 逐条跑 merge-fragments（由脚本按 index 顺序合并并重算文件头，**禁止主 Agent 手合并**）；`merge_after` 为空则不跑。片段正文按详设产物规范写 `### \`原卡 ID\` 卡名〔无改动|有改动：N〕`。`merge-fragments` 会拒绝文件名与该设计原子标题不一致、多个片段重复同一原卡、原卡不在 index、以及职责域=server 的卡进入片段的情况；
   - 子 Agent 只写本 stage 文件（或片段），不写模块文档。
5. **生成**：每份 stage 文件严格按 `references/publish/blueprint-pub-client-stage.md` 的原子型结构。需求点仍认 brief 的 `#### 卡号 卡名`；设计产物里这张卡写成 `### \`原卡 ID\` 卡名〔无改动〕` 或 `〔有改动：N〕`，下面再写 `#### 原子需求` / `#### 实现方式` / `#### 断言与依赖` / `#### 链路`。**只写职责域 client/both 的原卡**，编号原样抄需求标题，不另发 `AT-ST` / `FP-ST`；没有功能点时不写 `##` 分组。每张卡只出现一次。有改动原卡的 `#### 机器契约` **不必手写**，由下一步脚本生成。
6. **补齐机器契约 + 规范化**（脚本，禁止手写覆盖）：
   ```text
   py -3 <技能包根>/scripts/client/tool-client-stage.py normalize --module-dir run/<module> --write
   py -3 <技能包根>/scripts/client/tool-client-contract-migrate.py --module-dir run/<module> --only-missing --write
   py -3 <技能包根>/scripts/client/tool-client-stage.py coverage --module-dir run/<module>
   ```
   - `contract-migrate --only-missing`：从链路表生成 `#### 机器契约`；**已有手写契约不会被覆盖**。契约步骤不写 assertions。
   - 存量迁移（一次性）：`py -3 <技能包根>/scripts/client/tool-client-stage.py prune-server --module-dir run/<module> --write`；按 brief `duty` 确定性剔除 server 原子块与全服务端 FP，再跑 `normalize` / `coverage` / `check`。
   - `normalize`：重算 `> 断言版本：2`、`> 有改动原子：…`、`> 排除服务端原子：N`、每个原子的 `〔有改动：N〕` 与 `变更` 行，并把原子需求六格从 brief 原槽转写进表（`位置` / `文案格式` 等原文保留）。先于 `contract-migrate`，避免契约哈希对上转写前的正文。
   - `coverage`：出 `runtime/client_stage_coverage.md`，给「client/both 原子无新增链路」「client 原子只有纯服务端占位行」「一致性（缺客户端原子 / 多出原子 / server 原子误入 stage）」「duty 复核（server 但描述客户端动作）」四类提示；JSON 里带 `excluded_atoms` 全量排除清单。**默认只报告**；要把 `client_atom_only_server_row` 当阻断加 `--strict`。
   - 三者都幂等；跑完再进校验。
7. **校验**：
   ```text
   py -3 <技能包根>/scripts/client/tool-client-stage.py check --module-dir run/<module> --strict
   ```
   非 0：Read `blueprint/runtime/client_stage_check.md`，只修报告点名项，复跑最多 5 波。未满 5 波时继续修，不因单波失败停掉。改完先重跑第 6 步再校验（契约/标记由脚本重算）。
8. **收口：先收尾脚本，再 accept**。check 仍有阻断缺口时禁止 accept。
   ```text
   py -3 <技能包根>/scripts/common/tool-common-utf8-bom.py --root run/<module>
   py -3 <技能包根>/scripts/client/tool-client-stage.py accept --module-dir run/<module>
   ```
   BOM 只给 `.md` 加文件头，必须写在 accept 之前；`.stage-done` 按原始字节哈希。accept 写 `.stage-done`、增量缓存 `runtime/stages/.stage-cache.json`，并生成 6 份 `runtime/stages/by_module/<module>.md/.json` 与 `.filter-done`。7-check 写出变更集后会再跑一次同样的 BOM + accept，因为变更集不在本步生成。
   有比最终 stage 文件更新的需求点片段时 `accept` 直接 BLOCK，先跑 `pool.merge_after` 的 merge-fragments。
   手工只重记缓存：`py -3 <技能包根>/scripts/client/tool-client-stage.py mark-done --module-dir <module> --all-stages`。
9. **校验过滤产物**：跑 `verify-filter --strict`；非 0 说明产物与 stage 不一致，重新 `accept`。
10. **收计时 + 摘要**：`blueprint/client/stages/spec_stage_ST-*.md` 未齐、或 `check --strict` 未通过时，禁止 `end`，禁止进入 1-define。
   ```text
   py -3 <技能包根>/scripts/common/tool-common-pipeline-timer.py end \
       --module <module> --stage 3 --step client-0-blueprint-client-stage-skill
   ```
   打印：阶段数、FP 数、原子数（client/both）、排除服务端原子数、有改动原子数、新增链路行数、6 份过滤产物、0 缺口、总耗时。

## 硬卡

- 客户端 stage 文件名是 `spec_stage_ST-*.md`，阶段号取 brief 阶段标题里的 `ST-00N`。brief 原文文件名不要求是 `spec_stage_ST-*`，原卡从 `####` 标题读取。
- **只写职责域 client/both 的原子**：原子清单以输入包 `atom_titles` 为准。有功能点时每个原子必须在对应 FP 下出现且只出现一次；没有功能点时直接写在阶段下，不写 `##`。缺一个即停。`features` 为空不是没有原子。
- **职责域 server 的原子不得写入正文**（含 FP 分组、原子块、链路表）；文件头只统计 `> 排除服务端原子：N 个`，需求正文回 brief 查。`both` 但客户端只展示最终结果的原子仍要写。只有原卡 `差异` 是「无」、且验收与基座方法现有表现一致时才标 `无改动`。
- 全部 client/both 原子为 0 的空阶段：生成短文件，写“本阶段无客户端原子项（排除服务端原子 N 个，需求见 brief）”，不强行造原子。
- 无改动原子三段：`#### 原子需求`、`#### 实现方式`、`#### 链路`；有改动原子四段，在 `#### 链路` 前加 `#### 断言与依赖`；链路后增加 `#### 机器契约`。顺序固定。
- 文件头必须有 `> 断言版本：2`。它只打开机器契约检查，不要求断言表。新 stage 不写断言 ID、类型或期望。
- 每个原子标题必须以 `〔无改动〕` / `〔有改动：N〕` 结尾；`N` 必须等于链路 `归属=新增` 的行数。
- 文件头必须写 `> 有改动原子：...` 汇总；无改动阶段写 `> 本阶段 N 个原子均无改动。`；有排除时追加 `> 排除服务端原子：N 个（不在客户端设计范围，需求见 brief）。`
- 原子需求表首行固定 `变更`，内容与标题标记一致；`无改动` 必须没有 `归属=新增` 行。
- `原子需求` 固定七行：`变更` + 触发条件 / 客户端交互 / 限制禁止 / 异常重连 / 职责域 / 验收；`验收` 不得省略或改写为空话；`职责域` 只出现 `client` / `both`。
- `实现方式` 固定四条 bullet：客户端职责 / 相关链路 / 本次改动 / 本地落点；无独立实现时明确写“客户端无独立实现，按服务端结果展示”。
- 服务端结果型的客户端职责见 `data/fw-data-model.md`「服务端结果」。整张原子标 `无改动` 只在原卡 `差异` 是「无」、且验收里的张数、角标、排序、文案与基座方法现在的表现一致时；否则标 `〔有改动：N〕`，至少一行 `归属=新增`。`both` 不等于两端都要改代码。原卡 `差异` 为 `新增` 且 `基座` 为 `无` 时，禁止用纯服务端占位行标成 `无改动`；不弹入口、或发牌后按另一张表现卡展示，仍要有一条 `归属=新增` 且 `分类` 含 `interaction` 的链路，行为指向该表现。`沿用基座既有分支` 只在 `find` 查到符号、且写出验收里该方法已经能做的那一句时才能写。做不到时禁止写沿用基座。真正不用改方法体的调用仍标 `基座`。
- 监听与消息的对应 Read `step/fw-step-event.md`「监听时序」。发牌后或发牌完成却听 `Joker` 时报 `stage_listen_timing`，不要写这条 `event_listen`。实时和重连同时存在时用 `stacked-listen`。`preserve_baseline` 只留在仍要保留原行为的方法上。
- `blocked_by` 非空时只能标 `无改动` 或停在缺口，禁止用 `false`/`0`/空实现占位。
- `断言与依赖` 只留四 bullet：合并策略 / 监听事件 / blocked_by / 依赖符号。不写断言表。`stacked-listen` 至少 2 个不重复事件，`rename` 必须有监听事件；`blocked_by` 不引用不存在的原子、不成环。有改动原子必须有 `#### 机器契约`（`contract-migrate --only-missing` 生成；手写须与 `归属=新增` 链路一致）。
- `链路` 固定六列：步骤 / 触发/消息 / 分类 / 类/方法 / 行为 / 归属（新增/基座）；步骤从 1 连续编号。
- `分类` 只写模块名：`cmd / define / game-data / protocol / interaction / ui / none`；`ui` 只在实现步骤落到 `.xml` / `ui://` 时写，原子上的 `FGUI交付` 不翻译成链路行；客户端交互代码写 `interaction`；跨模块用 `/` 分隔，按 `cmd → define → game-data → protocol → interaction → ui → none` 排序。映射：`.xml/ui://`→ui；`Cmd/.dealData/gamecmd/`→cmd；`GameData/data/`→game-data；`GameDefine/config/`→define（`GameDefine` 只是分类，类名写真实枚举/常量）；`protocol/proto/XYID`→protocol；`View/Comp/Controller/HandCards`→interaction。
- `归属` 只用 `新增` / `基座`。`新增` = 本次要改这个符号：方法体，以及本次新声明的字段、getter、私有方法、辅助类型、既有接口上的新字段，各占一行，`类/方法` 写该符号，并成为契约 `target.symbol`。`基座` = 这一行的行为该符号已经会做，本次不改。`find` 查到符号只说明它已存在。行为是本原子才有的显示、收起、节点、控制器或文案时，方法已存在也标 `新增`。别的原子对同一方法的新增不抵消本原子的新行为。本地落点只写本原子 `归属=新增` 的 `Class.method`（`stage_how_landing_missing`）。`依赖符号` 只写已经存在且本次不新声明的调用；新声明的符号禁止只写在依赖里。`field_writes` 不代替字段自己的新增行。
- 基线和 `assets/<client_res_id>` 里都没有的 View，先写 `Class.initUI`（`归属=新增`，`分类=interaction`），行为只绑定 FGUI交付里的节点。业务方法另起行。路径写 `assets/<client_res_id>/script/layer/Class.ts`；动作由脚本按基线判定，本篇不写 create/edit。Cmd 路径 `assets/<client_res_id>/script/protocol/gameCmd/Class.ts`。缺 `initUI` 报 `stage_new_view_init_missing`。界面名常量、入口加载名单和按需打开不在本 skill 展开，写链路前 Read 知识库 `step/fw-step-view.md`「新界面加载登记」。
- `触发/消息` 写真实消息名、事件名或玩家操作。`归属=基座` 的 `类/方法` 只写 `code_orientation.json` 里已有的导出符号。`归属=新增` 的新声明（字段、getter、私有方法、辅助类型、接口新字段）按同样形式写，允许定向索引里还没有：类成员 `ClassName.method` / `ClassName.field`、枚举成员 `EnumName.Member`、顶层常量 `ConstName`、辅助类型 `TypeName`、接口字段 `Interface.field`。基线没有、本次要新建的类，类名必须用 `PlayKey` 前缀。禁止模板前缀 `Xxx`，禁止把 `Game{baseline_game_id}.ts` 写进 `assets/<client_res_id>`。无客户端调用写 `无（原因）`。文件名与类名的差别见 `step/fw-step-class-map.md`，把文件名当类名报 `stage_program_file_stem_as_class`。解析不到就写缺口，不得猜一套名字留给后面的 protocol/cmd 再改。
- `行为` 必须写清写哪个字段、调哪个方法、派发哪个事件、切哪个节点/控制器；禁止“按需求实现”这类空话。展示规则以 `normalize` 转写后的 `客户端交互` 全文为准，行为不另写一版摘要。
- 原卡 `文案格式` 非空且原子有改动：链路至少一行 `分类` 含 `interaction`（`stage_display_interaction_missing`）。`位置` / `文案格式` 必须出现在 `客户端交互`。`条件`、`否则`、`结果` 等追加原槽的原文必须出现在原子需求六格之一（`stage_requirement_slot_missing`）。映射见 `tpl-dd-rule-stage.md` §2。
- 同一原子内重复链路按首个 `类/方法` 合并，行为合并去重；同一原子内禁止 `(类/方法, 行为)` 重复；同一事件上的并列监听器分行写，不要用 `->` 伪装成调用。
- 同一符号被多个 FP 新增时，非空合并策略必须一致（`stage_cross_fp_symbol_conflict`）；都未声明 merge_mode 时允许，由 land-source 按 `how_union` 合并。
- client/both 原子无客户端链路时写单行占位（server 原子不写入正文）：`| 1 | 无 | none | 无（纯服务端，无客户端链路） | 客户端无实现，只按服务端结果展示 | 基座 |`。原卡 `差异` 为 `新增` 且 `基座` 为 `无` 时不得写这行占位。
- 禁止 TBD / ??? / 待补充 / 待确认；无法确定写“缺口”并保留原子，不得删除。
- 禁止生成 TS / XML / 代码；禁止私造节点、消息、字段。
- 禁止输出旧三段式（`## 1. 原子需求 / ## 2. 基座流程 / ## 3. 需求流程`）。

- 以上任一不满足，`check --strict` 非 0，禁止 `accept`。

## 产物

| 文件 | 说明 |
| --- | --- |
| `blueprint/client/stages/spec_stage_ST-*.md` | 原子型需求设计，1–6 共用 |
| `blueprint/runtime/code_orientation.json` | 代码定向索引（class/enum 成员名 + 消息号 + Cmd 注册 + 监听表） |
| `blueprint/runtime/stages/packets/<ST>.json` | 每 stage 输入定向包 |
| `blueprint/runtime/client_stage_check.json/md` | 校验报告 |
| `blueprint/runtime/stages/.stage-done` | 接收标记 |
| `blueprint/runtime/stages/.stage-cache.json` | 单 stage 增量缓存（替代旧 `<ST>/.done`） |
| `blueprint/runtime/stages/by_module/<module>.md/.json` | 6 份模块过滤产物；1–6 只读 `.md`，`.json` 给工具 |
| `blueprint/runtime/stages/by_module/.filter-done` | 过滤产物新鲜度标记 |
