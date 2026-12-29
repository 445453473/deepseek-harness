# governance-svr 规范

服务端。权威外引，本文件只补 skill / 脚本缺口，禁止复述成第二套。
探针：`scripts/tool-gr-check-skill-layout.py`。不进 1～5 阶段链。

---

## 0. 权威（先读）

| 对象 | 先读 | 本文件补什么 |
| --- | --- | --- |
| 知识库 | `frameworks/server/<project_profile>/spec-format.md`、`spec-index.md`、`README.md`（`project_profile` 只认 `xc_spce_info.json`） | 写前四问；检时按 `spec-format` 打码，不重写格式 |
| skill | 同阶段已有编号 / 编排 `SKILL.md`（标尺：`2-blueprint-core-skill`、`freeze-contract-scaffold-skill`） | §1 槽位归属；§3 骨架与不合格口径 |
| 脚本 | 同类 `scripts/tool-*` 头注释 + 本 §4 | 所有权、命名、入口 |

`AGENTS.md`：不得臆造路径；md 精简；中文。
**强制**：精简，别写别人看不懂的。
`kb/template` 是 profile 模板目录；`scripts` 与 commands 以实际引用和职责为准。

---

## 0.1 流程与引擎分层（强制）

玩法差异只能落三层，引擎固定：

| 层 | 放什么 | 新玩法改动 |
| --- | --- | --- |
| 知识库 `base/**` | 规则、枚举、字段、Step 语义、番型/结算 | 加一套 |
| profile | 代码根、`layout`/`files`、`ai`、`lanes`、`plugins`、Step/状态前缀、别名映射引用、scaffold 模板 | 加一份 |
| 家族 yaml（完全独立） | 每个 skill 一份完整 yaml，目录名为 `project_profile`：unit/step/data/core/logic/ai/registry/scaffold/other/proto；可自由改名/增删 | 加一套 |
| 引擎 yaml（单份） | flow/check/analyze/compile/coverage/verify/source/stage/feature/duty/ui/bundle/proto-parse 等无家族目录的流程/闸门清单 | 不改 |

- 引擎（流程、命令、skill、脚本、闸门）禁止玩法名与家族分支；出现即 `ENGINE_GAME_BRANCH`（P0）。
- 判据顺序：知识库 → profile → 家族 yaml；三层表达不了才是引擎缺通用能力。
- 改引擎必须同时补：通用能力 + 校验 + 契约测试；禁止按玩法加 `if`。引擎改动前必须回答「为何三层表达不了」。
- 别名/kind 等玩法语义放知识库，不放 `SKILL.md`；路径/命名/协议放 profile；目录清单放家族 yaml。
- 家族 yaml 完全独立：通用缺陷修复必须全家族同步或提升共享模板；禁止只改一份当通用。
- 验收：只给 `profile + knowledge + 家族 yaml（15 份完整）+ spec` 跑一次 `--dry-run` 通过，才算新玩法可接入。
- 家族专属检查只登记 `profile.plugins.checks`，由 `tool-common-run-hooks.py --stage/--hook` 调度；禁止为新玩法改 runner。
- 接入前必须跑 `tool-common-check-profile-contract.py --profile <p> --gate`；frame / 家族 yaml / 知识库缺失为 error，series/game 产物缺失为 warning。
- **`profile.yaml` 顶层允许 `common` / `server` / `client` / `verify`**；`protocol` / `baseline_delta` / `flows` / `pipeline` / `status` 等顶层键禁止。lane 只看 `common.lanes`，阶段清单只看各 skill 的 `references/yaml/flow*.yaml`；`check-profile-contract` 对多余顶层键判 P0。
- 模拟器 `simulator_client.json` 由 `tool-cc-gen-simulator-client.py` 从 Rec/C 协议生成，禁止手写为默认。
- **ID 唯一性（强制）**：新结构化需求沿用原卡 ID；同一需求库内全局唯一，差异库优先于声明的基线。历史产物保留原编号；禁止新增第二套 ID、alias 映射或重新发号。
- 新增层/阶段只能引用现有 ID；缺 ID 回上游补，不得在本层生成新体系；形态不一致按 canonical 修正，不加映射。
- **公共层禁家族专属（P0，核心标准）**：引擎（`SKILL.md` / `scripts` / `commands` / `phase_gates` / 引擎 yaml）与 `_common` 知识库一律按公共能力写，禁止出现麻将 / 字牌等家族或玩法专属标识与分支（如 `mahjong` / `zipai` / `mah_frame` / `zi_frame` / `common_game` / `game_*mj` / 具体番号）；专属内容只能落 `profile`、`references/yaml/<family>/`、`knowledge/frameworks/<side>/<profile>/`。对外导出的 skill 必须是公共 skill，不得夹带单一家族口径。
- **双族同步验证（核心标准）**：改公共层后必须同时验证麻将与字牌两族，至少跑 `tool-gr-check-family-yaml.py`（两族 yaml 完整性=0）、`tool-gr-check-engine-family.py --gate`（0）、`tool-common-check-stage-direction.py --gate`（0）；交付说明必须写明两族均已验证。只改一族或只测一族视为未完成。
- **跨阶段单向（P0）**：上游阶段禁止以路径引用下游阶段的 skill / 脚本 / gate（禁止 `brief→land-source`、`contract→blueprint|land-source`、`blueprint→land-source` 这类反向调用）；下游可依赖上游。公共校验器必须下沉 `tools/common`（服务端专属的详细设计 / 代码生成公共接口落 `tools/common/server/`，不得与客户端入口混放），阶段侧只留兼容入口；禁止把通用校验器留在后阶段再被上游反向引用。

校验：`tool-gr-check-genericity.py` 扩到 engine 脚本/skill；路径/协议声明必须来自 profile，禁止脚本内 `mah_frame|zi_frame`、`game_paohuzi` 回退。跨阶段方向由 `tool-common-check-stage-direction.py --gate` 兜底（覆盖 `.py` / `SKILL.md` 命令 / `phase_gates/*.yaml`）。

---

## 0.2 变更纪律（防「每次都改流程」）

改动分三类，落点与门槛不同：

| 类型 | 定义 | 要求 |
| --- | --- | --- |
| 修缺陷 | 脚本崩、文件缺失、工程不同源这类「坏了」 | 直接改 + 契约测试，不走评审 |
| 收紧既有闸门 | 同一闸门加判据（如配置接线并入 6-code） | 允许；必须同时跑回归，禁止另起平行闸门 |
| 新增阻断闸门 | 新脚本 / 新 P0 | 需 ≥2 次同类复现或单次 P0 数据损坏；单阶段最多 1 个；优先合并进已有闸门 |

三条硬约束：

1. **优先前移一层**：模板 / 输入约束能解决的，不加运行时闸门（配置消费点写进 dd 模板列，而不是写完再查）。
2. **一版一主题**：一次只改一个主题，改完跑该阶段全量回归（脚本测试 + 既有闸门）。
3. **个案不进闸门**：单次个案进 rule_ledger / known_issues；只有可复现的通用缺口才升级为规则。

## 1. 槽位归属

写知识库、`references/rules`、`agents/*` 之前先按本表落点。一条指令只有一个权威落点。本表只写归属，不写任何业务口径。

### 三者

| 层 | 谁读 | 怎么到达 | 管什么 | 通用性 | 禁止装什么 |
| --- | --- | --- | --- | --- | --- |
| 知识库 `base/**` | 子 Agent | yaml `input_files` 直送 | **业务口径**：框架有 / 没有、类与消息与字段怎么写、名单与只数怎么定、号段怎么接 | 换一款玩法仍成立 | 落盘顺序、切片批大小、闸门、开号命令、点名 skill 路径或 `run/` 锚点 |
| `references/rules/*.md` | 子 Agent | yaml `rules`；**必须 Read** | **产物规范**：形态合格线、数据源锚点（号只抄哪份）、落盘顺序与切片（写几份、哪一步、每批上限）。写法见下「落盘顺序」 | 与具体玩法无关。只数 M 从已落盘合同数出 | 名单 / 词根、骨架复述、派发 / 重派 / 开号命令 |
| `agents/*.md` | 子 Agent | 主 Agent 按 yaml 展开路径并注入；子 Agent **只 Read 注入路径** | **角色、越权、交卷** | 通用于本 skill 全部 type | 展开落盘四步或切片公式、复述知识库名单、复述 rules 产物规范、绕过 yaml 自探目录 |

### 通用性（强制）

- skill / 知识库 / 工具脚本禁止出现本局标识：原子项号、功能点号、`game_id` / `logic_series` / `logic_game` / `game_name` / `game_key` 的**取值字面**、番 ID。
- 本局数据只准落 `run/<module>/` 的 runtime 产物、概要、详设与代码；禁止写进可复用层。不生成模块根 `contract.yaml`。
- 允许：框架符号（`GetSvrData` / `WaitStep` / 共享 `Msg*`）、profile 名、`<module>` / `<series>` 等占位符。
- 确属框架示例的行可带 `generic-ok` 注释；其余一律当 P0。
- 探针：`tool-gr-check-genericity.py --scope all`，P0 未清禁止 ✅。

### 开号（拆两截，不单占一层）

| 动作 | 落点 |
| --- | --- |
| 谁跑开号脚本、产出窗表 | `SKILL.md`（主 Agent 亲自跑；子 Agent 禁止跑、禁止读脚本源码） |
| 号从哪抄 | `rules`（只抄窗表字段名） |
| 窗怎么算、普通号与重连号怎么接 | 知识库 |

### 邻槽

不是三者，写编号 skill 时要分清，禁止跟三者抢口径。

| 层 | 谁读 | 管什么 | 禁止 |
| --- | --- | --- | --- |
| `SKILL.md` | 主 Agent | 见下「编排合格线」 | 内联落盘四步 / 切片；复述知识库；写死 `how-xxx.md`；未失败时读 publish / rules / input 正文；未失败时代写产物 |
| `references/publish/*.md` | 子 Agent | 产物骨架：标题、表头、章节、占位符 | 规则、业务口径 |
| `references/yaml/*.yaml` | 主 Agent 只当派发表：展开路径、注入子 Agent，不把 yaml 当正文读；子 Agent 不读这份文件 | 输入清单、`publish` / `rules` / `input_files` / `output` 路径、`code_root`。`input_files` 为必读；`context` 为分析阶段共享注入，缺了停；`lookup_paths` 只按符号检索、禁止整份读，缺了停；`require_files` 用于阶段闸门的产物存在性校验。知识库与 rules **只经这里到达**子 Agent。后一阶段必须注入前一阶段已落盘产物：有详设产物的 land-source type 灌本 type 对应 `dd_*`；有概要产物的 blueprint type 灌本 type 对应 `hld_*`。本 type 要用邻模块冻结 ident，还要灌那张邻模块的详设（land-source）或概要（blueprint）。`.proto` 只进协议 / Context / 创房袋对号的 type；禁止灌进 Step。compile / verify 无业务产物的不算 | 写死玩法业务路径；把口径写进 yaml。禁止只灌 how、不灌对应阶段产物。禁止用 `.proto` 顶已落盘详设 |

#### 输入字段统一契约

- `input_files`：本任务必读输入。按任务和切片覆盖全部必需内容，可先定位再读完整上下文；不要求派发时粘贴正文，也不要求一次读完。未核对完不得交卷；必需输入缺失则该任务阻断。
- `lookup_paths`：按需检索的授权范围，不是必读清单，不整包注入或整份阅读；未声明默认空列表。声明了的路径必须存在，缺失即阻断；存在也不整份读。按 ID、消息或符号定位后读取判断所需上下文，不以孤立命中行代替依据。所需依据无法定位时记录阻断，不臆造。
- `context` 是分析共享注入，缺了停。`require_files` 是阶段交卷的产物存在性要求。检索路径通过存在性检查后仍按符号读，不因此变成必读。
- 定点补跑按已确认影响读取相关输入及上下文，不将首轮必读扩大成每次全量复读；首轮覆盖不得由补跑范围代替。客户端知识卡写在 `input_files`（必读）或 `lookup_paths`（按题检索），不另设知识键。

### `SKILL.md` 编排合格线

编号 skill 的 `SKILL.md` **只许**主 Agent 亲自执行的这些动作，一条一个权威：

1. 开号（跑脚本，禁止读脚本源码；缺窗表不准派写）
2. 按本条 yaml 把占位展开成完整路径再注入（禁止给相对路径）；缺已列的 input 停手，禁止自己找。禁止把 yaml 当正文读完再派。知识卡路径只写 yaml `input_files`；`SKILL.md` 只用 `{input_files}`，禁止写死 `how-xxx.md` / `fact-xxx.md` / `ref-xxx.md`
3. 派子 Agent：只注入展开后的路径，末贴该角色卡收尾硬卡
4. 闸门：`output` 存在、非空、无占位。子 Agent 的 ✅ / 回包不算完成
5. 重派 1 次。第二次仍不齐 = 禁止再派；主 Agent 按同一套已展开路径兜底落盘一次。兜底后仍不齐才停手。未失败禁止代写
6. sync / validate（禁止读脚本源码）

闸门点验文件、按本平台派子 Agent，算编排。禁止把某一运行时的 `subagent_type` 写死。

### 判据（按顺序问一句）

按 1→4 问。**1 成立就停**，不要再用 2 把同一句留下。1 与 2 都像 → **知识库**（从严）。写 rules 必须先答「为何不是判据 1」；写不出禁止落盘。

1. 换一款玩法还成立，且在讲类 / 消息 / 字段 / 名单 / 只数该怎么写？→ **知识库**。
2. 讲产物长什么样、号从哪抄、按什么顺序落盘、每批切几只？→ **`rules`**（形态 / 顺序）或 **`publish`**（骨架）。
3. 讲角色、越权、交卷、只 Read 注入路径？→ **Agent**（不自己点名知识库 / rules；不复述产物怎么填）。
4. 主 Agent 亲自跑的（开号、派、闸、重派、兜底、停手、sync）？→ **`SKILL.md`**。

### 落盘顺序（分批怎么写）

标尺只认 `contract/4-contract-proto-skill` 的 `tpl-da-rule-proto.md` `## 落盘顺序`。别的 type 已有写法不当前行标准。

两种分批不要混：

| 种 | 谁做 | 写在哪 | 何时要 |
| --- | --- | --- | --- |
| **同篇分批** | 同一子 Agent 对合同 / 长篇 / 收口多次落盘 | 该 type `references/rules` 的 `## 落盘顺序` | 一次写完会超长，或同一 Agent 要连续写多份 output |
| **派发分批** | 主 Agent 一次派几条 | `SKILL.md` 编排（并发上限） | 多条 type 一起派会爆 |

一条一产物、一篇能一次写完 → 不要加这节。禁止拆成两个 type 逃避分批。

节名必须叫 `## 落盘顺序`。按 proto 那节的结构填，缺一条不算：

```text
## 落盘顺序

- 同一 Agent。先合同，再分批补长篇，最后收口。禁止另派 Agent
- 单次上限 / 只追加：只约束补长篇。禁止整份重写已落盘空壳
- 本回合只构思本切片。禁止预写后续切片或全文
- 补片只追加到已落盘文件末尾。禁止整份覆盖
- 每批落盘后再写下一批。没有落盘禁止打印 ✅
- 顺序：
  1. 合同先落（名单 / 整表 / 空壳已在的先不动）
  2. 同一 Agent 分片补长篇
  3. 最后写收口篇（对着已填完的长篇抄）
- 切片：每批最多 N 只。特殊袋各单独一批
- 按已落盘合同行数 M。每批最多 N 只，批数 = M÷N 向上取整。连续切片，禁止跳着挑。每批落盘前报「第 k/n 批，本批 X 只」
```

合同 / 长篇 / 收口 / N 由该 type 自己填。名单里有谁、什么算一只，认知识卡，本文件不点名。

`SKILL.md` 只许一句总顺序（proto：先合同、再分批补、最后收口；禁止再派第二只；禁止一次写出整份）。切片公式、每批 N、顺序表只在 rules。

角色卡只写「落盘顺序与切片认本条 rules，本卡不复述」。可留与 rules 同向的短禁令（禁止一次整份、禁止另派），禁止展开顺序表和 M÷N。

闸门仍验 yaml 那一组 output 全齐。中途半成品不算交卷。

禁止（仍打已有码）：

- 知识库写落盘顺序 / 切片批大小 → `SK_SLOT_KB`
- rules 写玩法名单、词根，或复述知识库业务口径（资格谁 overlay、公式谁算、续局在哪）→ `SK_SLOT_RULES`
- 角色卡展开顺序表或 M÷N → `SK_SLOT_AGENT`
- 角色卡复述 rules 产物规范（行数、列怎么填）→ `SK_SLOT_AGENT`
- `SKILL.md` 展开切片步骤 → `SK_SLOT_SKILL`

### 不合格

内容检打下列码。字面判据由探针机械化，默认只报不阻断：`SK_SLOT_*`（点名 `how-*.md` / `SKILL.md` 写死卡名 / 写死 `subagent_type=` / 「主 Agent 代写」未紧跟「禁止」）、`SK_CLONE`、`SK_PLAIN`。其余仍靠内容检。

| 码 | 级 | 何时 |
| --- | --- | --- |
| `SK_SLOT_KB` | P1 | 知识库写了落盘顺序 / 切片批大小 / 闸门 / 开号命令 / skill 路径 |
| `SK_SLOT_RULES` | P1 | rules 写入玩法名单、词根对照，或复述 publish 标题格式，或复述知识库业务口径（资格谁 overlay、公式谁算、续局在哪）。脚本钉：点名 `how-*.md` / `dd_*`§；以及业务口径词（发权 / 整表抄 / 续局 / 轮庄 / 整场号 / 乘倍 / 赔付 / 流局序）。每批上限 / M÷N 切片写在 `## 落盘顺序` 里不算本码 |
| `SK_SLOT_AGENT` | P1 | Agent 展开落盘四步 / 切片公式 / 业务名单，复述 rules 产物规范，或绕过 yaml 自探知识库 / rules |
| `SK_SLOT_SKILL` | P1 | `SKILL.md` 内联落盘四步 / 切片、复述知识库、写死 `how-*.md` / `fact-*.md` / `ref-*.md`、未失败就要求主 Agent 代写产物，或把某一运行时的 `subagent_type` 写死 |
| `SK_YAML_STAGE` | P1 | 有详设产物的 land-source type 缺本 type 对应 `dd_*`；有概要产物的 blueprint type 缺本 type 对应 `hld_*`；用了邻模块冻结 ident 却不灌邻模块详设 / 概要；或 Step 灌了 `.proto`。compile / verify 不算 |
| `SK_CLONE` | P1 | 同阶段两份 `tpl-*-rule-*.md` 非空行集合相同占比 ≥ 0.85 且相同行 ≥ 15。永久 P1，只登记 |

---

## 2. 知识库

正文怎么写 **只认** `spec-format.md`。目录别名 **只认** `README.md`。一问一行 **只认** `spec-index.md`。

### 写前四问（写 / 检共用）

1. 这一问是否已有正文？有 → 改旧卡，禁止平行新文件。
2. 种类对不对？`fact-` 基线 / `how-` 写法 / `ref-` 工具。禁止裸名、`fw-mah-`、`*-full.md`。
3. 换玩法仍成立？本局分支写「看需求」，禁止写进库。`how` / `fact` 正文禁止点名需求前缀标签（`HU-` / `OP-` / `FLOW-` / `FAN-` 这类词头）。落点看句子。词头只留 `spec-index` 路由列。`RC-*` 不是需求前缀。
4. 拆卡理由是功能点还是行数？只为压行数 → 不拆。拆了必须同步 `spec-index.md` + yaml `input_files`。
5. 本轮是否必须改 `spec-index` 问句？只有新卡 / 改名 / 按功能点拆卡 / 对照问变成另一问才改。旧卡补硬卡、收口措辞、加符号 → **禁止**改索引问句。写法不清改该 how/fact 的对照与做法，不要往索引行里塞禁令。未拆卡却改了问句 → `KB_INDEX`。

**口径统一（强制）。** 同一对象（袋名 / 消息名 / 配置 key / 号段 / 阶段）全库只允许一个正名；通用规则卡写模式，具体名字只由权威卡写。两卡冲突先改权威卡，禁止留给子 Agent 二选一。写完按对象互搜一遍，正名、别名、反例不得并存。

**写时先源头（写 / 检共用）。** 看见错法，禁止先堆反例。按顺序问完再落盘：

1. 原约束缺哪半句，才被读成那样？
2. 做法步缺不缺？缺则改步骤。缺的是换玩法仍成立的框架合同 → 并进该步**已有同轴硬卡** / 符号，禁止每条错法新开硬卡。本局公式、本局袋名、本局发明的名字 → 不进库。
3. 已有硬卡能挡住 → 不写。同 `RC-*` 已有一条 → 并进那条。
4. 反例只认 `spec-format` 反例段：稳定错形态，建议 ≤8。禁止本局 bug 清单、做法否定句、点名本局词。

正文怎么写、约束口、禁不禁点名 `how-*` / `dd_*`，只认 `spec-format.md` §1～§2，本文件不重写。
探针扫 `base/**/*.md`：正文点名另一份知识点文件名（`how-*` / `fact-*` / `ref-*`）或 `dd_*`（本卡标题自身 id 除外）→ `KB_CROSS_REF`。邻卡展开权威步骤由内容检打同一码；机器只钉文件名。
探针再钉 `spec-format`：开篇 `**硬卡**`、开篇非「见对照。」、缺 `## 1. 对照`、对照不是汇总条、顶级 `##` 节序、`一类：` 同 ID 多卡、「认 `RC-`」空指针、反例 >8（豁免卡除外）、正文需求词头。这些码 **P0**，存量也拦。
知识库怎么读：只认前缀 `fact-`/`how-`/`ref-`。框架档只认 `xc_spce_info.json` 的 `project_profile`。yaml 写 `knowledge/frameworks/server/...`，展开跑 `tool-gr-resolve-kb.py --expand-path`，禁止写死夹名。禁止 Glob `base/**`、禁止反问种类。阶段前缀认该 profile `spec-index` §3：`contract` 禁 how（槽 C 与本阶段要落盘的写法卡除外）、`land-source` 禁 fact。只灌 fact 的任务若还要写 how 句 → 该 type 补灌 how；否则 fact 只留「有 / 没有」。禁止为查 `RC-*` 给 `contract` 灌 how。

### 不合格

| 码 | 级 | 何时 |
| --- | --- | --- |
| `KB_NO_ANALYSIS` | P0 | 未回答四问或源头三问就落盘；改写未逐句报判据 |
| `KB_CONFLICT` | P0 | 同一对象（袋名 / 消息名 / key / 号段 / 阶段）在两卡写法不一致，或通用规则卡写死具体名字，或写入前未按对象互搜 |
| `KB_DUP_QUESTION` | P0 | 与 `spec-index` 已有行同问 |
| `KB_FORMAT` | P0 | 违反 `spec-format`：互指「见某某」、五段乱序或 `## 6`、开篇 `**硬卡**`、开篇非「见对照。」、缺 `## 1. 对照`、对照不是汇总条、fact 写 API/挨号、how 抄基线表、做法贴符号总表、约束口空指针（认 `RC-`）、本局玩法、`一类：` 同 ID 多卡、`how`/`fact` 正文点名需求词头 |
| `KB_PILE` | P1 | 本轮只加反例、不补约束缺口；或反例点名本局词 / 本局公式 |
| `KB_NAME` | P0 | 文件名 / 夹放错（见 spec-format §1） |
| `KB_INDEX` | P0 | 新卡未进 `spec-index`，或改名 / 拆卡未同步 `README` / yaml，或磁盘仍留旧名（`docs/` 除外）；或旧卡只补硬卡 / 收口却改了 `spec-index` 问句 |
| `KB_CROSS_REF` | P1 | 正文点名另一份 `how-*` / `fact-*` / `ref-*` / `dd_*`，或邻卡展开权威步骤 |
| `KB_EXPAND` | P1 | SKILL/yaml 把 `knowledge/` 展成 ``（少一层） |
| `KB_LONG_BAN` | P1 | `base/**` 单行 ≥400 字且含「禁止/必须」、该做法段无「硬卡」。排除表行与符号段。探针机械化，默认只报不阻断 |
| `KB_SPEC_PREFIX` | P0 | 探针：how/fact 正文点名 `HU-` / `OP-` / `FLOW-` / `FAN-` 等需求词头（先剥 `RC-*`） |
| `KB_OPEN_HARD` | P0 | 探针：how/fact 开篇（标题后、首个 `##` 前）出现 `**硬卡**` |
| `KB_OPEN_SCOPE` | P0 | 探针：how/fact 开篇不是「见对照。」 |
| `KB_NO_SCOPE` | P0 | 探针：how/fact 没有 `## 1. 对照` |
| `KB_SCOPE_FMT` | P0 | 探针：`## 1` 不是恰好 `- 对照：` + `- 不对照：` 两条（禁止强制读 / 需求前缀 / 散文） |
| `KB_SEC_ORDER` | P0 | 探针：how/fact 顶级 `##` 不是 对照/做法/符号/反例/RC，或编号不递增，或出现 `## 6` |
| `KB_RC_DUP` | P0 | 探针：同一 `一类：`RC-ID` 出现在两个文件 |
| `KB_RC_BARE` | P0 | 探针：正文「认/见/详见」紧跟 `RC-*`，括号前没有能落盘的短句 |
| `KB_ANTI_CAP` | P0 | 探针：反例节编号条 >8。豁免：`how-inherit-priority` / `how-readonly` / `how-stub` / `how-step-api` / `how-context`（与 `spec-format` 一致） |
| `KB_INJECT_KIND` | P0 | yaml 灌错前缀：`contract` 灌了非槽 C、也非本阶段落盘写法 how，或 `land-source` 灌了 `fact-*`。槽 C = `how-inherit-priority` / `how-readonly`；contract 落盘写法 = `how-proto` / `how-define` / `how-fantype` / `how-config` / `how-data` / `how-init` / `how-play-affix` / `how-step-hook` / `how-action` / `how-hu` / `how-scenario`（协议字段与 Step 挂点要读的做法卡）；land-source 唯一例外 = `fact-zhuang`（定庄事实，Step 装配要读）。其余 how / fact 仍禁 |
| `KB_HARD_BUCKET` | P1 | 做法单步 `**硬卡**` >3，且无基线（新卡）或比台账更差 |
| `KB_HARD_DENSITY` | P1 | 整卡硬卡/做法步：有基线时 dens 比台账差（不要求先 >2）；无基线新卡 >1.5 |
| `KB_HARD_RC` | P1 | 同一 `RC-*` 在做法硬卡行上 >2，且无基线或比台账更差 |
| `KB_BASELINE_TAMPER` | P1 | `--sign-baseline` 写入劣于台账的值，或手改台账上调 |
| `KB_HLD_CONTRACT` | P0 | contract 灌概要的 how 卡缺触点表合同字面（Config 创房三步 / 焊环三轴 / 协议五轴 / 番冻结表口径） |
| `KB_STEP_RUN` | WATCH | 做法分组：≥10 步无 `###` / 最长连跑 >5 / 有 1 步组 / 组内不从 1 起；或组标题 >12 字、含「禁止/必须/只认/不写」、逗号句号。豁免 `how-guoshou` / `how-result` / `how-readonly`。先 WATCH 再升 P1 |
| `KB_PROFILE` | P0 | 缺 `project_profile` / 知识库目录，或 yaml 写死 `frameworks/server/<夹名>/`（必须用 `<profile>`） |

路径：sdd yaml 写 `knowledge/frameworks/...` → `kb/frameworks/...`，文件必须存在，否则探针 `KNOWLEDGE_MISSING`。含 `<placeholder>` 跳过。

---

## 3. Skill

### 写前四问

1. 已有同职责 skill 吗？有 → 改旧，禁止平行目录。
2. 编排还是编号？编排只持 `flow*.yaml` + 可选 `run_*.py`。编号：`SKILL.md` + `references/{yaml,publish,rules}` + 角色 prompt。
3. 本步有没有必须脚本化的脆弱操作？没有 → 写「本 skill **无** `scripts/`」，磁盘不得有 `.py`。
4. 进哪条 flow？不进 flow 的目录是预留/残留，检时报 P1 `ORPHAN_SKILL`。

### 骨架

```text
---
name: <kebab>-skill
description: 第三人称。写清 WHAT + WHEN + 触发词。
---
# <name>
边界（做 / 不做）
调用
执行（只跑 scripts/，禁止读脚本源码）
禁止
```

### publish 与角色卡格式

- `references/publish/*.md` 是交付骨架：标题、章节、表头和占位符须与实际产物一致；复制原文后追加的产物只给追加骨架，不虚构整篇。业务规则与写入步骤放 `rules`，不写入 publish。
- `agents/*.md` 至少包含 `## 角色`、`## 标准 Prompt 模板`、`## 收尾硬卡`。模板列注入的身份、输入和输出，标明只读与可写范围；收尾硬卡说明越权、缺依据和交卷要求。无落盘任务明确写只读与返回内容。
- Prompt 路径由主 Agent 按 YAML 展开并注入；角色卡不自探目录，不重复 `publish` 骨架或 `rules` 的产物规则。输出路径或输出字段缺失时不宣称完成。

- `name` 小写字母/数字/连字符。描述含触发词。
- `description` 精简、能看懂。字面见 `SK_PLAIN`。禁止往各 skill 描述里贴 §0 口号。
- 参数缺省读 `run/change.yaml`。能判定则禁止反问。
- `py -3` 路径必须指向本 skill `scripts/` 且文件存在。跑数编号 skill（交卷 / 编译）：yaml 的 publish / rules 可为 `null`；`py -3` 指向 `scripts/` 且本 skill `scripts/` 无同名，不算 `OLD_ENTRY`。
- yaml 的 `publish` / `rules` / `extract` 相对本 skill 根，必须真实存在；`null` 跳过。
- `flow.yaml` 的 `skill:` 必须在该阶段目录找得到。
- 子步骤执行模式只认该阶段 `flow.yaml` / `flow-<lane>.yaml` 中对应 phase 的 `runner`。命令、`SKILL.md`、Todo 严禁自造，也不另写一套用法。
- 编号 skill 禁止把裸 `architect.md` 当 prompt（`delta-architect.md` 等带前缀的除外）。
- 目录名含 `validation` 且以 `-skill` 结尾 → P0。
- 废弃入口不得进 yaml：`1-blueprint-module-skill`、`1-blueprint-define-config-skill`。

现行阶段只认：`brief` / `contract` / `blueprint` / `land-source` / `replay-table` / `accept-build`。必须存在的文件以探针 `_REQUIRED_*` 与各 `flow.yaml` 为准，禁止在本文件再抄一份目录树。

### 不合格

| 码 | 级 | 何时 |
| --- | --- | --- |
| `SK_NO_ANALYSIS` | P0 | 未回答四问就新建；或改写 rules / 知识库 / 编号 `SKILL.md` 未逐句报判据、写 rules 未答「为何不是判据 1」 |
| `SK_DUP` | P0 | 与已有 skill 同职责另开目录 |
| `SK_ENTRY` | P0 | `SKILL.md` 的 `py -3` 指向不存在文件，或仍指 `tools/` 而 `scripts/` 已有同名（`OLD_ENTRY`） |
| `SK_NO_SCRIPTS` | P0 | 写了「无 scripts/」但磁盘有 `.py` |
| `SK_YAML` | P0 | yaml 引用的 publish/rules/extract 不存在 |
| `SK_FLOW` | P0 | flow 的 `skill:` 找不到 |
| `ORPHAN_SKILL` | P1 | 目录在、未进 flow |
| `ROLE_BARE` | P1 | 注入裸 `architect.md` |
| `SK_SLOT_KB` / `SK_SLOT_RULES` / `SK_SLOT_AGENT` / `SK_SLOT_SKILL` | P1 | 内容长错槽，见 §1 |
| `SK_CLONE` | P1 | rules 克隆，见 §1 |
| `SK_PLAIN` | P1 | `SKILL.md` 的 `description` 去空白 ≥200 字（不精简），或整段无汉字（看不懂）。探针机械化，默认只报不阻断 |

---

## 4. 脚本

脚本写在**对应 skill 的 `scripts/`**。Python 入口须兼容 Windows 与 macOS：分别使用 `py -3` 与 `python3`，脚本调用 Python 子进程使用当前解释器。

### 跨平台路径与脚本

- 新增或修改的通用路径与脚本须兼容 Windows 和 macOS；用平台路径 API 拼接，不硬编码分隔符、盘符或用户目录。
- 产物相对路径统一使用 `/`；读取外部或旧路径时兼容 `\` 和 `/`，匹配前规范化。
- 子进程使用参数数组；平台专用命令明确分支，路径含空格或中文仍可用。
- 路径相关改动测试两种分隔符及实际运行平台；另一平台未实测须注明。
- 输出编码：命令行脚本的 stdout / stderr 统一 UTF-8，Windows 与 macOS 同规则（Windows 控制台默认 GBK 必须显式 UTF-8）。脚本入口先 `sys.stdout.reconfigure(encoding="utf-8")`（stderr 同）；子进程经 `PYTHONIOENCODING=utf-8` / `PYTHONUTF8=1` 传递；调用方按 UTF-8 解码，禁止按系统默认编码读回。

| 谁 | 落点 | 禁止 |
| --- | --- | --- |
| 编号 skill | `tool-*` / `tpl-*-script-*` / `_*.py` / `test_*.py` | `scripts/` 再留同名 |
| 编排 skill | 仅 `run_*.py` | 代写编号 skill 的探针 |
| 声明无 scripts/ | 不得有 `scripts/*.py` | 塞别人的脚本 |

### 公共脚本命名与分组

- 公共脚本统一 `tool-common-<域>-<动作>.py`，域即分组：`phase` / `gate` / `stage` / `lane` / `analysis` / `knowledge` / `rework` / `report` 等。
- 已有脚本保持现有名字与位置，不改名、不迁子目录；新增脚本沿用前缀。`common/` 下已有 `analysis/`、`phase_gates/` 保留。
- 物理迁移（改名或建子目录）属独立治理项：先盘点全部引用、保留兼容入口、分批验证；禁止顺手迁移。
- `test_tool_common_*.py` 与 `*_lib.py` 随脚本同目录，不单独归组。

### 写前四问

1. 已有同名 / 同职责脚本吗？`tools/` 旧探针应删，不该再写一份。
2. 输入输出是否只认 yaml / 命令行，有没有把麻将口径写进脚本？
3. 测试是否 `test_<脚本名>.py`、先失败再实现？
4. 头注释是否有 `@xc.asset` / `@purpose` / 用法？

### 不合格

| 码 | 级 | 何时 |
| --- | --- | --- |
| `SC_NO_ANALYSIS` | P0 | 未回答四问就落盘 |
| `OLD_PROBE` | P0 | skill 已有 `tool-*`/`tpl-*`，`tools/` 仍留同名 |
| `OLD_ENTRY` | P0 | `SKILL.md` 仍调 `tools/`，`scripts/` 已有同名 |
| `SC_DUP` | P0 | 两处同名入口 |
| `SC_MAHJONG` | P0 | 治理/横切脚本写入玩法口径 |
| `SC_NO_TEST` | P1 | 新 `tool-*` 没有 `test_*.py` |
| `DUP_LOGIC_EXACT` | P0 | 同一函数体（含常量）在 ≥2 个文件各写一遍 |
| `DUP_LOGIC_SHAPE` | P1 | 仅改名/改常量、结构相同的函数，需人工确认是否同职责 |

### 单一实现（强制）

同一条判定（分层、编号、字段归属、复用判断等）只允许**一处实现**；其余位置改为调用/读取该实现产出的规划文件（如 `runtime/proto_plan.yaml`）。禁止在每个闸门各写一遍。

```text
py -3 <技能包根>/skills/playline/governance-svr/scripts/tool-gr-check-duplicate-logic.py --root skills --gate
```

- 存量重复登记在 `references/yaml/duplicate_logic_baseline.yaml` 的 `allow_funcs`，**只减不增**。
- 新增重复一律收敛：同职责合并为一处；确属不同职责写 `allow` 配对并注明理由。

skill 内有 `tpl-*` / 完整 `tool-*` **合格**，不再要求迁去 `template/` 或 `tools/`。

---

## 5. 探针不扫什么

不扫 `kb/template`、G1–G10、线上代码；脚本引用检查包含 commands。
知识库正文互指只扫 `frameworks/server/<project_profile>/base/**/*.md`，不扫 `spec-format.md` / `spec-index.md` / `README.md`。
不调用 `tool-common-check-asset-layout.py` / `tool-common-check-profile-boundary.py`。

---

## 6. 生成质量补充（流程优化前三问）

1. **先基线后优化（按实际覆盖阶段）**
   - **有效基线**：同一需求、模型、环境，且**同起点 phase / 同输入产物**；只认目标阶段已完整跑完、指标可得的运行。
   - **指标按阶段**：`耗时` / `返工` / `Token` 全阶段可记；`编译轮次` 只在 land-source / accept-build 等会编译的阶段要求；未进入的阶段记 `N/A`，禁止为补基线跑下游。
   - **不完整运行不算基线**：上次只跑到一半、中断、未产出阶段结果或缺少关键指标，不算该阶段有效基线；不要求事后补造数据，也不要求为补基线重跑下游。
   - **无有效基线时**：允许继续做缺陷修复 / 验证并进入主线，但**不得宣称“优化”**；必须记录 `baseline_status: partial|missing`、缺失指标写 `N/A` 及原因。要给出优化结论时，才用旧版本在同起点补一轮完整基线。
   - **落盘**：用 `scripts/common/tool-common-perf-stats.py` 汇总到 `runtime/perf_stats.json`；`unavailable` 不等于 0，不参与比较。记录粒度为 `stage + step`；`stage-run mark/fail` 自动写，`phase-gate` 失败兜底写。
2. **先根因后加 Agent/Prompt/闸门**：同一条代码错误按需求/契约/详设/代码/测试/infra 归类；根因在上游时，禁止用重试或加闸门掩盖。
3. **不重复造层**：新增规范或权威前先查现有权威与职责，优先完善已有内容；现有内容能表达时禁止另立权威。确需新增须说明现有内容为何不能承接及与既有权威的边界。已有账本、名册、绑定、详设字段能表达时，禁止另建 `req/*.yaml`、`ou/*.yaml` 或第二套契约；先扩现有字段。
4. **无 oracle 不加硬闸门**：验收用例先做映射和报告；有可执行判定后再升级为阻断。
5. **同职责先优化**：已有功能相似时先改现有实现或补参数，禁止盲目重构、改名、拆目录；必须保留既有产物兼容。
6. **范围按项目现状**：当前只覆盖麻将/字牌；扑克/牌类先做单玩法 proof，再决定抽 Policy；不得先改命名和代码拆分。
7. **结算不新增 hld_settle**：结算公式、支付、零和留在 brief 与 blueprint server；客户端不需要该 HLD，禁止为通用性硬造一层。
8. **验收不是硬编码用例**：dd/spec 写可判定规则和动态引用（config/registry/state），不写死具体牌局/分数；执行层以后按玩法提供 oracle。

## 阶段单向（禁止读下游产物）

- 任一阶段只能读本阶段与其上游（brief → contract → blueprint → land-source → replay-table → accept-build）。
- skill / 脚本禁止以路径方式读取下游阶段目录；下游校验由下游阶段调用。
- 跨阶段能力必须参数化（如 `--checks` / `--out` / `--verify-dir`），由调用方显式传入；缺省只读本阶段。
- 路径常量（映射表里的下游路径）不算读取；禁止隐式读取下游文件。
- 探针：`py -3 <技能包根>/scripts/common/tool-common-check-stage-direction.py --gate`
