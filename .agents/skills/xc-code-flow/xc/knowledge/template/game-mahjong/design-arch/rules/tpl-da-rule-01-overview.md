<!--
@xc.asset id: tpl-da-rule-01-overview
@layer: tpl
@stage: da
@profile: game-mahjong
@purpose: tpl-da-rule-01-overview
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# hld.md 概要设计规则（通用麻将 · 七章）

> 产出 `hld.md` + **系列/玩法 `.proto`（作者态）**。
> 章节结构对齐「川麻概要设计模版示例」：§1～§7。
> 默认 **禁止读 `xcodeDev/`**（同步进 code_root 仅允许写 `**/protocol/*.proto`）（**HC-A3**）。
> 基线在 `knowledge/frameworks/server/game-mahjong/{base,meta}/`；写法硬卡 `base/mahs/fw-mah-proto-short.md`。
> 规则主题对照：[meta/fw-meta-rule-class-map.md](../../../../frameworks/server/game-mahjong/meta/fw-meta-rule-class-map.md)；硬约束：[meta/fw-meta-global-hard-constraints.md](../../../../frameworks/server/game-mahjong/meta/fw-meta-global-hard-constraints.md)（`HC-A*`）。

## 规则目标

- **本阶段 = 双端公共契约**（逻辑服 + 客户端都要依赖的约定），**不是**单端实现设计
  - 必须定清：基础牌张、双方共用的 **PB/消息/XYID**、创房与规则 **配置 key**、打牌主流程、番型互斥叠加、数据源分工、错误码、玩法 key
  - **禁止**写入：Logic/Step/Algorithm 类路径、客户端 FGUI 控件树、①②③ 模块增量清单（留给 `4-design-detail --lane`）
- 契约 = mah_frame（不可改）+ game_simple（拷贝）+ 相对增量
- Phase A 分类并行；**Phase B 一个 Agent**：ID 登记 → **空工程脚手架** → **再**协议/PB 落盘 → 组装 hld
- **`.proto` 作者态在本阶段完成**；详细设计/task/implement 只消费与同步，禁止从零再写契约级 proto
- **§4.2.3 专属 proto 必须贴正文**（与落盘文件一致）；①② 只引用或贴 diff
- frameworks `base/`·`meta/` **只作能力对照**；写法以 `fw-mah-proto-short` 为准

## 消费 frameworks（对照口径）

对照 `knowledge/frameworks/server/game-mahjong/base/<类>.md` 与对应 `spec_*`，中间件统一四栏：

| 需求编号 | 基线项 | 判定 | 说明 | 协议影响 |
| --- | --- | --- | --- | --- |

- **复用**：基线已有，契约只引用
- **调整**：同字段/同消息，取值或语义相对 simple 变（不是改 mah_frame）
- **新增**：基线没有
- **协议影响**：无 | 扩展现有 message | 新专属 XYID（仅建议；号段由协议合并分配）

协议判定顺序见 `base/fw-mah-protocol.md` §3；摸打碰杠胡禁止专属段同义重造。
禁止读 `xcodeDev/`。

## 生成顺序

### Phase A（并行）

| doc | base | spec | 输出 |
| --- | --- | --- | --- |
| delta-config | `base/fw-mah-config.md` | `spec_config.md` | `runtime/delta_config.md` |
| delta-rule | `base/fw-mah-rule.md` | `spec_basic.md` | `runtime/delta_rule.md` |
| delta-flow | `base/fw-mah-flow.md` | `spec_flow.md` | `runtime/delta_flow.md` |
| delta-play | `base/fw-mah-play.md` | `spec_play.md` | `runtime/delta_play.md` |
| delta-fan | `base/fw-mah-fan.md` | `spec_fan.md` | `runtime/delta_fan.md` |
| delta-hu | `base/fw-mah-hu.md` | `spec_hu.md` | `runtime/delta_hu.md` |
| delta-settle | `base/fw-mah-settle.md` | `spec_settle.md` | `runtime/delta_settle.md` |

模板：`extract-spec/delta/tpl-da-xspec-delta-index.md` + `publish/delta/tpl-da-pub-delta-index.md`。只写中间件。

### Phase B（串行 · 单 Agent）

`framework-arch` **一次**完成（见 `extract-spec/tpl-da-xspec-01-shared-contract.md`）：

同一 Phase B Agent **一并**完成（仍是概要设计，不拆新阶段）。**顺序强制**：

1. **ID 段登记**：`ensure_id_registry.py --series <series> --repo-root <code_root> --apply`
2. **空工程脚手架（先于 PB）**：`scaffold_game.py --mode auto`（见 `scripts/tpl-da-script-scaffold-game.py`）
   - 新系列：`game_simple` → `game_<series>`，`simple_server`→`<game>_server`；跳过 `*.pb.cc/*.pb.h`
   - 已有系列：只拷 `simple_server` → `game_<series>/<game>_server`
   - **未脚手架不得写/同步 PB 进 code_root**
   - **命名/分类不确定 ⇒ 先问用户，禁止猜**（见「空工程确认」）
3. **CMake 工程接入（新建系列强制；可与脚手架同 Agent）**：改 code_root `CMakeLists.txt`（见 `fw-mah-cmake-short`）
4. **部署/fetch 列表**：把本玩法 `version/<game_id>.cpp` 的 id 写入 code_root `tool/active_games.json`；**真实 game_id 落地后必须删除脚手架残留 `version/10000.cpp`**（`simple_server` 的 10000 是其正式 id，保留）
5. **系列 skill 包（若 code_root 使用 glg）**：至少落 `series/<series>/index.md` 骨架
6. **再生成/落盘 PB**：合并 delta「协议影响」→ `xtemp/.../protocol/*.proto`（`fw-mah-proto-short`）→ `validate_proto_artifacts` → **`sync_proto_to_code_root`**
6b. **客户端空工程脚手架（PB 之后、hld 之前）**：`scaffold_client.py`（见 `scripts/tpl-da-script-scaffold-client.py`）
   - 读 `doc/<活动>/game_info.md` frontmatter（`gameId` / `gameName`，`gameName` 已是最终形态如 `XueZhan`）派生 token：`10001→gameId`、`Xxx→gameName`、`xxx→gameName`
   - 拷 `fgui_game_10001`→`fgui_game_<gameId>`、`assets/10001`→`assets/<gameId>`；`Xxx_protocol.ts`→`<gameName>_protocol.ts`
   - **只落占位工程**：`<gameName>_protocol.ts` 内容不动，由 `4-design-detail --lane client` 跑 `protoc-gen-ts_proto` 覆盖
   - `bundle.scaffold_client.enabled != true` ⇒ 跳过，不算未完成
7. 组装 `hld.md`（§1～§7；消息名对齐刚落盘 proto；§4.2.3 贴专属 proto 正文）

勿再拆第二个子 Agent 只写 hld。
**禁止**把协议作者态留给 task T001/T002 或 implement 批次。

### 空工程确认（强制）

脚手架前若下列任一项无法从 `change.yaml` / module / 已有 `src/game_*` **唯一确定**，**停下来请用户输入**，不得自行猜名或猜分类：

| 需确认项 | 含义 | 示例（仅示意，非某玩法必填） |
| --- | --- | --- |
| `series` | 系列目录 key（`game_<series>`） | 品类短码，如 `xxmj` |
| `game` | 玩法 server key（`<game>_server`） | 系列内短变体，如 `std` / `hmj` |
| `mode` / 分类 | `new`（新系列整棵）还是 `existing`（已有系列只加玩法） | `existing` |

确认话术一次问清三项；用户答复后再跑 `ensure_id_registry` / `scaffold_game`。

## 命名规范

- 玩法key（业务）：小驼峰 = module
- **`series` / `game` 分工**：系列已用地域/品类短码时，玩法目录**禁止**再叠 module 全称短码
  - 默认玩法用短变体：`std` / `base` / 用户指定的 2～4 字母码
  - 仅当系列下多玩法需要区分时再用玩法专名；不确定 → **问用户**
- 目录：`game_<series>/<game>_server`；proto / package：`<game>_protocol`（三者同 stem）
- 协议号（`fw-mah-proto-short`）：Phase B 按已登记段；FIRST/LAST 仅边界；**普通协议 `FIRST+1↑`，重连 `floor((LAST-50)/10)*10↑`，两块分开**
- §4.1 消息名与 proto `message` **逐字一致**；落盘前过 `fw-mah-proto-short`「XYID 占号 / 重连完备 / 结算主袋」硬自检
- 创房字段：优先 `base/fw-mah-config.md` snake_case
- **已落盘 proto 字段冻结（强制）**：`protocol/*.proto` 里已有的 `MsgGameConfig` 字段名，重跑本节点 **禁止改名**（含加/去 `is_`、改 snake 分段）。§3.1 JSON key 必须与现字段逐字一致。新增字段才允许新名；新 bool **默认不带 `is_` 前缀**，除非 `fw-mah-config.md` 基线已有该长名（如 `is_guo_shou_hu`）
- **D 类快照袋（强制）**：标准名 `MsgGameState`；禁止另起 `MsgMidState` 等同义袋（`fw-mah-mid-state-short` §2）

## hld 章节规范（七章）

### §1 公共基础信息

- 玩法名、玩法 key、需求来源、需求版本、需求日期
- **需求版本（强制）**：写具体字符串（如 `v1.0` / `spec_index@checked`）；禁止「以 xxx 为准」空话
- **不含**消息冻结表、协议路径长表（协议见 §4）

### §2 基础牌张

- 事实源：`delta_rule` + `spec_basic`
- 必含 §2.1 花色定义、§2.2 牌值与牌墙、§2.3 本玩法取用
- 牌值复用框架宏；写清加入牌墙白名单与总量

### §3 玩法规则配置（配置 key 冻结）

- 事实源：`delta_config.md`
- **§3.1 = 配置 key 冻结表（强制）**：每个创房/规则 JSON 字段；判定列 复用/调整/新增；标明双端用途
- 必含 §3.1 + §3.2 + §3.3；有附属错误码写 §3.4
- **线上 int 枚举（强制 · 闸门）**：proto 含 `score_type`（及换张方向等上线 int）时，§3.2 必须写出 `kXxx=N`（≥2 个赋值）；**禁止**只写「见 `*_define.h`」交差（`DA_SCORE_TYPE_ENUM`）
- 下游逻辑详细设计 Config 全表 **必须覆盖 §3.1 每一个 key**
- **默认值权威（强制）**：§3.1「默认」列若写「兜底」，说明列须标明权威来源（`产品拍板` / `创房确认表` / `工程默认`）；禁止无出处的静默兜底
- **配置字段纪律（强制 · 一类 · HC-A7）**：禁止裸 `flag`/`reserved` 等无业务语义占位进 §3.1/`MsgGameConfig`；可独立开关的多步检查（如流局三查）**一查一 key**，禁止单一「口径」枚举打包。细则见 `fw-mah-config` §6
- **未决清单（强制）**：正文出现「待确认 / 参数化预留 / 细则待确认」时，必须有独立小节（推荐 `### 3.5 未决与参数化预留`）表格，列至少含：`项` / `出现位置` / `影响` / `下游可否进详设`（`可·带兜底` 或 `否·blocked`）。**禁止**只在冻结行里夹「待确认」却无总表

### §4 协议设计

- **§4.1 消息冻结表（强制）**：本玩法主链路全部消息一行一记（XYID、全限定名、方向、①②③、阶段）；与落盘 proto 一致；冻结后下游不得改名改号
- **Relink 骨架消息（强制）**：只要冻结了任一 `MsgRelinkOn*`，§4.1 **必须另起行**冻结 Relink 嵌套常用骨架（至少）：
  `lml_protocol.MsgPlayerMah`、`MsgOutMah`、`MsgTurnData`（XYID 按 lml；阶段列写「重连」）。
  禁止只在 §5.4.3 叙述、冻结表里缺行。
- §4.2.1 基座：只引用 `lml_protocol`
- §4.2.2 系列公共：无改则引用；有差异贴 diff
- **§4.2.3 玩法专属：必须贴正文**（与 `protocol/<game>_protocol.proto` 一致；可空壳 FIRST/LAST；空壳不 import、禁 `Msg*Stub`，见 `fw-mah-proto-short` §0）
- 行牌中态选型（A/B/C/D/E）+ Relink（OutMah/Power/Lmts[/D-state]）+ Config + 唯一结算主袋：写在 §4 说明或 §5.4.3
- **③阶段 Relink（强制 · RC-STEP-IDENTITY）**：§5.4.3 表若某阶段有独立 Recommend/Submit/Result（或等价固定交互），必须有**自己的** `MsgRelinkOn*` 行；**禁止**把该阶段挂到 `MsgRelinkOnTakeFirst` / `Action` 交差。D 类中态只写离开该阶段后仍残留、且无法从牌面推出的规则态

### §5 打牌完整流程

- 一整局打牌（Start→Zhuang→发牌→行牌→Result 结算袋→EndGame 尾包；续局再开局定庄）
- 事实源：`delta_flow` + `delta_play`（+ hu/settle）
- **delta 不得丢（强制 · 闸门）**：各 `runtime/delta_*.md` 的 `### 不得丢（闸门）` 表（`SPEC | 落点 | 事实`）必须落进对应产物；禁止用 publish 示例 mermaid 覆盖。落点 `§5` / `§5.3` → hld（`check-hld`）；落点 `M-flow` / `M-algorithm` → 详设（`check-design`）。事实含 `score_type` 时落点必须 `§3.2`（`DA_KEEP_LAYER`）。无表不拦（旧 delta）。

- 必含：§5.1 阶段总览、§5.2 迁移总表+分阶段、§5.3 Mermaid `sequenceDiagram` + `autonumber`、§5.4 特殊操作
- 消息全限定名 ⊆ §4.1 冻结表 ∪ lml 骨架
- **§5.1 与 §5.3 必须同语义（强制）**
- **`MsgEndGame` 语义（强制 · HC-A9）**：`MsgEndGame` = **当局（牌局）结束尾包**。胡事件用 `MsgHuEx`（≠当局结束）。`Result` 内序：**结算袋（如 `MsgRoundSettle`）→ `MsgEndGame`（最后）**。禁止把 EndGame 标成「整场大结算专用」；禁止挂在「仅中途胡/胡事件」；禁止 EndGame 早于结算袋。
- **局终分项编排（强制 · RC-SETTLE-ASSEMBLE）**：§5.2 Result / 结算公式：分项独立算明细 → 加总成每座总分 → `max_mult>0` 时一次总分封顶 → 入账。**禁止**分项各自入账或各自封顶。`TestFan`/`CalcFanPoint` 只钳制番倍。细则 `fw-mah-settle` §4。
- **轴例外（强制 · RC-SETTLE-AXIS）**：hld/spec 已声明某分项在冻结轴（多响/单响、续打/即终局）下不成立 → §5.2 须写显式分支；禁止把单响路径写成无条件。细则 `fw-mah-settle` §5。
- **定庄位置（强制 · 基类）**：`ZhuangStep` 在开局链 `Start → Zhuang → Chip → TakeFirst…`；`next_zhuang_type` 在**下一局** Zhuang 消费。禁止把「轮庄/定庄」画成 Result/EndGame 之后的独立阶段。

- **手牌依赖阶段序（强制 · 一类）**：换张/定缺等「选手牌」阶段必须晚于手牌权威下发（默认 `MsgTakeFirst`）。§5.1 总览链、§5.2 迁移表、§5.3 时序图同序；**禁止** `HuanZhang/DingQue → TakeFirst`。细则见 `fw-mah-flow` §3；闸口探针见 `tool-da-check-hld-md`。
- **财神揭晓顺序（强制）**：若启用 `MsgJoker`，§5.3 须相对 `MsgTakeFirst` **显式定序**，§5.1 文案不得与该序矛盾
- **§5.3 行牌分支（强制）**：时序图在行牌 loop 内必须用 `alt`/`else` 画出本玩法启用的响应分支（至少含：**碰** `MsgPungC/S`、**杠** `MsgKongC/S`（含杠后 `MsgTake` 若启用）、**胡** `MsgHuC`→`MsgHuEx`、**过** `MsgCancel`；吃若启用则加 `MsgChowC/S`）。禁止只有摸打/过的「空 loop」
- **可算常数（强制）**：发牌起始墩位、翻财神墩数等影响双端表现的常数，要么在 §5 写清可算口径，要么列入 §3.5 未决表（`否·blocked` 或 `可·带兜底`）；禁止正文「细则待确认」却假装流程已闭合

### §6 番型设计

- 事实源：`delta_fan` + `spec_fan`（+ hu 相关）；分层口径对齐 `base/fw-mah-fan.md` §2
- 必含：§6.1 分层原则、§6.2 基础明细、§6.3 叠加明细、§6.4 互斥/叠加、§6.5 判定顺序与示例
- **计分算法（强制）**：§6.1 须写明——① 先收集全部命中番；② 再按互斥表裁剪/取高；③ 相容者相乘。**禁止**写「基础番型就是互斥取最高 / 唯一基础×Π叠加」。
- **基础 / 叠加入桶（强制 · 与计分正交）**：
  - **叠加番（§6.3）**仅收：① **操作/流程**；或 ② **外部环境**（不能仅凭本座手牌+副露静态推断）。
  - **基础番（§6.2）**收：能从**自身手牌（+副露）**合理推断的牌型/属性/组合番。
  - **禁止**：以「能否相乘」或「线上 InitFanType 桶」把手牌可推断番塞进 §6.3；也禁止把「基础」写成「桶内一律互斥」。互斥明细写 §6.4。落地禁抄脚手架基础段两两 `AddFanFanRep`。
  - §6.1 须钉死算法 + 入桶口径（闸门探针：先全选/全部命中 + 操作/外部/手牌可推断）。
- **一行一倍率番（强制）**：凡 `spec_fan` 中带独立倍数的 `FAN-xxx`（非「识别规则/选取倍数」元条目），§6.2/§6.3 **必须各占一行**；**禁止**用 `FAN-030~041` 这类区间行代替逐条
- 档位矩阵可保留作速查，但矩阵每个单元格须能对应到明细表中的唯一 `FAN-xxx`
- 元规则类（如识别基础/选取牌型倍数）写在 §6.1，不进倍数明细表
- 非倍率开关类（有财必拷响/财神替豪七等）写 §6.4，并引用对应 CFG
- **番型枚举分配（强制 · 本阶段完成）**：§6.2/§6.3「枚举」列须写出 `kFT…=数值`。`N` 必须落在本系列 `id_registry.yaml` fantype 的 **common∪next** 段，且枚举前缀与该段一致（闸门 `DA_FAN_ID_SEGMENT`）。系列同时登记 common+next 时，系列共享判定库不得整表只占 next。`FAN-xxx` = 需求编号。**仅**「客户端不经 `fan_ids`/番表展示」的纯结算因子可填 `—`。**禁止**写「详设分配 / 待分配」。详细设计只消费本表，禁止重分配
- **注册语义（强制 · 薄钉 · RC-FAN-WELD）**：§6.1 须写明——基础番 Path A（`AddFan`+`IsFanType*`）、组合番 Path B（`TestFan` 合成）；有枚举者进 `MsgHuEx.fan_ids`。
  - **展示向叠乘必须番型化（一类）**：凡客户端按 `fan_ids`→番名/动效展示的叠乘项，本阶段必须分配 `kFT…` 并进 `fan_ids`；点数进 `TestFan`。**禁止**用结算旁路乘倍 + `fan_ids` 空 / 附加袋规避。
  - **多档叠乘遵守一行一倍率**：同一叠乘语义多档倍（×2/×4/…）须拆多行、各一枚举；**禁止**一行写多档倍（有 `kFT` 也不过）。
  - **附加袋边界**：`extra_items` 只承载**无**客户端番 ID 映射的结算因子；不得写「附加叠乘一律进扩展袋」。
- 无叠加番时 §6.3 可写「本玩法无叠加番」并保留表头

### §7 数据源相关设计

- §7.1 服务计算 · 客户端展示（规则/番型/听牌等权威数据）
- §7.2 纯客户端计算（排序/动画等 UI）
- 原则：权威状态与结算一律服务端

### 附录 · SPEC 追溯（强制）

- 标题字面：`## 附录 · SPEC 追溯`（或 `### 1.2 SPEC 追溯`）
- 覆盖 `spec_index.md` 全量硬前缀：`CFG` / `BASE` / `FLOW` / `OP` / `FAN` / `HU` / `SETTLE`
- 表列：`编号（可区间）` / `落点章节` / `说明`；允许 `CFG-001~032 → §3.1`
- 闸门按区间展开，未覆盖 ⇒ FAIL

### 契约存在性（强制 · 闸门）

- §3.1 JSON key ↔ 系列 `MsgGameConfig` 字段双向对齐（「固定启用/无缺省开关」可豁免无 proto 字段）
- §5.3 mermaid 中出现的 `Msg*` ⊆ §4.1 冻结表（或 `lml_protocol`/`系列` 全限定名）
- proto 含 `score_type` 的 message 必须进 §4.1；有 mermaid 则图中必须出现（`DA_SCORE_FLOW_SEQ`；freeze ⊇ 时序，禁止只冻不画）
- §4.1 非 lml 消息名 ⊆ `protocol/*.proto`（既有）

## 契约变更约束

- 不得要求修改 mah_frame；禁止专属段重造摸打碰杠胡
- 创房变更同步 §3.1 冻结表；协议变更改 `.proto` 并同步 §4.1 + §4.2.3 + §5
- **禁止**在 hld 写 Logic/Step/客户端控件实现细节

## 生成后自检

- [ ] Phase A 七份 delta 齐全；Phase B 顺序：登记 → 脚手架 → **CMake 接入（新系列）** → PB → **客户端脚手架（6b）** → hld（服务端脚手架在 PB 前，客户端脚手架在 PB 后 hld 前）
- [ ] 空工程 `series`/`game`/`mode` 已唯一确定，或已向用户确认（未猜名）
- [ ] 新系列：`CMakeLists.txt` 已含 `game_<series>` 扫描 + common 源收集 + `add_game_targets`
- [ ] 真实 game_id 已写入 `version/<id>.cpp` + `active_games.json`；脚手架 `version/10000.cpp` 已删（`simple_server` 除外）
- [ ] `scaffold_client.enabled` ⇒ 已落 `client/fgui_game/fgui_game_<gameId>` + `client/assets/<gameId>`；`<gameName>_protocol.ts` 存在（内容占位，留给 4-design-detail client lane）
- [ ] `protocol/*.proto` 通过 `validate_proto_artifacts`；符合 `fw-mah-proto-short` + **`fw-mah-mid-state-short`**；系列 XYID：**普通 `FIRST+1↑` / 重连 `floor((LAST-50)/10)*10↑`**
- [ ] **§1～§7** 齐全；§1 需求版本为具体字符串
- [ ] **§4.1** 非空；含 Relink 骨架 `MsgPlayerMah`/`MsgOutMah`/`MsgTurnData`（若有 RelinkOn*）；消息名与 proto 逐字一致
- [ ] **§4.2.3** 已贴专属 proto 正文（与落盘一致）
- [ ] 无 D 类 UI 需求时**不**默认胖 `MsgGameState`；A 类局终结果进结算袋；行中要展示原因的分带 `score_type`（§3.2 `kXxx=N` + mermaid 画出该袋）；有 Config/D 类则 TakeFirst/Action/SubHu/PlayEnd 凡存在必嵌
- [ ] **§3.1** 非空；判定列齐全；「兜底」带权威出处；无裸 `flag`；多步检查一查一 key（HC-A7）
- [ ] 有「待确认/参数化预留」⇒ **§3.5 未决表**齐全（含下游可否进详设）
- [ ] **§2** 牌墙花色白名单与总量写清
- [ ] **§6** 倍率 FAN 一行一条（多档必拆）；`kFT…=N` 落本系列登记段且前缀对齐；§6.1 含 Path A/B +「展示向叠乘→fan_ids / 禁旁路袋」语义
- [ ] **§5.3** 行牌 alt 含碰/杠/胡/过（吃若启用）；墩位等常数已钉或进未决表
- [ ] **§7** 数据源分工已写
- [ ] **附录 SPEC 追溯**覆盖 spec_index 硬前缀（可用区间）
- [ ] §3.1 key ↔ `MsgGameConfig` 字段对齐；§5.3 Msg ⊆ §4.1；带 `score_type` 的袋 §4.1 ⊇ 时序
- [ ] §5.1/§5.3：开局含 Zhuang；`MsgRoundSettle` 早于 `MsgEndGame`；无局末轮庄阶段；不挂「仅中途胡」；手牌依赖晚于 `MsgTakeFirst`
- [ ] 各 `delta_*.md`「不得丢」表已落进对应 hld 章节（无表则跳过）

- [ ] 未读 xcodeDev 业务实现（协议同步除外）；hld 无单端实现章
- [ ] `check_hld_md` + `validate_proto` exit 0 后才 `mark_phase`（禁 skip）
