<!--
@xc.asset id: tpl-tk-pub-01-server
@layer: tpl
@stage: tk
@profile: game-mahjong
@purpose: tpl-tk-pub-01-server
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# {module} 服务端任务清单（lane=server）

> 产出：`task_server.md`。供 `6-code-implement --lane server` 消费。
> **本文件 = 写码/交付排期唯一权威**（阶段序 + P0/P1 + depends）；design 阅读顺序不算排期。
> 主行格式：`- [ ] T001 P0 … \`path\``；路径相对服务端 `code_root`。
> **顺序**：P0-a 确认 proto → define/data/config → Context → common 零件 → Step → 焊装 → **CMake(新系列)** → 冒烟/收尾。
> **总则**：①用父类 → ②继承重写 → ③最后自建（全模块，见 `rules/01` §0）。
> **协议作者态**：`.proto` / ID 登记已在 `3-design-arch` 完成；本清单 T000–T002 只做确认与同步。
> **禁止**：本清单内 depends 指向 `@client`；联调 `I*` 只写 `integration.md`。
> **分层 / 细拆**：见 `rules/01` + `rules/02`；交付跑 `check_task_md.py --lane server`。

## 阶段 0：确认 design-arch 协议产物（最先，P0-a）

- [ ] T000 P0 确认新系列正式接入基线（design-arch 已跑；本卡只校验） `id_registry.yaml`
  完成标准: ① `ensure_id_registry.py --series <series> --repo-root <code_root>` 退出 0（四表 fantype/state/liushui/proto 含该 series）；② code_root `tool/active_games.json` 已含本玩法 `version/<game_id>.cpp` 对应 id；③（若仓库使用 glg skill）存在 `series/<series>/index.md`。缺任一项退回 3-design-arch，禁止本阶段从零登记冒充作者态
  约束: **禁止**手改已生成 proto/define 注释冒充登记；缺登记不得开 T001；规则对任意 `<series>` 生效，勿写死某一玩法名

- [ ] T001 P0 同步/确认系列公共协议 proto `src/game_<series>/common_game/protocol/<series>_protocol.proto`
  depends: T000
  完成标准: 内容与 design-arch 产物 `.xflow/xc/xtemp/<module>/protocol/<series>_protocol.proto` 一致（可用 sync_proto_to_code_root.py）；validate_proto_artifacts 通过；符合 proto-short（import lml + 复用 lml_protocol.*；仅框架没有的系列增量）
  约束: **禁止从零编写**系列 proto；作者态在 design-arch；禁平行全家桶/空 import；禁「段位待登记」

- [ ] T002 P0 同步/确认玩法专属协议 proto `src/game_<series>/<game>_server/protocol/<game>_protocol.proto`
  depends: T001
  完成标准: 与 design-arch `protocol/<play|_game>_protocol.proto` 一致并已同步进 code_root；可空 FIRST/LAST；符合 proto-short
  约束: **禁止从零编写**玩法 proto；禁自建 Enter/Op/Hu/Settle 替代 MLXY_*；hld 平行表须纠偏

## 阶段 1：定义 / 数据 / 配置零件

- [ ] T010 P0 落地公共 define `{path/common_game_define.h}`
  depends: T001
  完成标准: 先复用框架/base_define 已有枚举；系列 GameMode/状态/权限位/财神/番型等进本文件；proto 字段用 int32 对齐
  约束: 枚举只放 define.h（禁塞进 .proto）；禁止把 CmdId/XYID 抄进 logic.h；XYID 真相源在 .proto

- [ ] T011 P0 落地 CommonGameServerData（AutoProperty） `{path/common_game_server_data.h}`
  depends: T010
  完成标准: 继承 BaseData；业务字段 AutoProperty/AutoPropertyBySeat；Reset/ResetRound；禁止裸成员+成对手写 Get/Set 袋
  约束: 符合 data-config-short

- [ ] T012 P0 落地 CommonGameServerConfig（AutoProperty） `{path/common_game_server_config.h}`
  depends: T010
  完成标准: 继承 BaseConfig；仅父类没有的 CFG 用 AutoProperty；人数走 BaseData::PlayerCount；底分等走 BaseConfig SetXxx；InitConfigByBox(int16_t)/ByGold 只设默认（无 JSON 入参）；番型倍数 SetFanMult/GetFanMult；禁止 Config 再声明 player_count/base_score 等父层字段；禁止 InitConfigByBox 内解析创房 JSON；禁止内嵌表行 kFanId 真相源
  约束: 符合 data-config-short

## 阶段 2：Context 协议出口（依赖 proto）

- [ ] T020 P0 落地系列 CommonGameContext `{path}`
  depends: T001, T011
  完成标准: 继承 BaseContext；include *.pb.h；GetSvrData/GetSvrCfg；SendSceneOnRelink*；SendXxx/FillMsgXxx（设计所列）；非仅缓存字段
  约束: 符合 context-short（含 §7 发包增量规范）；禁止「仅运行时容器」交差

## 阶段 3：common_game 实装零件（Logic / Init / Algorithm / Fan / Box*）

- [ ] T030 P0 落地 CommonGameLogic 签名 `{path/common_game_logic.h}`
  完成标准: 继承 ILogic/IGameInterface；OnGameStart/HandleMessage 声明；无内嵌 CmdId 枚举
  约束: 符合 logic-short；对局从开始游戏起；Enter/Ready 不属于 Logic；XYID 用 proto

- [ ] T031 P0 落地 CommonGameLogic 实现 `{path/common_game_logic.cpp}`
  depends: T030, T012
  完成标准: OnGameStart→InitConfigByBox|Gold→LoadBoxJsonConfig/LoadGoldJsonConfig→SetPlayerCount→InitStep→Start；LoadBox* 解析创房 JSON 校验后 GetSvrCfg()->SetXxx；HandleMessage 按 lml+增量 XYID 段转 Context
  约束: 符合 logic-short；禁把 JSON 解析塞进 Config::InitConfigByBox；禁路由 Enter/Ready/1001~1009 平行表

- [ ] T028 P0 契约 CommonGameAlgorithm 签名 `{path/common_game_algorithm.h}`
  完成标准: public Algorithm；声明 NewFanFuncParams/MakeFanFuncParams；SetBasicFanIds/SetAddonFanIds/SortFansByMult；按需 TestFan
  约束: 见 algorithm-short；禁仅 IsHu 薄包装面；禁写具体系列路径当蓝本

- [ ] T029 P0 落地 MakeFanFuncParams/参数工厂 `{path/common_game_algorithm.cpp}`
  depends: T028
  完成标准: NewFanFuncParams 返回系列 XxxFanFuncParams；MakeFanFuncParams 先调基类再补扩展字段
  约束: 见 algorithm-short；无系列扩展字段也须先调基类

- [ ] T029b P0 落地 TestFan+分类缓存 `{path/common_game_algorithm.cpp}`
  depends: T029
  完成标准: SetBasic/Addon+SortFansByMult；TestFan 基础互斥+叠加（或书面复用基类默认仍走 AddFan）
  约束: 拆牌/听胡委托 TestHuEx/SepHuStands/TestWaitEx；禁自建取高引擎

- [ ] T032 P0 契约 CommonGameFanType 签名 `{path/common_game_fan_type.h}`
  depends: T028
  完成标准: 声明 IsFanType*；纯静态工具类；无 FanEntry 静态 map
  约束: 符合 fantype-short；首款判定库在 common；server FanType stub

- [ ] T033a P0 主路径番判定组（≤5 个 IsFanType*） `{path/common_game_fan_type.cpp}`
  depends: T032
  完成标准: 本组 IsFanTypeXxx(const TFanFuncParams*) 无副作用
  约束: 禁止把首款大量番判定挂到 `<game>_server/game_fan_type.cpp`

（按组继续 T033b…；焊装见阶段 6）

## 阶段 4：common Step 零件

> Step 契约 **必须** `depends: T020`（或实际 Context 卡）；同文件分支标 **P1**，禁止全 P0。

- [ ] T040 P0 契约 Box* Step 签名 `{path}.h`
  depends: T020
  完成标准: 类声明完整可编译（仅契约；实现见 T041）
- [ ] T041 P0 主路径 Box* Step `{path}.cpp`
  depends: T040
  覆盖: OP-006
  完成标准: 行牌主路径；Step 调 Context 发包（禁止空函数体交差）

### 规则密集域示例（胡：禁止一卡装完；分支必须 P1）

- [ ] T060 P0 契约 HuStep 签名 `{…/com_hu}.h`
  depends: T020
  完成标准: 声明 CheckHu/CalcWinLost（仅签名；实现见后续卡）
- [ ] T061 P0 主路径自摸放铳 `{…/com_hu}.cpp`
  depends: T060
  覆盖: HU-001, HU-003
  完成标准: CheckHu 支持自摸与放铳（禁止空函数体交差）
- [ ] T062 P1 牢庄放铳限制 `{…/com_hu}.cpp`
  depends: T061
  覆盖: HU-005, HU-006
  完成标准: 对应错误码返回
- [ ] T063 P1 HuNotify 组包 `{…/com_hu}.cpp`
  depends: T061
  完成标准: 经 Context SendHuNotify；Step 不直发

## 阶段 5：`<game>_server` stub（六类必出，默认空派生）

- [ ] T050 P0 stub GameAlgorithm `{path/<game>_server/game_algorithm.h}`
  完成标准: `class GameAlgorithm : public CommonGameAlgorithm {};`；禁止再写一套算法逻辑
  约束: 对照 gyzjmj_server 空 stub；标注 stub

- [ ] T051 P0 stub GameContext `{path/<game>_server/game_context.h}`
  完成标准: `class GameContext : public CommonGameContext {};`

- [ ] T052 P0 stub GameInit 头 `{path/<game>_server/game_init.h}`
  完成标准: `class GameInit : public CommonGameInit {};`；焊装写在 game_init.cpp

- [ ] T053 P0 stub GameFanType `{path/<game>_server/game_fan_type.h}`
  完成标准: `class GameFanType : public CommonGameFanType {};`；首款无大量 IsFanType* 实装卡

- [ ] T054 P0 stub ServerData `{path/<game>_server/server_data.h}`
  完成标准: `class ServerData : public CommonGameServerData {};`

- [ ] T055 P0 stub ServerConfig `{path/<game>_server/server_config.h}`
  完成标准: `class ServerConfig : public CommonGameServerConfig {};`

- [ ] T056 P0 玩法 GameLogic + DYNAMICCREATE `{path/game_logic.*}`
  完成标准: 持有派生子系统；DYNAMICCREATE；无差异业务不复制 common

- [ ] T057 P1（可选）差异覆写 Step `{path/<game>_server/com_game/…}`
  完成标准: 仅 design 标明的玩法独有差异；禁止与 common 同职责双实装

## 阶段 6：服务端焊装

- [ ] T070a P0 焊装 InitStep CreateStep 挂接 `{path/game_init.cpp}`
  depends: （零件卡；**直依≤10**）
  完成标准: 开局链+行牌 CreateStep（优先框架/common Box*）；禁止只挂到 TakeFirst
  约束: 本卡不写 AddFanType 全表；同文件增量

- [ ] T070b P0 焊装 InitStep SetFirst+SetResult `{path/game_init.cpp}`
  depends: T070a + Result/Wait/Hu 等（**直依≤10**）
  完成标准: SetFirstStep/SetResultStep；环可核对
  约束: 同文件增量；禁整文件 rewrite

- [ ] T071 P0 焊装番型注册 `{path/game_init 或 common_game_init}`
  depends: T070b, （fan 契约卡如 T034；**直依≤6**）
  完成标准: AddFanType→AddFan；SetBasic/Addon+Sort；番 ID 本系列登记段
  约束: 番 ID 用本系列 id_registry 登记段；禁抄他系列段；禁直依每一张 IsFanType* 卡

- [ ] T072 P0 焊装 Start/Op 闭环 `{path/game_init.cpp}`
  depends: T070b, T071
  完成标准: HandleStart；HandleOp 按 proto opType
  约束: 同文件增量

## 阶段 7：CMake 工程接入（新建系列强制）

- [ ] T079 P0 接入 CMake 使本系列可注册目标 `CMakeLists.txt`
  depends: T000
  完成标准: 系列目录扫描含 game_<series>；common_game 源码收集；add_game_targets（或等价）注册 <game>_server（如 *_server_debug）；配置后 REGISTERED_GAMES 非空
  约束: 符合 cmake-short；scaffold≠可编译；禁止只改注释；已有系列只加玩法时通常只补 add_game_targets

## 阶段 8：服务端收尾（非跨端联调）

- [ ] T080 P0 服务端冒烟：开局链+行牌骨架可走通 `{path/game_logic.cpp}`
  depends: （GameLogic 实现卡 + T072 + T079）
  完成标准: OnGameStart→InitStep→Start；HandleMessage 按 lml+增量 XYID 转 Context；无崩溃路径
  约束: path 必须是具体 `.cpp`；双端联调属 integration.md I*；新系列须 depends CMake 卡

---

## 统计

| 优先级 | 数量 |
| --- | --- |
| P0 | {n} |
| P1 | {n} |
| P2 | {n} |
| **合计** | **必须等于上方可解析任务行数** |

## 自检

- [ ] proto 在最前且被 Context/Step 依赖
- [ ] Context 含发包/重连，非仅缓存
- [ ] 无 common+server 双实装；**首款 FanType 在 common**；server **六类 stub** 已出
- [ ] InitStep 焊装并集含 Take/Wait/Result/Chi（有吃）+ 已有 CaiShen/Piao/Tan/GenZhuang/MixCard；焊装卡齐全且直依≤10（超限再拆）
- [ ] FAN 覆盖对齐 `spec_index`（除 001/002）；Config CFG 无跳号
- [ ] OP/HU/SETTLE/BASE/FLOW「覆盖:」对齐 `spec_index`（仅豁免入座/码牌/准备开始，按语义不按死号）；完成标准有规则则必须挂号
- [ ] 无 Wait/Context 错挂；server 覆写含「仅覆写差异」
- [ ] proto/Start·Op 完成标准无 `1001-1009` /「按 proto 100x」；无 `FAN-a~FAN-b`；Config 无 fanList/54 行真相源；Chi 继承 CommonGame*Chi
- [ ] 无跨端 `@client` depends；无联调 I*（应在 integration.md）
- [ ] 统计合计 = 实际任务行数
- [ ] 无 `A-001~029` 范围省略；无单卡 SPEC>5 / 完成标准>5 或>180 字
- [ ] 胡/结算/番型/Action 已四段切（或等价多卡）
- [ ] Data/Config 验收含 AutoProperty；无手写 Get/Set 袋
- [ ] 新系列有 `CMakeLists.txt` 卡（扫描 + common 收集 + add_game_targets；cmake-short）
- [ ] `check_task_md.py --lane server` 退出码 0
- [ ] 已 `mark_lane_status --status tasked --write-index` + `--require-delivery` + `mark_phase --module …`
