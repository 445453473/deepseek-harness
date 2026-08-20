<!--
@xc.asset id: tpl-tk-rule-02-weak-model-split
@layer: tpl
@stage: tk
@profile: game-mahjong
@purpose: tpl-tk-rule-02-weak-model-split
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 弱模型细拆与降 Token（game-mahjong）

> 供 `task-skill` 生成 `task.md` 与 `code-implement` 消费时强制遵守。
> 目标：**路径原子化不够，必须语义原子化**；降 token 靠「窄读 + 短验收」，不是靠少拆卡。

## 1. 默认档位

`game-mahjong` **默认按弱模型档**拆任务（除非用户显式 `--strong-model`）：

| 项 | 硬上限 |
| --- | --- |
| 单卡「完成标准」可验证条数 | **≤5**（按 `；` / `;` / `。` 计） |
| 单卡「覆盖」SPEC 条数 | **≤5**；**禁止** `HU-001~029` / `FAN-004~056` / `SETTLE-001~038` 等范围省略 |
| 单卡主路径反引号文件 | **≤2**；弱模型默认 **`.h` 与 `.cpp` 分两卡**（契约卡 → 实现卡） |
| 单卡「完成标准」原文长度 | **≤180 字**（超长必须拆，勿用逗号堆清单） |
| P0 语义 | 只保留「可编译契约 + 一条主路径竖切 + 焊装」；其余分支降 **P1** |
| 同 path 增量卡数 | **建议 ≤6**（含契约）；LoadBox 按「配置域组」拆，禁止拆成十余张同文件碎卡 |
| 全清单 P1 | 含胡/结算/番/Action 密集域（≥6 张命中）时，P1 **≥ max(3, dense//8)**；禁止几乎全 P0 |

### 1.1 P0 / P1 怎么切（弱模型必做）

| 标 P0 | 标 P1 |
| --- | --- |
| 契约签名 / 空壳可编译 | 牢庄/拷响/承包/跟庄/十风/禁手等规则分支 |
| 开局链主路径、摸打碰杠胡主路径 | 组包边角、数值例细化、待确认参数化 |
| **③新建阶段**且已被 InitStep `CreateStep` 挂上的 Execute 实现 | 同文件第三条及以后的**未入环**特色钩子（可并卡但须 P1） |
| Context 主出口、焊装、CMake、冒烟 | （左列之外的边角，勿把开局链 Execute 放这里） |

**禁止**：为「显得完整」把全部特色钩子标成 P0 → 写码波次爆炸且弱模型易在主路径上分心。
闸门：`check_p1_presence` 在密集域卡 ≥6 时要求 P1 ≥ max(3, dense//8)。

## 2. 规则密集域：强制四段切（禁止一文件一胖卡）

下列域名（goal/路径命中关键词）**禁止**「一个 `.h` 一张卡装完全部 SPEC」：

| 域名 | 关键词（任一） |
| --- | --- |
| 胡 | `com_hu` / `HuStep` / `CheckHu` / 胡牌 |
| 结算 | `com_result` / `ResultStep` / `CalcWinLost` / 结算 |
| 番型 | `fan_type` / `FanType` / 番型判定 |
| 行动权限 | `com_action` / `GetPowerAndCombs` / opMask |
| 协议出口 Context | `game_context` / `SendScene` / `FillMsg`（可按 API 族拆卡） |

**标准切法（同文件可多卡，靠 depends 串）**：

```text
① 契约卡（P0）  类/签名/空壳/枚举挂接；可编译；完成标准≤3
② 主路径卡（P0） 最小可演示行为（如自摸胡 / 小结算底分入口）；SPEC≤3
③ 分支卡（P1）   牢庄/拷响/承包/跟庄… 每卡≤5 SPEC
④ 组包/焊装卡     HuNotify/SettleNotify 组装；或并入全局 InitStep/Op 焊装
```

### 2.0 同文件多卡（写码侧强制）

同一主行 path（尤其 `.cpp`）出现 ≥2 张实现卡时：

1. **depends 链**：后卡须直接或间接依赖**同 path 上一张**（或共享契约 `.h` 卡），禁止完全无序并行（焊装/组包除外可依赖主路径卡）。
2. **写码模式**：仅该 path **文档序第一张**允许 `mode=rewrite`；后续卡强制 `implement` **增量追加**，禁止再整文件 rewrite 冲掉前卡。
3. export 会自动降级后续卡的 rewrite；任务文案约束宜写「增量追加，禁整文件重写」。

### 2.1 任务 ID 语法（工具强制）

| 形式 | 示例 | 说明 |
| --- | --- | --- |
| 纯数字 | `T001` / `T012` | 零填充 3 位；`T12` 规范化为 `T012` |
| 细拆后缀 | `T035a` / `T039h` | **同一数字 + 一个小写字母**（a–z）；同文件多卡用 a/b/c… |
| 跨端 depends | `T075@server` | `@server` / `@client` 可选；校验时取 base `T075` |

**禁止**：`T012aa`（多字母）、`T012_a`、`T012-1` 等——`check_task_md` / `export_task_cards` / `prepare_regen` 共用 `task_id_lib.py`，非法 ID 整行无法解析并报错。

示例编号（示意，非强制编号）：

```markdown
- [ ] T035a P0 契约 HuStep 签名 `…/game_com_hu.h`
  depends: T020
  完成标准: 声明 TestHu/CheckHu/CalcWinLost（仅签名；实现见后续卡）
- [ ] T035b P0 主路径自摸/放铳 `…/game_com_hu.cpp`
  depends: T035a
  覆盖: HU-001, HU-003
  完成标准: TestHu 发权（缺门/已胡/工厂判番）；Judge* 委托 TestHu，禁改调 CheckHu
- [ ] T035b2 P0 落地 CheckHu `…/game_com_hu.cpp`
  depends: T035b
  完成标准: CheckHu 仅 Execute 落地（记胡座/MsgHuEx）；禁当发权统一资质
- [ ] T035c P1 牢庄放铳限制 `…/game_com_hu.cpp`
  depends: T035b
  覆盖: HU-005, HU-006
  完成标准: 一二牢禁放铳返回对应错误码
- [ ] T035d P1 HuNotify 组包 `…/game_com_hu.cpp`
  depends: T035b
  完成标准: 经 Context->SendHuNotify 发出；Step 不直发
```

番型：**禁止**「54 函数/54 FanEntry 一张卡」。按组拆 `IsFanType*`（每卡 ≤5）；另卡焊装 `AddFanType→AddFan`。
**首款分层**：分组判定卡路径落 `common_game_fan_type.*`；`<game>_server/game_fan_type` 只出 stub，勿把大半 IsFanType* 挂 server。
**禁止**任务验收写成 `InitDefaultRegistry`/`LoadFanList`/`ResolveHighestFans` 静态表引擎（非 gzmj 标准，见 `fw-mah-fantype-short.md`）。
**番 ID**：约束/完成标准写本系列 `id_registry` 登记段，**禁止**抄他系列段交差。

### 2.2 焊装卡瘦身（强制）

| 卡 | 职责 | depends 直依上限 |
| --- | --- | --- |
| InitStep **任意**焊装（含 CreateStep 挂接） | CreateStep / SetFirst / SetResult | **≤10**；超出拆挂接卡 / First+Result 卡 |
| AddFanType / 番型注册 | 仅番注册 + Basic/Addon/Sort | **≤6**（焊装前序 + fan **契约**卡即可，勿直依每一张 IsFanType*） |
| Start/Op | HandleStart/HandleOp | ≤5 |

InitStep 焊装完成标准**禁止**再塞完整 AddFanType 清单（交给番注册卡）。

### 2.3 调用边 depends（强制 · 与 rules/01 §0.1c 一致）

| 卡 | depends |
| --- | --- |
| Step 契约 `.h`（`com_game/*`） | **必须**依赖 Context 卡（如 `T020` / `T020a`…） |
| Step 实现 `.cpp` | 依赖同 Step 契约 |
| LoadBox*/LoadGold* | 依赖 Logic 契约 + Config 契约；设计锚点可用 `FN-flow-0x` **或** `FN-data-config-08/09`（二选一写清，勿双漏） |
| ①父类覆盖类 SPEC（如 CFG-032 流局常量） | 仍须在某张卡「覆盖:」出现，或在 Data/Logic 卡写 `①父类覆盖: CFG-032` |

写码侧 `plan_parallel_waves` 会按**阶段层 → depends → path**调度；空 depends 的 Step 契约会被闸门拦下。

### 2.3b Data/Config / 冒烟（强制）

- `common_game_server_data.h` / `common_game_server_config.h` 契约卡存在时，**必须**另有对应 `.cpp` 实现卡（`Reset*` / `InitConfigByBox|ByGold` **只设默认**）。
- Data 契约卡完成标准须写清**按功能模块分块**的字段序（`fw-mah-data-config-short` §2.1）；禁止乱序堆字段。
- 番型 ID 枚举卡路径必须是 `common_game_fan_type.h`（或玩法 `game_fan_type.h`），**禁止**写进 `common_game_define.h`。
- **禁止**任务完成标准要求落地 `HuTypeEx` / `kHtEx*` 番名扩展；番语义验收只写 `kFT*` + `IsFanType*` + `AddFanType`。
- **禁止**同时验收「旁路 `kGftid*` 段」与「登记段 `kFT*`」；焊装卡须写明单一 ID 段 + 原子番全注册（或组合番路径二选一）。
- 创房 JSON 覆盖勿塞进 Config 实现卡：挂 Logic `LoadBoxJsonConfig`/`LoadGoldJsonConfig`（或 Logic 实现卡完成标准含之）。
- **禁止**主行同时反引号 `.h` 与 `.cpp`（弱模型默认；`--strong-model` 除外）。
- **冒烟卡**：主行必须是具体 `.cpp`/`.h`（禁止目录 path）；必须有 `depends`（如 GameLogic 实现 + 焊装闭环）。
- **CMake 卡**（新系列）：主行 `` `CMakeLists.txt` ``；完成标准含扫描/`common_game` 收集/`add_game_targets` 三点（`fw-mah-cmake-short`）；冒烟须 depends 之。

### 2.4 交付收尾（强制）

`check_task_md` 内容闸门通过后，还必须：

1. `mark_lane_status.py --lane … --status tasked --write-index` → 写出 `task.md` 索引壳
2. `lane_status.yaml` 中对应 lane = `tasked`
3. 再 `check_task_md … --require-delivery`（非 0 不得 `mark_phase`）

## 3. 连贯性（细拆不丢模块）

- **不要求**单卡可独立成玩法；要求 **depends + 已落盘 `.h` + 焊装/集成卡** 保连贯。
- 契约卡之后：后续卡默认不扩签名；扩签名须新开契约卡。
- 模块完成 = 焊装卡 / `Innn` PASS，不是最后一张零件勾选。

## 4. 生成期降 Token（拆任务时 Agent 读盘）

拆任务时 **禁止**把下列全文反复塞进上下文：

| 禁止整读 | 替代 |
| --- | --- |
| 全部 `spec_*.md` | 先读 `spec_index.md`；按落点只打开相关 1～2 份，只摘本卡 SPEC 编号 |
| 整本 `design_server.md` | 按章节锚点抽：协议 § / Context § / 落点表 / 对应模块段 |
| 整本 `hld.md` | 只抽协议 cmd 表、错误码表、与本批任务相关的小节 |
| glg / frameworks 全手册 | 只引用已蒸馏的 task rules + gzmj 路径一句 |

生成策略：

1. **先骨架后填充**：按 publish 模板列出阶段与文件落点表 → 再为规则密集域展开四段卡。
2. **批量同构**：同形态 stub 卡用同一完成标准句式，勿每卡重写长文。
3. **不在 task.md 粘贴** design/hld 大段原文；只写路径 + 短验收 + SPEC 编号。
4. Step 7 跑 `tpl-tk-script-check-task-md.py`，失败则拆卡，禁止靠加长完成标准「修通过」。

## 5. 下游降 Token（写进 task 字段，供 export）

每条任务**必须**短到可被 `export_task_cards.py` 生成窄卡：

| 字段 | 要求 |
| --- | --- |
| 主行 path | 真实相对路径；弱模型 `.h`/`.cpp` 分卡时各自主行 |
| 完成标准 | ≤5 条、≤180 字、可机器拆分 |
| 覆盖 | 显式编号列表，无 `~` 范围 |
| 约束 | ≤1 行；禁黑名单空话 |

export 后每卡应有：

- `runtime/tasks/<id>.yaml`（含 `may_edit` / `acceptance` / `domain_cards≤2`）
- `runtime/tasks/<id>.ctx.md`（≤1500 字摘录；implementer **只读此 ctx**，禁止再读整本 design/hld/task）

写码侧：`must_read` 默认 = `[本卡.ctx.md]` + 至多 1 个邻接 `.h`；`budget.max_tokens_hint` 弱模型建议 **6000**。

## 6. 自检（交付前必过）

- [ ] 无 `XXX-\d+~\d+` 范围省略
- [ ] 无单卡「完成标准」>5 条或 >180 字
- [ ] 无单卡「覆盖」>5 个 SPEC 编号
- [ ] 胡/结算/番型/Action 已按四段切（或等价多卡）
- [ ] **有 P1 分支卡**（密集域存在时禁止全 P0）
- [ ] Step 契约均 `depends` 到 Context；无空 depends 的 `com_game/*.h`
- [ ] 同 path 增量卡建议 ≤6；LoadBox 按域组拆而非逐 key 一卡
- [ ] 弱模型：含实现的逻辑卡未把 `.h+.cpp` 糊在同一完成标准里交差
- [ ] task.md 正文无大段粘贴 hld/design
- [ ] `py -3 …/tpl-tk-script-check-task-md.py --module-dir …` 退出码 0（计数应等于全部 `- [ ] T…` 行，含 `Tnnna`）
- [ ] 无非法 ID（多字母后缀等）；depends 均指向已存在任务（含 `@server/@client`）
- [ ] InitStep 焊装并集含 Chi（有吃）+ CaiShen/Piao/Tan/GenZhuang/MixCard/HuanZhang/DingQue（有零件则必挂）；首款 InitStep 不双焊；③入环 Execute 非 P1；FAN/CFG + OP/HU/SETTLE/BASE/FLOW「覆盖:」对齐 `spec_index`（仅豁免入座/码牌/准备开始，按语义不按死号）；无 Wait/Context 错挂；server 覆写写「仅覆写差异」（见 `rules/01` §5 / §5.3 / §5.4）
- [ ] 脚手架路径硬映射：Logic/Init 不在 `com_game/`；无 `steps/`；stub 为 `server_data`/`server_config`；Chi→ChowStep；HuChoose→HuChooseStep（`rules/01` §4）
- [ ] proto/Start·Op 完成标准无平行 `1001-1009` /「按 proto 100x」；无 `FAN-003~FAN-056`；Config 无 fanList/54 行真相源；Chi 不裸继承 Step
- [ ] 交付：`mark_lane_status --status tasked --write-index`（禁 completed）→ `--require-delivery` → `mark_phase --module …`
