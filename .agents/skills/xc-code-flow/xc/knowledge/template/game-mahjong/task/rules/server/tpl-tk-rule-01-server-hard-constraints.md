<!--
@xc.asset id: tpl-tk-rule-01-server-hard-constraints
@layer: tpl
@stage: tk
@profile: game-mahjong
@purpose: tpl-tk-rule-01-server-hard-constraints
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# game-mahjong 服务端任务拆解硬约束（lane=server）

> 供 `task-skill` / extract 阶段强制遵守。
> **验收真相源**：`knowledge/frameworks/server/game-mahjong/base/mahs/*-short.md`（domain_cards）。
> 设计期父类能力见同目录主题分册；写码映射见 `template/game-mahjong/code-implement/`。
> `game_gzmj` 仅为 **oracle（抽检/生成 .bp.md）**，**禁止**在完成标准/约束写「对照 game_gzmj/…/*.cpp」诱读源码。
> **禁止**只按已废弃 `proto-common.md` 语义袋或 design「运行时缓存」误述交差。

## 0. 全模块总则：①用父类 → ②继承重写 → ③最后自建

**对 Logic / Context / Init / Algorithm / FanType / Data / Config / Step / 协议 / define 一律适用**（高于 design/hld 原文）：

| 顺序 | 动作 | 任务验收怎么写 |
| --- | --- | --- |
| ① | **优先用父类**（框架 / `CommonGameXxx` / `lml_protocol` / 已有 define） | stub：`class GameXxx : public CommonGameXxx {}`；协议复用 `lml_protocol.*`；焊装 `CreateStep<父类>` |
| ② | **继承后重写差异** | 仅 design 标明「server 差异覆写」的点；完成标准写清 override 点，禁止整文件复制 |
| ③ | **最后才自己生成** | 新建系列时 common 实装；玩法 proto 真增量；新枚举进 `*_define.h` |

**禁止**：跳过①②直接③（平行全家桶 / common+server 双实装 / 为对称新建空壳 Step / 业务 enum 塞 proto）。

## 0.1b 设计锚点（强制 · 方案 A · 逻辑）

业务实现卡（Hu/Result/Action/Fan/Data/Config/Context/LoadJson 等）**必须**带：

```text
设计锚点: FN-step-hu-03
```

- 锚点对应 `design_server.md` §15 索引与 `design/server/**` 中的 `### FN-…` 块。
- 完成标准从 FN 实现步骤压缩为可勾选短句；**禁止**在任务里发明 design 没有的业务分支。
- 豁免（卡可不写锚点字段）：`id_registry` / `.proto` 同步 / CMake / stub 空派生 / 纯焊装 CreateStep 卡。
- **全量覆盖（闸门硬拦）**：`design/server/M-*.md` 标题中的每个 `FN-*` 必须被至少一张任务卡的「设计锚点 / 完成标准 / goal」引用；漏挂 = `check_fn_coverage` 失败。焊装豁免卡仍可在「设计锚点」挂 InitStep/AddFanType 等 FN 以满足覆盖。
- **锚点进验收（闸门硬拦 · 防假挂）**：卡「设计锚点」含 `Judge`/`Execute`/`TestHu`/`CheckHu`/`CheckIsEndGame`/`DealTimeOutAction` 等关键 FN 时，对应符号或 FN 号须出现在本卡 **完成标准或 goal**（**仅写在「约束」不算**）。契约卡可写「override 声明 Judge」。Context/Fan 批量锚点不按本条逐符号硬拦。
- **Data 派生查询**：`M-data-config` 表「派生查询」方法名须进 Data **契约卡**完成标准/约束；禁止只在下游 Step 卡第一次出现。
- **mah↔suit 编码（RC-TILE-SUIT / HC-G6）**：`server_data.cpp` 实现卡若验收「牌面花色 == 存储/协议 suit」，须钉 `GetSuit` 或 `mah/MAH_DIVIDED == <suit字段>`；**禁止**肯定式 `+1 ==` /「0 基对齐」（字段名随 SPEC）。
- **③新建 Step 身份（RC-STEP-IDENTITY）**：契约/实现卡若类 `public Step`（框架无父 `*Step`），完成标准须含：`GameStateEx` 唯一枚举、`GetStateEnum`/`GetStateName`（走名表，禁写死字面量）、`OnRelink`+本阶段 `SendSceneOnRelink*`（禁委托 TakeFirst/Action 再拆 Recommend）、`Execute` 起手 `Step::Execute`（`fw-mah-step-types-short` §1.3）。
- **局终结算编排（RC-SETTLE-ASSEMBLE）**：Result/`Calc*` 实现卡完成标准须写：分项只落明细、加总后一次总分封顶、`SetWinLost`；禁分项 `AddWinLost` / 先封顶再加项（`fw-mah-settle` §4）。
- **焊装类名**：`M-flow` §7 `CreateStep<具体类>`（系列/玩法 `CommonGame*`/`Game*`）须出现在焊装卡完成标准；禁止只写 StepKey（如「Pung」）却焊框架父类。
- **禁止脑补 Execute**：design 该 Step 仅有 `Judge` FN、无 `Execute` FN 时，任务禁强制玩法 `override Execute`（碰后出牌等走焊装边 + 父类）。
- 写码时 `export_task_cards` 将 FN 块切入 `.ctx.md` 的 `design_fn_slice`；缺锚点的业务卡 `dispatch_ready=false`。

## 0.1 任务阶段顺序（强制 · 写码排期唯一权威）

> **本清单（`task_server.md`）是写码/交付排期的唯一事实源。**
> `design_server.md` / `design/server/README` 的阅读顺序 **不是** 排期；禁止在 design 再写 P0-a…/Txxx 批次。

任务阶段必须按下列顺序组织（编号可跳，**依赖方向不可反**）：

| 顺序 | 内容 | 说明 |
| --- | --- | --- |
| **P0-a** | **确认/同步** design-arch 已落盘的 `.proto`（系列+玩法） | **作者态在 3-design-arch**；本阶段禁止从零编写；后续 Context/Logic/Step 依赖 pb |
| P0-b | define / Data / Config（含 AutoProperty） | 可与 proto 并行零件，但不得先于 proto 焊装发包 |
| P0-c | **Context（协议出口）** | 依赖 proto 已定；含 Send*/Fill*/重连 SendScene |
| P0-d | Logic / Init / Algorithm / FanType 零件 | |
| P0-e | Step 零件 | Step 只调 Context，不直发 |
| P0-f | **焊装卡**（InitStep 完整环、InitAlgorithm/AddFanType、Start/Op 闭环） | |
| P0-g | **CMake 工程接入**（新建系列强制；§5.5 / `fw-mah-cmake-short`） | code_root `CMakeLists.txt`；冒烟前完成或被冒烟 depends |

| 其后 | 冒烟 / 客户端 / 联调 / 收尾 | |

卡级优先级：主行 `P0`/`P1`（见 `rules/02`）；同 path 用 `depends` 串「契约→主路径→分支→焊装」。

### 0.1c 调用链 / 接口优先级（强制 · 弱模型）

写码多 Agent 与串行调度都以本清单 `depends` + 阶段层为准。**禁止**只靠「不同文件」并行、忽略调用关系。

| 卡类型 | `depends` 最低要求 |
| --- | --- |
| Context 契约/实现 | ≥1：proto 确认卡（如 T001）和/或 Data 契约 |
| Logic / LoadJson / Init 零件 | ≥1：define 或 Config/Data 契约 |
| **Step 契约（`.h`）** | ≥1：**Context 卡**（T020* 或 goal 含 Context 的卡）；禁止空 depends |
| Step 实现（`.cpp`） | ≥1：同 Step 契约卡（再经契约间接依赖 Context） |
| 焊装 / 冒烟 | 见 §5；冒烟必须 depends 焊装闭环 + CMake(新系列) |

跨阶段提前拉取（如 Init `AddFan` depends stub）：**允许**，但必须在 `depends` 写明，禁止口头「稍后有 stub」。

**编排建议**：先跑 `tools/task/tool-tk-scaffold-task-server.py` 生成固定阶段骨架（T000–T002 / T010–T012 / T020 + stub/焊装/CMake 默认 depends），Agent 只填零件/Step 的 AGENT 区块与 P0/P1 切分；Step 契约补 `depends: T020`（或实际 Context 卡 ID）。

**禁止**：把 proto 放在阶段中后部（如旧杭麻 T010 夹在 define 之后、且完成标准不含 XYID/MSGID）。
**禁止**：Context 任务写在 proto 之前且验收不含发包 API。
**禁止**：Step 契约卡空 depends（与 Context 无边）。

## 1. 路径基准

- 服务端路径相对：
  `.xflow/xc/xcodeDev/game-mahjong/server/Logic/mahjong_server`
- 禁止改 `mah_frame/`。

## 2. 协议 `.proto` 硬验收

细则（§2.0 / §2.1）见同目录 [`tpl-tk-rule-01c-server-proto.md`](tpl-tk-rule-01c-server-proto.md)。验收仍写「符合 proto-short」。

## 3–5.5 Context / 分层 / 零件 / 番 / Data / 覆盖 / CMake

细则见同目录 [`tpl-tk-rule-01d-server-acceptance.md`](tpl-tk-rule-01d-server-acceptance.md)（§3 Context、§4 分层、§5 零件焊装、§5.1 番型、§5.1b Algorithm、§5.2 Data/Config、§5.3–5.4 覆盖、§5.5 CMake）。

## 6. 粒度 / 弱模型细拆 / 降 Token（强制）

细则见 **`../tpl-tk-rule-02-weak-model-split.md`**（双端共用，位于 `rules/` 根目录）。摘要：

1. **默认弱模型档**：完成标准 ≤5 条且 ≤180 字；SPEC ≤5；**禁止** `A-\d+~\d+` 范围省略。
2. **`.h` / `.cpp` 默认分卡**（契约 → 实现）；禁止「`.h+.cpp` + 一长串业务」一卡交差。
3. **胡 / 结算 / 番型 / Action / Context 发包**：强制「契约 → 主路径 → 分支(P1) → 组包/焊装」；禁止一文件一胖卡。
4. **番型**：禁止「54 函数一张卡」；按组拆，每卡 ≤5 个 `IsFanType*`。
5. **生成期降 token**：用 `spec_index` + design 章节锚点，禁止整本 spec/design/hld/glg 反复进上下文；task.md 不粘贴长原文。
6. Data/Config 须 **AutoProperty 标准写法**（§5.2），禁止手写 Get/Set 袋交差。
7. 交付前跑 `py -3 .xflow/xc/tools/task/tool-tk-check-task-md.py`（退出码非 0 不得标完成；规则实现在 `task/scripts/`）。

## 7. 清单自检

- [ ] **proto 任务在清单最前段（P0-a），且依赖被后续 Context/Logic/Step 引用**
- [ ] proto 验收含 XYID + MSGID + **import 且复用 `lml_protocol.*`（增量，非平行全家桶）**
- [ ] Context 验收含 Send*/Fill*/Relink + include pb.h，而非仅缓存字段
- [ ] **无 common+server 双实装**；**首款 FanType 判定在 common**；server FanType stub
- [ ] server **六类 stub** 已出（Algorithm/Context/Init/FanType/ServerData/ServerConfig）
- [ ] **Logic 从 OnGameStart 起**；无 Enter/Ready；无 logic.h 内嵌 CmdId
- [ ] InitStep 焊装并集含 Take/Wait/Result/Chi（有吃）+ CaiShen/Piao/Tan/GenZhuang/MixCard/HuanZhang/DingQue（有零件则必挂）；**首款焊在 common_game_init，玩法 game_init 不重复焊**；优先父类/common Box*；AddFanType→AddFan；Start·Op
- [ ] ③新建阶段且已 CreateStep 入环的 Execute 实现卡为 P0（换张/定缺等开局链不得 P1）
- [ ] TestFan 完成标准未把结构组/FAN-037 整表写成「只留最高」（须「仅声明冲突组」）；InitFanType 只登记声明组，override 走 `CanCon`（禁脚手架基础两两全家桶 / 死表）
- [ ] 有 common Chi + server 多 Step 覆写 ⇒ 已出 `game_com_chi` 或焊装注明 Chi无差异
- [ ] `spec_index` 全部 FAN-*（除 001/002）已挂到 fan_type 覆盖；Config CFG 无跳号
- [ ] `OP/HU/SETTLE/BASE/FLOW`「覆盖:」对齐 `spec_index`（仅豁免入座/码牌/准备开始，按语义不按死号）；完成标准有规则则必须挂号（§5.4）
- [ ] 无 Wait/Context 错挂放铳或 FLOW-021~026；server 覆写含「仅覆写差异」
- [ ] 联调卡无裸「9 cmd」；统计合计 = 实际任务行数
- [ ] 番型任务按标准写法（IsFanType* + Init 注册；无 FanEntry 静态表主体）
- [ ] Algorithm 含 MakeFanFuncParams/TestFan 面（§5.1b）；非仅 IsHu 薄包装
- [ ] Data/Config 任务含 AutoProperty；无手写 Get/Set 袋主体
- [ ] **无范围省略 / 无胖卡**（`tpl-tk-rule-02-weak-model-split.md` §6 + `tpl-tk-script-check-task-md.py` 通过）
- [ ] 无黑名单词；P0 均有路径 + 完成标准
