<!--
@xc.asset id: fw-meta-rule-layering
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: class-rule vs gate-probe layering (anti-bloat)
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 规则分层（一类规则 vs 闸口探针）

> **OpenCode / xc-flow 事实源**：落在本 `meta/`，由 AGENTS §3.5 索引挂载；**不**进 `.cursor/rules`，**不**把细则堆进 AGENTS / skill 热路径。
> 硬约束条目号见 [fw-meta-global-hard-constraints.md](fw-meta-global-hard-constraints.md) **HC-G5**。
> 麻将**业务主题**分类仍见 [fw-meta-rule-class-map.md](fw-meta-rule-class-map.md)（CFG/FAN…）；本文件只管「规则怎么写、闸口怎么拦」。

## 1. 两面分工

| 面 | 写什么 | 落点 | 禁止 |
| --- | --- | --- | --- |
| **规则面（一类）** | 可迁移的禁止/允许/正确做法；回答「未知符号时怎么办」 | `meta/HC-*`、`mahs/*-short`、各 stage `template/.../rules/` | 为单个符号单开「规则级」长文；在 AGENTS/skill 复述探针名单 |
| **探针面（闸口）** | 已复现、低误报、可确定性检测的高频形；**不全覆盖**一类 | `template/.../code-implement/scripts/server/gate-g*.py` 错误码 | 把探针名单当成规则全集；为每个符号新开一类错误码前缀 |

**标准句**：Skill/短卡回答「这类错为什么错、正确做法是什么」；闸口回答「这类错里，我们已经能稳定抓住哪些形」。

## 2. 防膨胀纪律（新增时强制）

1. **先归类**：复盘 bug → 先并入已有一类（下表 `RC-*`）；没有再开一类。
2. **一类一短卡锚点**：规则正文进对应 `*-short` / stage `rules/`；本表只留索引行。
3. **探针挂一类码**：优先复用一类错误码（消息里点名符号）；慎开新码。名单可随复盘增补，须在 gate 注释写「探针/可增补」。
4. **热路径一行**：skill / agent Prompt 只写 `见 HC-G5` / `见 RC-xxx` + 至多一行；细则读短卡。
4b. **热路径体积（核心 · HC-G5）**：`*-short.md` ≤100 行；超限把表/正例/长清单迁 `*-full.md`（不进 `domain_cards`）。`SKILL.md` ≤400；stage `rules/` ≤350。探针 `PC-PIPE-03`。
5. **AGENTS 只挂索引**：增删一类 → 改本表 + 短卡 + gate；**不必**改 AGENTS 正文（除非换 meta 路径）。
6. **上游勿绑探针**：design/task 验收写一类口径，不写死「必须出现某 G8 符号名」。

### 2.1 一类禁绑玩法实例（强制 · HC-G6）

改短卡 / 加 `RC-*` / 改闸门 / 改 skill 一行时自检：

| 问 | 通过 | 失败（须重写） |
| --- | --- | --- |
| 换一个从未写过的玩法（如贵阳捉鸡）是否仍适用？ | 适用 | 只对定缺/血战/…成立 |
| 主语是结构还是玩法阶段/API？ | 坐标系、分层、序、钩子、编码 | 「定缺阶段必须…」「IsDingQueMah 必须…」当一类主语 |
| 闸门如何触发？ | 结构形（`+1`、`AddNext`、SPEC 声明→Judge）或「hld/design **已出现**某结构再验」 | 唯一触发条件=某玩法专有符号 |
| 玩法词出现在哪？ | 反例一句 / 探针命中形注释 | 短卡标题、RC 摘要主语、skill 热路径 |

**标准句**：一类回答「未知玩法时怎么做」；玩法事实只在 `xtemp/<module>/` SPEC·design·task。
复盘个案 → **抽模式**进短卡 → 探针只抓可稳定形；**禁止**「每出一个玩法加一类/改 skill」。

## 3. 已收敛一类（索引 · 保持短）

| ID | 一类规则（摘要） | 探针码（可增补） | 短卡 / rules |
| --- | --- | --- | --- |
| **RC-API-ARITY** | 禁臆造框架宏/API 元数；先核声明；AutoProperty 无参保持无参；相对座只用已声明 API，其余手算 | `G8_FRAME_API_BAD_ARITY` | `fw-mah-api-signatures-short` §6 |
| **RC-PROTO-OUTLET** | 出口跟 Msg proto 层；系列袋 common 默认 Fill+Send（`virtual`）；允许玩法差异 override；禁 LOG 虚桥独装 | `G3_PROTO_OUTLET_LAYER` / `G3_PROTO_OUTLET_NOT_VIRTUAL` | `fw-mah-context-short` §7 |
| **RC-HDR-CPP** | 空 stub 头源同步；`override` 仅对父虚；父 `=delete`/非虚禁写 | `G8_HDR_CPP_DECL_MISMATCH` | `fw-mah-inherit-priority-short` §2 · fantype-short |
| **RC-POWER-LAYER** | 权限在各动作 Judge；禁 Action 裁权/自造孤儿钩子；**SPEC 声明的**单动作限制必须进对应 `Judge`，禁用 Play/Hu 替代；无 SPEC 不脑补（例：态/花色→碰杠吃）；**胡权发权进 `TestHu`**，禁把缺门/资质塞进 `CheckHu` | `G10_ACTION_*`；**G6** `G6_HU_POWER_IN_CHECKHU`；详设：SPEC→Judge 覆盖探针 | `fw-mah-step-types-short` §3.1 |
| **RC-FAN-WELD** | 扩展 Params / DuoXiang / 工厂路径等焊装一类；**发权工厂进 `TestHu`**（仅 ② `CheckHu` 不够）；**胡资格门 vs 番型谓词**；**展示向叠乘必须番型化**（经 `fan_ids` 展示 → 枚举+`AddFan`；禁结算旁路；多档遵守一行一倍率）；**番 ID 落本系列登记段且前缀对齐**；**互斥表与 TestFan 同轨**（只登记声明冲突组 + `CanCon`；禁脚手架基础两两全家桶）；**多响禁 `SetDuoXiang(false)`**（单响才 MISSING） | `G6_*`（含 `G6_HU_NEW_FAN_PARAMS` / `G6_HU_POWER_IN_CHECKHU` / `G6_FAN_ELIGIBILITY_IN_ISFAN` / `G6_FAN_DISPLAY_BYPASS` / `G6_FAN_BASE_MUTEX_BUCKET` / `G6_FAN_MUTEX_TABLE_DEAD` / `G6_DUO_XIANG_FORBIDDEN` / `G6_DUO_XIANG_MISSING`）；hld `DA_FAN_DISPLAY_BYPASS` / `DA_FAN_ID_SEGMENT` | `fw-mah-algorithm-short` · fantype-short §6·§9 · `fw-mah-fan` §2.1 · `tpl-da-rule-01` §6 |
| **RC-HAND-STAGE-ORDER** | **手牌依赖阶段**必须晚于手牌权威下发（默认 `MsgTakeFirst`）；§5 三处同序（例：换张/选花色等） | hld 闸口：手牌依赖 Msg 出现在 TakeFirst 之前则 FAIL | `fw-mah-flow` §3 · HC-A6 · `tpl-da-rule-01-overview` §5 |
| **RC-CFG-ATOMIC** | 配置禁死占位（裸 `flag`）；可独立多步检查一查一 key，禁 opaque 口径枚举；**LoadBoxJsonConfig 须 contains hld §3.1 每个 JSON key**（Init 默认 ≠ JSON 消费） | hld 闸口：`tool-da-check-hld-md`（MsgGameConfig 禁 `flag`）；**G5** `G5_JSON_KEY_MISSING` | `fw-mah-config` §6 · HC-A7 · `tpl-da-rule-01-overview` §3 · data-config-short §3 · logic-short §1 |
| **RC-PROTO-SHELL** | 玩法空壳仅 FIRST/LAST（NONE 无 protobuf3 旁注；FIRST/LAST 旁注「起始/结束标记，不实际发送」）；禁 `Msg*Stub`/空壳 import 父协议；有 payload 才 import+复用父类型 | `PROTO_STUB_MSG` / `EMPTY_SHELL_IMPORT` / `EMPTY_LML_USE` / `PLAY_SHELL_XYID_STYLE` | `fw-mah-proto-short` §0/§1.1 · HC-A8 |
| **RC-ENDGAME-ROUND** | `MsgEndGame`=当局结束尾包；Result 内结算袋→EndGame；定庄在开局 Zhuang；禁挂中途胡/伪整场/局末轮庄 | hld 闸口：`tool-da-check-hld-md`（尾包序 / 开局 Zhuang / mid-hu） | `fw-mah-flow` §4 · HC-A9 · step-types-short |
| **RC-SETTLE-ASSEMBLE** | **局终分项独立 + 总分封顶一次**：分项只落 Data 明细；加总后再 `min(总分, 底分×max_mult)`；一次 `SetWinLost`。`CalcFanPoint`/`TestFan`=番倍钳制≠总分 cap。禁分项 `AddWinLost`/`SetWinLost`、禁分项各自封顶、禁先 `SetWinLost` 再加分项 | `G8_SETTLE_ITEM_ADDS_WINLOST` / `G8_SETTLE_CAP_THEN_ADD` | `fw-mah-settle` §4 · common-mistakes · `tpl-dd-rule-01` §15 |
| **RC-SETTLE-AXIS** | **冻结轴 × 结算副作用**：hld/spec 已声明某分项在该轴下不成立时，落地必须显式分支；禁把单响/单终局路径写成无条件。无轴声明不触发 | `G6_SETTLE_AXIS_NO_BRANCH` | `fw-mah-settle` §5 · common-mistakes |
| **RC-TILE-SUIT** | **花色坐标系唯一**：`GetSuit`/`mah/MAH_DIVIDED` 已是框架 suit ID；与存储/协议 suit 直接 `==`；禁平行 `+1` 换算；派生比较须钉编码公式 | `G8_SUIT_OFF_BY_ONE`；详设/任务：mah↔suit 比较钉 `GetSuit`/`MAH_DIVIDED` | `fw-mah-tile-encode-short` §3 · data-config §2.2 |
| **RC-STEP-IDENTITY** | **③新建阶段**：`public Step`（非误挂 Hu/Play）；`GameStateEx` 以 `Init` 为哨兵、首阶段 **`Init+1`** 唯一枚举 + `GetStateEnum`/`GetStateName` + `Step::Execute` 起手 + `OnRelink` + Context Relink；禁用 `kGameStateNone` / 把 Init 当业务 state；**`GetStateName` 走名表**（禁写死字面量；名表 `[0]=""`）；**Relink 场景身份**：有独立 Recommend/Submit/Result 须自有 `MsgRelinkOn*` + 一次 `SendScene`；禁委托 TakeFirst/Action 再拆包；D 类中态不替代固定阶段场景 | `G8_NEW_STEP_NO_STATE` / `G8_NEW_STEP_NO_RELINK` / `G8_NEW_STEP_HARDCODE_NAME` / `G8_STEP_EX_NAME_NO_SENTINEL` / `G8_RELINK_DELEGATE_OTHER` / `G8_RELINK_UNPACK_THEN_SCENE` | `fw-mah-step-types-short` §1.3 · `fw-mah-mid-state-short` |
| **RC-DATA-RESET-OFFLINE** | `AutoPropertyBySeat` 禁 `clear(seat)`；`ResetOffline`=重连入口只转基类，禁清局内规则态/中态/结算中间量（清零在 `ResetRound`） | `G8_MAP_CLEAR_SEAT` | `fw-mah-data-config-short` §2.0b |

> 增一类：本表加一行 → 短卡写正文 → gate 加探针（可选）→ [fw-meta-change-propagation.md](fw-meta-change-propagation.md) 扫同步点。
> **不要**把 CI README 缺陷表当规则正文；该表左列应是缺陷模式（一类），右列探针码。

## 4. 与现有模块关系

| 模块 | 关系 |
| --- | --- |
| `fw-meta-global-hard-constraints` | **HC-G5** 强制遵守本分层 |
| `fw-meta-rule-class-map` | 业务主题（CFG/FAN…）地图；本文件是「写法/拦法」分层 |
| stage `template/.../rules/` | 该阶段人读/闸门细则；引用 `RC-*` / 短卡，不复制探针名单 |
| `.opencode/skills/*` | 编排壳；热路径见 HC-G5，不堆符号级禁令 |
