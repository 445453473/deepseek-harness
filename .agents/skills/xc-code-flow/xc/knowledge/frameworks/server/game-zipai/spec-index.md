# 字牌对局服务端框架索引（game-zipai）

> `zi_frame` + `game_simple` 基线。只写框架事实。
> 一个主题一份基线（`fact-*`），写码另有一份写法（`how-*`）。不要通读 `zi_frame/**`。
> 总则：①用父类 → ②继承重写 → ③最后自建。每张写码任务固定带 `how-inherit-priority` + `how-readonly`。
> 机器基线索引：`xtemp/stable/<series>/<module>/baseline_manifest.yaml`（扫描生成，禁止手改；不进知识库）。

## 0. 一份正文答一问

- 同一问、同一正文、一个文件。
- `how-*` 答另一问：类怎么写；概要只注入本阶段需要的写法卡。
- 文件夹不是索引；真索引只有本文件。
- 知识点之间不要互相指路；各写各的。

`FLOW-` / `OP-` / `HU-` 仍是一张 `fact-steps`，用章节切开，因为是同一台阶段机。

文件名前缀：`fact-` = 基线；`how-` = 写法；`ref-` = 工具表。正文里叫知识点。

## 1. 一问一行

| 问（对照什么） | 不对照什么 | 前缀 | 基线 | 写法 |
| --- | --- | --- | --- | --- |
| 类落哪一层、Step 头文件、牌值编码 | 开局谁先跑；类怎么写 | 无 | [fact-frame](base/frame/fact-frame.md) | [how-tile-encode](base/frame/how-tile-encode.md) |
| ①用父类 → ②重写 → ③自建 | 各模块 API | 无 | — | [how-inherit-priority](base/frame/how-inherit-priority.md)（槽 C） |
| 源码能搜哪、能改哪 | 类怎么写；①②③ | 无 | — | [how-readonly](base/frame/how-readonly.md)（槽 C） |
| 空壳落哪 | ①②③ 怎么选；CMake 怎么挂 | 无 | — | [how-stub](base/frame/how-stub.md) |
| CMake / 工程接入 | 类职责 | 无 | — | [how-cmake](base/frame/how-cmake.md) |
| 玩法枚举落哪 | 番 ID、XYID | 无 | — | [how-define](base/frame/how-define.md) |
| 定宽整数 | 分层架构 | 无 | — | [how-int-width](base/frame/how-int-width.md) |
| 业务日志 | 日志系统配置 | 无 | — | [how-log](base/frame/how-log.md) |
| 金币场与好友房怎么分、差异放哪 | 结算公式；番型 | 无 | [fact-gold-mode](base/frame/fact-gold-mode.md) | — |
| 需求怎么落成对基线的差异（复用/覆盖/新增/禁用） | 各模块 API；具体类怎么写 | 无 | — | [how-delta](base/frame/how-delta.md) |
| Logic 生命周期 | 阶段机全序；类地图 | 无 | — | [how-logic](base/arch/how-logic.md) |
| 开局焊环、组墙、挂番 | 开局谁先跑 | 无 | — | [how-init](base/arch/how-init.md) |
| 名册 / 协议处置：四值归类、绑定与单元 | 协议分层与号段 | 无 | [fact-registry](base/arch/fact-registry.md) | [how-registry](base/arch/how-registry.md) |
| 房间层边界：谁承载准备/入座/开始 | 玩法层 Step | 无 | — | [how-room-boundary](base/arch/how-room-boundary.md) |
| 需求分类落到概要 / 详设 / 写码哪一层 | 各产物内部怎么写 | 无 | — | [ref-design-route](base/arch/ref-design-route.md) |
| 过手 / 查叫 | 起胡；JSON 怎么 parse | `BASE-` | [fact-special](base/special/fact-special.md) | [how-guoshou](base/special/how-guoshou.md) |
| 起胡 / 胡息门槛 | 过手；番谓词 | `BASE-` | [fact-special](base/special/fact-special.md) | [how-min-fan](base/special/how-min-fan.md) |
| 番挂哪、点数怎么加成 | 能不能胡 | `FAN-` | [fact-fan](base/algo/fact-fan.md) | [how-fan-add](base/algo/how-fan-add.md) / [how-fantype](base/algo/how-fantype.md) |
| 协议分层 / 主路径 XYID | 类怎么 Send | 无独立 PREFIX | [fact-protocol](base/protocol/fact-protocol.md) | [how-proto](base/protocol/how-proto.md) |
| Relink 扩不削、中态选型 | 失败码 | 同上 | [fact-protocol](base/protocol/fact-protocol.md) | [how-context](base/protocol/how-context.md) |
| 失败码复用谁 | 码值清单 | 同上 | [fact-protocol](base/protocol/fact-protocol.md) | [ref-error-code](base/protocol/ref-error-code.md) |
| 出牌附带值怎么算、怎么登记、怎么回放 | 走原 C 还是独立三跳 | `OP-` | [fact-protocol](base/protocol/fact-protocol.md) | [how-play-affix](base/protocol/how-play-affix.md) |
| 创房字段对谁、Init vs JSON | 过手语义；协议袋 | `CFG-` | [fact-cfg](base/config/fact-cfg.md) | [how-data](base/config/how-data.md) / [how-config](base/config/how-config.md) |
| 阶段序 / EndGame | 开局焊环细节 | `FLOW-` | [fact-steps](base/steps/fact-steps.md) | — |
| 定庄 / 连庄 | 结算 | 无 | [fact-zhuang](base/steps/fact-zhuang.md) | — |
| 行牌动作 ↔ 协议 | 胡两轴 | `OP-` | [fact-steps](base/steps/fact-steps.md) | [how-action](base/steps/how-action.md) |
| 胡权 / 胡息 | 番谓词 | `HU-` | [fact-steps](base/steps/fact-steps.md) | [how-hu](base/steps/how-hu.md) |
| Result 环怎么挂、`OnResult` 只排序 | 分项公式；整场大结算 | 无 | — | [how-result](base/steps/how-result.md) |
| 场景用哪个基类、文件名、StepKey | 钩子正文；焊环边 | 无 | — | [how-step-pick](base/steps/how-step-pick.md) |
| 需求限制落哪个入口 | 选类总表；签名几个参数 | 无 | — | [how-step-hook](base/steps/how-step-hook.md) |
| Step 方法签名 | 通例 / 胡权 | 无 | — | [how-step-api](base/steps/how-step-api.md) |
| 未点名号进不进本篇编号列 | 落哪个类入口 | 无 | — | [how-id-claim](base/steps/how-id-claim.md) |
| 结算能发什么、总分怎么封 | Result 环怎么挂 | `SETTLE-` | [fact-settle](base/settle/fact-settle.md) | [how-assemble](base/settle/how-assemble.md) |
| 回放旁路 | 场景；对局 Step | 无 | [fact-ai](base/ai/fact-ai.md) | [how-replay](base/ai/how-replay.md) |
| 场景旁路 | 回放 | 无 | [fact-ai](base/ai/fact-ai.md) | [how-scenario](base/ai/how-scenario.md) |
| 测试客户端与模拟器 | 服务端 Step 语义；玩法规则 | 无 | — | [how-test-client](base/frame/how-test-client.md)（暂沿用麻将卡） |
| 枚举 / Step 映射 / 协议渲染 | 玩法口径 | 无 | — | [ref-enums](base/frame/ref-enums.md) / [ref-step-map](base/steps/ref-step-map.yaml) / [ref-protocol-render](base/protocol/ref-protocol-render.yaml) |

## 2. 划分（不拆文件）

- `steps/`：flow / play / hu 共用一台阶段机，合在一份 `fact-steps`；定庄单开 `fact-zhuang`。
- `arch/` 只讲开局序、名册、不变量、房间边界，不是架构。
- `algo/` 只讲番，不是听牌 / 拆牌 / 能不能胡。
- `special/` 只讲过手 / 起胡，不是特例垃圾桶。
- Data 与 Config 合在 `how-data / how-config`，不拆。
- Relink / 中态 / 失败码合在 `fact-protocol` 分节，不拆。

## 3. 读取由阶段 yaml 决定

各阶段读哪些卡由对应 skill 的 `input_files` 决定；本索引只回答“一问在哪张卡”，不重复阶段清单，也不写注入策略。

只读本条 yaml 已注入路径。禁止 Glob `base/**`。yaml 写 `knowledge/frameworks/server/<profile>/...`，夹名展开认 `xc_spce_info.json` 的 `project_profile`，禁止手传。how 正文不写下游产物文件名当入口。
