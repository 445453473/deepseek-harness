<!--
@xc.asset id: fw-meta-global-hard-constraints
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: global hard constraints
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 全局硬约束速查（3-design-arch → 6-code-implement）

> **单一事实源**：概要设计及以后跨 skill / agent / 短卡反复出现的数值与禁令只在此定义。
> 其它文档引用条目号（如 `HC-I1`），禁止另写第三套数字。
> **不含** 1-spec-clarify / 2-spec-check。
> **client lane**：仍预留，本表不改变其占位策略。

## 分类前缀

| 前缀 | 阶段 |
| --- | --- |
| `HC-A*` | 3-design-arch |
| `HC-D*` | 4-design-detail |
| `HC-T*` | 5-task |
| `HC-I*` | 6-code-implement（弱模型写码） |
| `HC-G*` | 跨 3～6 通用 |

---

## HC-G 通用

| ID | 约束 |
| --- | --- |
| **HC-G1** | 解释器一律 `py -3 …`；禁止裸 `python` / `python3` |
| **HC-G2** | 禁止伪造未落地节点；client 写码 skill / testcase 未落地时不得假装执行 |
| **HC-G3** | 编排壳（command/skill）不写 profile 业务口径；口径在 `template/` + `frameworks/` |
| **HC-G4** | 麻将规则主题分类与 delta/spec 对齐（见 [fw-meta-rule-class-map.md](fw-meta-rule-class-map.md)）；改分类名须同步 map |
| **HC-G5** | **规则分层 + 热路径体积（核心）**：一类规则进短卡/`meta`；闸口只挂可增补探针；skill/AGENTS 热路径禁堆符号名单（见 [fw-meta-rule-layering.md](fw-meta-rule-layering.md)）。**体积预算**：`*-short.md` ≤**100** 行（超限 P1，细则进同目录 `*-full.md`，**禁止**挂进 `domain_cards`）；`SKILL.md` ≤**400**（P2）；stage `template/.../rules/` ≤**350**（P2）。探针：`PC-PIPE-03`。 |
| **HC-G6** | **一类禁绑玩法实例**：短卡/`RC-*`/闸门触发条件/skill 热路径写**可迁移模式**（结构：坐标系、分层、序、钩子）；玩法名/阶段名/特有 API（定缺、捉鸡、某 `IsXxxMah`）只作反例或探针命中形，**禁止**当一类主语或唯一触发条件。复盘新 bug → 先抽模式并入已有 `RC-*`，勿为每个玩法新开一类（细则见 rule-layering §2.1） |

---

## HC-A 概要设计

| ID | 约束 |
| --- | --- |
| **HC-A1** | 只写双端公共契约；不写单端实现（Logic/Step 路径、FGUI、①②③ 模块清单） |
| **HC-A2** | 不改 `spec_*.md` / `spec_index.md` |
| **HC-A3** | 默认禁止读 `xcodeDev/` 业务实现（rules 显式要求除外）；PB 同步仅写 `**/protocol/*.proto` |
| **HC-A4** | Phase A 按规则主题并行 delta；Phase B 单 Agent：脚手架 → PB → hld |
| **HC-A5** | `series` / `game` / `mode` 不确定 ⇒ 问用户，禁止猜名 |
| **HC-A6** | **手牌依赖阶段序**：凡「从已发手牌选牌/选花色」的阶段必须晚于手牌权威下发（默认 `MsgTakeFirst`）；§5.1/5.2/5.3 同序。一类见 `fw-mah-flow` §3 / `RC-HAND-STAGE-ORDER`（HC-G6：阶段名随 SPEC） |
| **HC-A7** | **配置字段纪律**：`MsgGameConfig`/创房 JSON 禁止无业务语义的裸 `flag`/`reserved`；可独立开关的多步检查一查一 key（禁 opaque 口径枚举）。一类见 `fw-mah-config` §6 |
| **HC-A8** | **协议空壳/继承链**：`mah_frame ← common_game ← 玩法`（父←子）；父不依赖子。玩法无独有袋时仅 FIRST/LAST（NONE 无 protobuf3 旁注；FIRST/LAST 旁注「起始/结束标记，不实际发送」），禁 import 父协议凑数与 `Msg*Stub`。有 payload 才 import 并复用父类型。见 `fw-mah-proto-short` §0/§1.1 |
| **HC-A9** | **当局/整场/EndGame**：`MsgEndGame`=当局（牌局）结束**尾包**（`Result` 内：结算袋 → EndGame）；胡事件=`MsgHuEx`≠当局结束；禁把 EndGame 当整场专用或挂中途胡；定庄=`ZhuangStep` 开局链（禁局末轮庄阶段）。续打/终局口径抄 hld（`fw-mah-flow` §4、step-types-short；HC-G6） |

---

## HC-D 详细设计

| ID | 约束 |
| --- | --- |
| **HC-D1** | `design_server.md` = 薄模块索引；消息/Config/Step 全表不进 L0 |
| **HC-D2** | 清单/FN 落 `design/server/M-*.md`；hld 自相矛盾 ⇒ blocked 回 3 |
| **HC-D3** | client 侧保持预留占位，不在本阶段假装完成客户端实现设计闭环 |
| **HC-D4** | 禁止贴短卡全文；禁止完整 C++；禁止客户端抄服务端实现路径 |

---

## HC-T 任务拆分

| ID | 约束 |
| --- | --- |
| **HC-T1** | 完成标准 ≤5 条 / ≤180 字；覆盖 ≤5 |
| **HC-T2** | 主路径+契约+焊装=P0；规则分支/边角=P1；密集域禁止全 P0 |
| **HC-T3** | Step 契约卡须 `depends` Context（如 T020）；禁止空 depends 乱挂 |
| **HC-T4** | 验收文案引用短卡 **id**（`*-short`），不贴短卡正文 |

---

## HC-I 写码（弱模型）

| ID | 约束 |
| --- | --- |
| **HC-I1** | `must_read` ≤ **4**（ctx + `.bp.md` 摘录为主；禁止整本蓝本 cpp） |
| **HC-I2** | `domain_cards` ≤ **2**，且仅为 `base/mahs/*-short`；禁挂 `*-full.md`（含同目录详版与历史 `mahs/full/*`） |
| **HC-I3** | `budget.max_tokens_hint` ≤ **6000**（软提示；靠摘录/拒派硬控） |
| **HC-I4** | 胖卡拒派：`acceptance>5` / `may_edit>2` / goal 过长 / `IsFanType*>3` → `dispatch_ready=false`，先拆再派 |
| **HC-I5** | 禁止读整本 hld/design/task；只读任务卡锚点与 must_read 清单 |
| **HC-I6** | 非标代码优先整文件 `rewrite`，避免弱模型局部 patch 语义破碎 |
| **HC-I7** | 短卡 id 一律 `kebab-case` + `-short` 后缀（详版在 `full/*-full`） |

---

## 引用约定

- skill / process / agent Prompt：写 `见 HC-Ix` 即可；热路径允许保留**一行**复述，禁止第二套数字。
- 麻将能力边界仍以 `base/<主题>.md` 为准；本表只管**流程硬约束**，不管番型/牌张细则正文。
