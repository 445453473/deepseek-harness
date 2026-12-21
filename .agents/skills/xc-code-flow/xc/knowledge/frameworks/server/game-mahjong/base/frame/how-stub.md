# 系列 common 与玩法空壳

见对照。

## 1. 对照

- 对照：新系列 `common_game` 从哪拷、首款实现写哪、玩法空类怎么留、文件叫什么；系列文件非空还算不算脚手架。
- 不对照：父类优先怎么选；工程怎么编进来；`CreateStep` / `TestFan` 细则；环上焊哪几条边。

## 2. 做法

1. 新系列不从模板整份另起。系列类只补基类没有的，玩法类只补系列类没有的。脚手架不是父类，也不是已经有的实现。
2. **硬卡**：系列文件非空仍可能是脚手架；禁止因此把焊环 / 挂番 / 组墙写进 `GameInit`。
   首款的实现写在 `game_<series>/common_game/`，类名 `CommonGameXxx`。别把首款业务塞进 `<game>_server`。common 跟 simple 零差（或只差 include / 类名）还是脚手架，该改就改。**不是零差仍可能是脚手架**：环仍留 Chip / Joker、默认听没焊 `WaitStep`，或 `AddFan` 仍只挂脚手架那几个，或 `*_fan_type` 枚举 / 谓词仍只脚手架那几个 = 仍是脚手架，不是父类（`RC-STUB-COMMON` / `RC-INIT-WELD` / `RC-FAN-WELD`）。基类已有的按照父类实现；基类没有的才写在系列类。
   禁止把脚手架整份覆盖成另一套，也禁止只改几个符号就把脚手架当系列资产。**禁止**因系列文件非空就把焊环 / 挂番 / 组墙写进 `GameInit` 交差。
3. 目录别放错：`Logic` / `Init` 放 `common_game/` **根**上，别塞进 `com_game/`。Step 放 `common_game/com_game/`。
4. 玩法侧默认空壳：`class GameXxx : public CommonGameXxx {};`。有这个头文件，就得有这个空类，禁止只留一行 `#include`。没差异别再配空 ctor/dtor `.cpp`。
   **硬卡**：玩法 `GameInit` 无环差异时禁止声明 `InitData` / `InitStep` / `InitSuits`。磁盘已有只调父类的函数必须删。禁止留下「最小模板复用」只转父类。
5. Step 是例外：玩法没差异，头、cpp、收头 include 都别为了对称去造。环上创建系列那个类就行。
6. 系列已经上线、这轮是同系列下一款：别改已经定型的 common 去迁就第二款。差异只写玩法 override；没写进 acceptance 的差异，别标 ②。
7. `game_logic` 不一样：这里要做成员装配、`DYNAMICCREATE`、协变 getter。好友房 JSON 在玩法 `LoadBox` 解，金币场在玩法 `LoadGold` 解，解完 `Set` 到对应层 Config。没差异的业务转给 common。
8. 别在玩法再抄一套和 common 一样的 Step。别在玩法再声明一套系列已经有的 `AutoProperty`。Algorithm / FanType / Data / Config / Context 的实装在 common，玩法默认空 stub。这张卡不写 `TestFan` / `MakeFanFuncParams` 怎么做。
9. 计分模块不是脚手架。`CommonGameScoreMgr` 按计分卡写进本系列 `game_<series>/common_game/`。`game_simple` 的 init / 杠 / 结算可以引用它，模板却没有这份文件，已落地系列也不一定有。禁止补回 `game_simple` 再标复用。禁止因为模板缺文件标 `upstream_blocked`。本系列公共层已经调用它，就在本系列补文件。禁止删 include、条件编译、跳过构建让工程带病编译。

## 3. 符号

系列层（首款写这里）：

| 符号 | 路径 / 用法 |
| --- | --- |
| `CommonGameXxx` | `game_<series>/common_game/`；系列类 = `CommonGame` + 主题 |
| `CommonGameLogic` / `CommonGameInit` | `common_game/` 根，禁止写入 `com_game/`；环 / 挂番仍像 simple 就覆盖本文件 |
| `CommonGameXxx` | 系列 Step 类（覆盖与自建都不带 `Step`） |
| `common_game_define.h` | 系列枚举 / 常量 |
| `CommonGameScoreMgr` | 本系列 `common_game/`；不是脚手架；禁止补回 `game_simple` |

玩法层（默认空壳）：

| 符号 | 路径 / 用法 |
| --- | --- |
| `GameXxx` | `class GameXxx : public CommonGameXxx {}` |
| `GameAlgorithm` | `<game>_server/game_algorithm.h` |
| `GameContext` | `<game>_server/game_context.h` |
| `GameInit` | `<game>_server/game_init.h`（头 stub；焊装 / 组墙 / 挂番在系列 Init；禁止因系列非空就 override） |
| `GameFanType` | `<game>_server/game_fan_type.h` |
| `ServerData` | `<game>_server/server_data.h` |
| `ServerConfig` | `<game>_server/server_config.h` |
| `GameAIModelLogic` | `<game>_server/ai_model_game/replay/game_ai_model_logic.h` |
| `GameScenarioLogic` | `<game>_server/ai_model_game/scenario/game_scenario_logic.h` |
| `DYNAMICCREATE` | 只在玩法 `game_logic` |
| `LoadBox` / `LoadGold` | 玩法 `game_logic` 解 JSON，然后 `Set` |

别自造 `game_server_data.*` / `game_server_config.*`。回放和场景各写各的，别互相 include。系列已有对应类时玩法不得绕过它。

## 4. 反例

1. 首款实现写进玩法目录，`common_game` 只剩一份没改过的 simple 拷贝。
2. 把 simple 拷来的脚手架当成现成资产，迁就它不改。
3. `Logic` / `Init` 写进 `com_game/`。
4. 系列已上线，为了第二款去改定型 common。
5. 文件里只有 `#include`，没有空类。
6. 没差异还配空 ctor/dtor `.cpp`。
7. 没差异却为对称造玩法 Step 头 / cpp / 收头 include。
8. 玩法再抄一套和 common 一样的 Step。
9. 自造 `game_server_data.*` / `game_server_config.*`。
10. `DYNAMICCREATE` 写在非 `game_logic`。
11. 回放和场景 stub 互相 include。
12. 系列环仍留 Chip / Joker、或默认听没焊 `WaitStep`，却把整段重焊写进 `GameInit`。
13. `AddFan` 仍只挂脚手架那几个，却当已落盘不覆盖系列。
14. 把 `common_game_score_mgr.*` 补回 `game_simple`，或因为模板没有这份文件就标 `upstream_blocked`。

## 5. RC-*

一类：`RC-STUB-COMMON`。一类：`RC-STUB-EMPTY`。一类：`RC-STUB-PATH`。
