# 麻将对局服务端框架索引（game-mahjong）

> `mah_frame` + `game_simple` 基线。只写框架事实。
> 一个主题一份基线（`fact-*`），写码另有一份写法（`how-*`）。不要通读 `mah_frame/**`。
> 总则：①用父类 → ②继承重写 → ③最后自建。每张写码任务固定带 `how-inherit-priority` + `how-readonly`。
> 单份怎么写：[spec-format.md](spec-format.md)。人读树：[README.md](README.md)。
> 机器基线索引：`xtemp/stable/<series>/<module>/baseline_manifest.yaml`（扫描生成，禁止手改；不进知识库）。

## 0. 一份正文答一问

问的不是「番这个文件夹」，是「这一问的正文在哪」。

- **同一问、同一正文、一个文件。** 读完这一份就能对照或写码，不要再跳到另一份去补课；允许带一句**约束口**（不展开、不贴表格 / 代码块），不算跳读。
- **`how-*` 不是把基线拆开。** 它答另一问：类怎么写；概要只注入本阶段需要的写法卡。
- **文件夹不是索引。** 真索引只有本文件。夹名不要按字面猜：`arch` ≠ 架构，`algo` ≠ 全部算法，`special` 只过手 / 起胡。
- 知识点之间**不要互相指路**。各写各的，别写「详见某某」。

`FLOW-` / `OP-` / `HU-` 仍是一张 `fact-steps`，用章节切开，因为是同一台阶段机。**不要**再开 `fact-flow` / `fact-op` / `fact-hu`，也不要按动作各开 Step 卡。

文件名前缀：`fact-` = 基线；`how-` = 写法；`ref-` = 工具表。正文里叫知识点。
本表写法列写**全 id**，不用词头。

## 1. 一问一行

| 问（对照什么） | 不对照什么 | 前缀 | 基线 | 写法 |
| --- | --- | --- | --- | --- |
| 类落哪一层、头文件在哪 | 开局谁先跑；类怎么写 | 无 | [fact-frame](base/frame/fact-frame.md) | （概要到此） |
| ①用父类 → ②重写 → ③自建 | 各模块 API | 无 | — | [how-inherit-priority](base/frame/how-inherit-priority.md)（槽 C） |
| 需求怎么落成对基线的差异（复用/覆盖/新增/禁用） | 各模块 API；具体类怎么写 | 无 | — | [how-delta](base/frame/how-delta.md) |
| 源码能搜哪、能改哪 | 类怎么写；①②③ | 无 | — | [how-readonly](base/frame/how-readonly.md)（槽 C） |
| 空壳落哪（首款 common / 玩法 stub） | ①②③ 怎么选；CMake 怎么挂 | 无 | — | [how-stub](base/frame/how-stub.md) |
| CMake / 工程接入 | 类职责 | 无 | — | [how-cmake](base/frame/how-cmake.md) |
| 做牌 / 洗牌是否默认、阶段在哪、何时可关闭 | 番型；结算 | 无 | — | [how-specf-mixcard](base/frame/how-specf-mixcard.md) |
| 金币场与好友房怎么分、差异放哪、需求怎么加金币场 | 金币场税费公式；番型 / 结算 | 无 | [fact-gold-mode](base/frame/fact-gold-mode.md) | [how-gold-mode](base/frame/how-gold-mode.md) |
| 金币场结算、虚拟分、viewer 底分 / 台费、封顶破产 | 番型公式；好友房结算 | `SETTLE-` | [fact-settle](base/settle/fact-settle.md) | [how-gold-settle](base/settle/how-gold-settle.md) |
| 业务枚举落哪个 `define.h` | 番 ID、XYID | 无 | — | [how-define](base/frame/how-define.md) |
| 定宽整数、局部值不要 `const` | 分层架构 | 无 | — | [how-int-width](base/frame/how-int-width.md) |
| 业务 `.cpp` 怎么打 `LOGD` / `LOGI` / `LOGE` | 日志系统配置；牌张数字怎么读 | 无 | — | [how-log](base/frame/how-log.md) |
| 牌值 = 花色×16+点数 | 听牌算法 | `BASE-` | [fact-frame](base/frame/fact-frame.md) 做法·牌张 | [how-tile-encode](base/frame/how-tile-encode.md) |
| 过手 / `XunLimit*` | 起胡；JSON 怎么 parse | `BASE-` | [fact-special](base/special/fact-special.md) | [how-guoshou](base/special/how-guoshou.md) |
| 起胡 / `min_fan` | 过手；番谓词 | `BASE-` | [fact-special](base/special/fact-special.md) | [how-min-fan](base/special/how-min-fan.md) |
| Logic / Init 谁先跑 | 阶段机全序；类地图 | 无 | [fact-arch](base/arch/fact-arch.md) | [how-logic](base/arch/how-logic.md) / [how-init](base/arch/how-init.md) |
| 需求分类落到概要 / 详设 / 写码哪一层；哪些名在哪冻结 | 各产物内部怎么写 | 无 | — | [ref-design-route](base/arch/ref-design-route.md) |
| 名册 / 协议处置：四值怎么归类、条目字段、绑定与实现单元 | 协议分层与号段；番型枚举；JSON key | 无 | [fact-registry](base/arch/fact-registry.md) | [how-registry](base/arch/how-registry.md) |
| 回放旁路 | 场景；对局 Step | 无 | [fact-ai](base/ai/fact-ai.md) | [how-replay](base/ai/how-replay.md) |
| 场景旁路 | 回放 | 无 | [fact-ai](base/ai/fact-ai.md) | [how-scenario](base/ai/how-scenario.md) |
| 场景测试输入 JSON（`Fixture`）对拍认哪些字段、对不上改 JSON 还是改代码 | 场景类怎么写；回放逐帧 | 无 | — | [how-scenario-fixture](base/ai/how-scenario-fixture.md) |
| 测试客户端 / 模拟器 | 服务下发协议、启动配置、四种模式 | 无 | [fact-ai](base/ai/fact-ai.md) | [how-test-client](base/frame/how-test-client.md) |
| 创房字段对谁、Init vs JSON | 过手语义；协议袋 | `CFG-` | [fact-cfg](base/config/fact-cfg.md) | [how-data](base/config/how-data.md) / [how-config](base/config/how-config.md) |
| 协议分层 / 主路径 XYID | 类怎么 Send | 无独立 PREFIX | [fact-protocol](base/protocol/fact-protocol.md) 做法·分层 / 做法·主路径 | [how-proto](base/protocol/how-proto.md) |
| Relink 扩不削 | 中态选型 | 同上 | [fact-protocol](base/protocol/fact-protocol.md) 做法·Relink | [how-proto](base/protocol/how-proto.md) / [how-context](base/protocol/how-context.md) |
| 中态有没有袋（A–E） | Relink 字段增量 | 同上 | [fact-protocol](base/protocol/fact-protocol.md) 做法·中态 | — |
| 失败码复用谁 | 码值清单 | 同上 | [fact-protocol](base/protocol/fact-protocol.md) 做法·失败码 | [ref-error-code](base/protocol/ref-error-code.md) |
| 番挂哪、点数怎么加成、`Recommend*` 谁写 | 能不能胡 | `FAN-` | [fact-fan](base/algo/fact-fan.md) | [how-fan-add](base/algo/how-fan-add.md) / [how-fantype](base/algo/how-fantype.md) |
| 阶段序 / EndGame | 开局焊环细节 | `FLOW-` | [fact-steps](base/steps/fact-steps.md) 做法·FLOW | [how-init](base/arch/how-init.md) |
| 行牌动作 ↔ 协议 | 胡两轴 | `OP-` | [fact-steps](base/steps/fact-steps.md) 做法·OP | [how-action](base/steps/how-action.md) |
| 出牌 / 动作提交口走原 C 字段还是独立三跳 | 具体消息名 / 值域；flag 值计算 | `OP-` | [fact-protocol](base/protocol/fact-protocol.md) 做法·分层 | [how-proto](base/protocol/how-proto.md) |
| 出牌附带值怎么算、值域怎么登记、回放怎么还原 | 走原 C 还是独立三跳；消息名 | `OP-` | [fact-protocol](base/protocol/fact-protocol.md) 做法·分层 | [how-play-affix](base/protocol/how-play-affix.md) |
| 场景用哪个基类、文件名、StepKey | 钩子正文；焊环边 | 无 | — | [how-step-pick](base/steps/how-step-pick.md) |
| 需求限制落哪个入口 | 选类总表；签名几个参数 | 无 | — | [how-step-hook](base/steps/how-step-hook.md) |
| 未点名号进不进本篇主写编号列 | 落哪个类入口；词头当路由 | 无 | — | [how-id-claim](base/steps/how-id-claim.md) |
| 胡两轴、TestHu≠CheckHu | 番谓词 | `HU-` | [fact-steps](base/steps/fact-steps.md) 做法·HU | [how-hu](base/steps/how-hu.md) |
| Step 方法签名 | 通例 / 胡权 | 无 | — | [how-step-api](base/steps/how-step-api.md) |
| Result 环怎么挂、`OnResult` 只排序 | 分项公式；整场大结算 | 无 | — | [how-result](base/steps/how-result.md) |
| 结算能发什么、总分怎么封 | Result 环怎么挂 | `SETTLE-` | [fact-settle](base/settle/fact-settle.md) | [how-assemble](base/settle/how-assemble.md) |
| 行中流水袋（`FlowRecord`） | 局终分项袋；跨局累计 | `SETTLE-` | [fact-settle](base/settle/fact-settle.md) 做法·流水 | [how-data](base/config/how-data.md) / [how-config](base/config/how-config.md) / [how-define](base/frame/how-define.md) / [how-assemble](base/settle/how-assemble.md) |
| 行中杠分 / 胡分规则落哪个模块、怎么只改一种 | 局终分项公式；协议字段 | `SETTLE-` | — | [how-score-module](base/settle/how-score-module.md) |
| 跨局累计触线怎么整场提前结束 | 判定时点、结束收口、封顶语义 | `SETTLE-` | [fact-settle](base/settle/fact-settle.md) | [how-early-end](base/settle/how-early-end.md) |

`BASE-` **同时**看牌张（`frame`）和过手 / 起胡（`special`）。其它 `base_config` 开关不另开主题。

## 2. 划分（不拆文件）

主题按「对照什么」切开，**不按夹名、不按动作拆文件**。

- `steps/`：flow / play / hu 共用一台阶段机，合在一份 `fact-steps`。
- `arch/` **只**讲开局谁先跑，不是架构。定宽整数在 `how-int-width`。
- `algo/` **只**讲番，不是听牌 / 拆牌 / 能不能胡。
- `special/` **只**讲过手 / 起胡，不是特例垃圾桶。
- `frame/` 里牌张和类地图同夹，问法已经在 §1 拆开，**不**再拆目录。
- Data 与 Config 合在 `how-data / how-config`，不拆。
- Relink / 中态 / 失败码合在 `fact-protocol` 分节，不拆。

## 3. 读取由阶段 yaml 决定

各阶段读哪些卡由对应 skill 的 `input_files` 决定；本索引只回答“一问在哪张卡”，不重复阶段清单，也不写注入策略。

只读本条 yaml 已注入路径。禁止 Glob `base/**`。yaml 写 `knowledge/frameworks/server/<profile>/...`，夹名展开认 `xc_spce_info.json` 的 `project_profile`，禁止手传。how 正文不写下游产物文件名当入口。
