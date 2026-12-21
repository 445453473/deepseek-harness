# 设计落点路由（ref-design-route）

见对照。

## 1. 对照

- 对照：一条字牌需求应该落到哪个文件、哪一层、哪个类。
- 不对照：类内部函数体、具体规则数值、客户端表现。

## 2. 做法

1. **三层只读边界**：`src/zi_frame`（框架，只读）→ `src/game_paohuzi/common_game`（公共层，已有文件只读、允许新增）→ `src/game_paohuzi/<game>_server`（玩法层，生成目标）。
2. **落点表**：

| 需求类型 | 落点 | 单元 |
| --- | --- | --- |
| 枚举/常量/扩展状态 | `game_define.h`（通常只 `#include "common_game/comm_game_define.h"`，必要时追加） | `define` |
| 步骤图/焊环 | `game_init.cpp` 的 `InitStepForBox` / `InitStepForGold` | `init` |
| 创房/金币默认值 | `server_config.cpp` 的 `InitConfigByBox` / `InitConfigByGold` | `config` |
| 运行时字段 | `server_data.h` / `server_data.cpp`，重写 `ResetRound` | `data` |
| 规则判定/拆牌/胡息 | `game_algorithm.cpp` 覆盖 `Algorithm` / `CommGameAlgorithm` 虚函数 | `algorithm` |
| 重连/场景组装 | `game_context.cpp` 覆盖 `SendSceneOnRelink*` | `context` |
| 生命周期/配置加载/消息入口 | `game_logic.cpp` 的 `OnGameStart` / `LoadBoxJsonConfig` / `HandleMessage` | `logic` |
| 本玩法协议 | `protocol/<key>_protocol.proto` | — |
| 注册 | `version/<game_id>.cpp` | — |
| 构建 | 根 `CMakeLists.txt` 按 `version/*.cpp` 自动注册，无需逐个加 target | — |

3. **框架已有能力先查 `zi_frame`**：`Step` / `PowerStep` / `ActionStep` / `StartStep` / `ZhuangStep` / `TakeFirstStep` / `LiangStep` / `NextTakeStep` / `PlayStep` / `DiscardStep` / `ChowStep` / `PungStep` / `WeiStep` / `RunStep` / `TiStep` / `HuStep` / `WaitStep` / `ResultStep` / `EndStep`。
   推荐及超时代选各按需求、基线判断；需要算法推荐时将原卡路由到 algorithm 与调用步骤。候选下发或协议字段不单独决定算法职责；依据不足时登记缺口，不猜策略。
4. **公共层已有能力先查 `common_game`**：`GoldCommGameStartStep`、`GoldCommGameTakeFirstStep`、`GoldCommGameResultStep`、`GoldCommGameHuStep`、`CommGameMixCardStep`、`CommGameServerConfig/Data/Context/Algorithm`。
5. **只写差异**：玩法类默认 `public CommGameXxx {}` 或 `public XxxStep`，只在确有差异时 override。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `src/zi_frame` / `src/game_paohuzi/common_game` / `src/game_paohuzi/<game>_server` | 三层目录 |
| `GameInit::InitStepForBox` / `InitStepForGold` | 步骤图唯一落点 |
| `ServerConfig::InitConfigByBox/Gold` | 配置默认值唯一落点 |
| `GameInit::InitAlgorithm` | 番型开关/倍率装配 |
| `version/<game_id>.cpp` | 游戏注册 |

## 4. 反例

1. 在 `zi_frame` 里加玩法分支。
2. 改 `common_game` 已有文件。
3. 在 `game_init.cpp` 写规则判定或结算公式。
4. 复制一个现有玩法目录后不删无关字段。
5. 只生成玩法代码，不建 `version/<game_id>.cpp`。

## 5. RC-*

一类：`RC-ZIPAI-ROUTE`。一类：`RC-ZIPAI-READONLY`。
