# 测试客户端 / 模拟器 / TS 无头客户端怎么写

见对照。

## 1. 对照

- 对照：C++ 模拟器与 TS 无头测试客户端的边界、目录、客户端生成、服务启动配置、自动化命令、随机回归判据、每轮生成留痕。
- 不对照：服务端 Step 语义、玩法规则、协议字段值域。

## 2. 做法

1. 边界：测试客户端只放 `proj_win32/simulator/`，禁止写入 `src/`；服务端逻辑不因测试客户端改 `src/`；测试客户端按系列 / 游戏拆分，禁止多游戏共用一个 `cpp`。
2. 目录：`config/<series>/<game>/` 放 `simulator_rule.json` / `simulator_client.json`；`main/generated/<series>/<game>/` 放 `auto_client.h` / `auto_client.cpp`；`ai_replays` / `ai_scenario` / `hu_replay` 按模式分目录。`auto_client_factory.h` 在多玩法分支里按 `GAME_*` 宏选当前编译玩法；vcxproj 只编译当前 `Debug_<game>`。
   **硬卡**：`auto_client_factory.h` 的宏分支集合与 `src/game_*` 下已有 `auto_client.h` 的玩法集合一致，禁止只留当前编译玩法一支；玩法删除后其 `auto_client.*`、`simulator_client.json`、空回放目录必须一并清除，手写 `simulator_rule.json` 不删。
3. 客户端生成：每个游戏一个 `AutoTestClient`，`Start()` 用 `RegisterMsg(id, ...)` 注册本游戏协议；收到 S→C 后解析 `Rec` → 按映射填 `C` → `SendMsgToServer`。只允许 `Rec`/`C` 成对或 proto 标 `S<-->C` / `C<-->S` 的同消息回包；无映射只记录，禁止伪造回复。
4. 启动配置：`game_rule_config.cpp` 不写死规则；启动按 `config/<series>/<game>/simulator_rule.json` 读 `default_rule` / `game_rule`（box / gold）、`gold_game_id` / `room_game_id`、`entrance_config`；缺配置明确报 `missing game config`，禁止静默用别的游戏规则。
   **必须**把 `default_rule` 的 `box` / `gold` 写成含有效字段的非空对象；空对象时 `game_server.cpp` 会跳过 `OnGameStart`，只停在「所有玩家已就位」之后。
5. 自动化：`--mode` 支持 `simulator / replay / ai / scenario / all`；测试客户端动作不能写死，`MsgPower` 在合法动作里随机选、重复字段 / 组合随机取值；冒烟只判退出码与 `LOGE/ERROR`，分值断言来自 `settle_matrix` / `assertions` / `rule_ledger`。
6. 随机回归与留痕：`run_random_loop.py --times 10 --timeout 180` 的判据是进程 `exit=0`、stdout 含「游戏流程执行完毕」、无 `LOGE/ERROR/assert`、未「达到最大帧数」。每轮生成必须记编译轮次、首个错误码、改动点、回归命中日志与根因；失败轮次禁止只写「已修」。挂死签名 `ActionStep::DealTimeOutAction ... power=0` + `Choose::testAutoPlay have no power play` 优先查该座是否只发 wait 权、没给同次出牌权；禁止用 `DealTimeOutAction` 强行 `ChangeNextStep` 兜底。
7. 禁止：禁止改 `src/` 下服务端代码；禁止多游戏共用一个客户端 `cpp`；禁止把规则 JSON 硬编码回 `game_rule_config.cpp`；禁止在协议映射未确认时编造回复。

### TS 无头客户端

1. 边界：通用层只放 `test-client-core`，玩法协议和 Robot 放 `game_<family>/test-client/<game>/`，禁止把某个游戏的牌型或动作写进通用层。
2. 每游戏独立：新游戏在本游戏目录放 `protocol.ts` 和 `<game>-robot.ts`，继承同系列 Robot；同系列共享常量从系列基准玩法目录引，禁止写进别的玩法文件。
3. 自动发现：`<game>-robot.ts` 导出 `robotWhen`（`family` / `series` / `gameName` / `priority`）和 default Robot 类；`RobotManager` 启动时扫 `game_*/test-client/**/*-robot.ts` 动态加载，按 `priority` 从具体到泛化取首个命中，未命中落 family 基类。新增玩法禁止改 `robot-manager.ts`。
4. 系列值：`robotWhen.series` 取运行时 `GAME_SERIES`（来自 `games/<game_id>.json` 的 `series`），不取 profile 内部标识；禁止写别名分支（`|| series === "<alias>"`）凑命中。
5. 接收：本游戏 Robot 自己处理配置、结算、`MsgPower`、`MsgPlayS`、`MsgActionNotify`；没有 proto 依据的消息不伪造。
6. 操作返回：按胡、杠、碰、吃、报听、过、出牌的顺序回应；手牌只在 `MsgPlayS` 后移除，被拒后在 `MsgActionNotify` 换牌重试。
7. 启动：走 `run_random_loop.py --game-id <game_id>` 或 `docker compose --profile test-client run`；判据是 stdout 出现 `GAME DONE`、最后消息为结算、报告 `failed=0`。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `simulator_rule.json` | 模拟服务启动规则；`game_rule` 只放创房规则，模拟器服务配置另放顶层 key |
| `simulator_client.json` | 客户端回复映射 |
| `run_random_loop.py` | 随机开局→结束回归；判据见做法第 6 步 |
| `MsgPower` | 操作权包；自动客户端只在这里选合法动作 |
| `ProtocolSession` / `Robot` / `RobotManager` | TS 客户端的连接、生命周期和游戏选择 |
| `MsgPlayS` / `MsgActionNotify` | TS 客户端手牌同步和失败重试 |
| `LOGE` / `ERROR` / `assert` | 冒烟失败关键词 |

## 4. 反例

1. 把测试客户端写进 `src/`，或让服务端逻辑为测试改 `src/`。
2. 多个游戏共用一个 `auto_client.cpp`，或用 `--mode` 以外的暗号切游戏。
3. 用 `DealTimeOutAction` force pass 掩盖 `power=0` 挂死，不补同次 play 权。
4. `default_rule` 的 `box` / `gold` 写成 `{}`，模拟器停在「所有玩家已就位」之后，不调 `OnGameStart`。
5. 单游戏重生成后 factory 只剩当前玩法一支，其余玩法静默落到空壳 `AutoTestClient`；或删玩法后不清理其生成物。
6. 把 TS 玩法写进 `test-client-core`，或改 `robot-manager.ts` 加分支、用非运行时 `series` 值或别名凑命中，导致换游戏必须改通用层。
7. TS 新游戏只继承通用 `Robot`，没有自己的协议接收和 Power 分支，发牌后卡住。
8. 发送 `MsgPlayC` 就删手牌、或压根不处理 `MsgActionNotify`：一次非法出牌后手牌与服务端不一致，并一直等到 watchdog 超时。

## 5. RC-*

一类：`RC-TEST-CLIENT-LOOP`。
