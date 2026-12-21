# 金币场与好友房双模式

见对照。

## 1. 对照

- 对照：同一玩法的金币场与好友房怎么分、用哪个字段区分、差异放哪、需求怎么加金币场差异。
- 不对照：金币场具体税费公式；番型 / 结算分项正文。

## 2. 做法

1. 同一玩法两模式：**游戏逻辑同一套**，`game_id` 必须不同（好友房一个、金币场一个），运行时用 `GetGameMode()` 区分 `kGameModeGold` / `kGameModeBox`；禁止用同一 `game_id` 靠开关切模式。
2. 金币场是好友房的优化：**共享 common 主体**，只加 `Gold*` 覆盖类；禁止复制一套 common，禁止在 common 里加金币场分支。
3. 覆盖方式与常规 Step 一致：`Gold*` 继承对应 `CommonGame*`，只重写差异口；Init 按 `GetGameMode()` 选择 `Gold*`，未覆盖的 Step 继续用 common。配置和玩法差异按需求确定。
4. 金币场可有底分、台费、托管、结算等差异；具体默认值和玩法规则按需求确定。
5. 需求增加金币场差异：金币场有**单独的需求差异文档目录**，由需求方额外生成；`spec_path` 只指向该差异目录，不复制好友房完整需求。
6. `change.yaml` 写 `game_mode: gold` 与 `delta_of: <好友房 module>`；1-spec 以 `delta_of` 模块的 `spec_items.json` 为继承基线，只生成金币场 delta 原子，不重发号。
7. 下游以好友房基线为只读：2-arch 只产差异协议，3-design 只写差异详设，4-code 只落 `Gold*` 覆盖并只编金币场 `game_id`；禁止重跑 / 覆盖好友房。
8. **硬卡**：好友房流程不被金币场改动影响；金币场差异只能落在 `Gold*` 类、金币场配置默认、金币场差异需求中。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `kGameModeGold` / `kGameModeBox` | 运行时模式；来自房间，不是版本文件 |
| `GoldStart` / `GoldTakeFirst` / `GoldResult` | 金币场覆盖类，按 `GetGameMode()` 选 |
| `version/<gold_game_id>.cpp` / `version/<box_game_id>.cpp` | 两模式各自版本文件 |
| `game_mode` / `delta_of` | 金币场模块身份：模式 + 基线模块 |

## 4. 反例

- 同一 `game_id` 用开关区分金币场 / 好友房。
- 为金币场复制一份 common 或改 common 分支。
- 金币场需求改动同步改好友房流程 / 产物。
- 未按需求区分配置差异与实现差异。

## 5. 纪律

- 同玩法双模式靠 `GameMode`，`game_id` 必须分开（`RC-GOLD-MODE`）。
- 金币场差异只覆盖、不复制 common（`RC-GOLD-OVERRIDE`）。
