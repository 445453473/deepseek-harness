# 字牌框架枚举速查（ref-enums）

> 只列框架/公共层已有枚举；本局新增枚举放 `game_define.h`，不要改这里的值。

## 1. `GameState`（`zi_frame/define/base_define.h`）

| 枚举 | 含义 |
| --- | --- |
| `kGameStateNone = 1` | 空 |
| `kGameStateStart` | 游戏开始 |
| `kGameStateBanker` | 定庄 |
| `kGameStateTakeFirst` | 发牌 |
| `kGameStateAction` | 操作阶段 |
| `kGameStateTake` | 摸牌 |
| `kGameStateDiscard` | 弃牌/展示 |
| `kGameStateSubEat` | 吃 |
| `kGameStateSubPeng` | 碰 |
| `kGameStateSubWei` | 偎 |
| `kGameStateSubRun` | 跑 |
| `kGameStateSubTi` | 提 |
| `kGameStateSubHu` | 胡 |
| `kGameStateSubPlay` | 出牌 |
| `kGameStateSubWait` | 听/等待 |
| `kGameStateResult` | 结算 |
| `kGameStateEnd` | 结束 |
| `kGameStateSpecf` | 做牌/特殊 |
| `kGameStateLiang` | 亮牌 |
| `kGameStatePlayDiscard` | 出牌后弃牌阶段 |
| `kGameStateAfterLiang` | 亮牌后阶段 |
| `kGameStateCount` | 计数边界 |

扩展阶段用 `common_game/comm_game_define.h` 的 `GameStateEx`，从 `kGameStateCount` 起，并同步 `kStepExNameStrings`。

## 2. `PowerFlag`（操作权，位标志）

| 枚举 | 值 |
| --- | --- |
| `kPowerNone` | `0x0000` |
| `kPowerPassC` | `0x0001` |
| `kPowerPassS` | `0x0002` |
| `kPowerPlay` | `0x0004` |
| `kPowerEat` | `0x0008` |
| `kPowerPeng` | `0x0010` |
| `kPowerWei` | `0x0020` |
| `kPowerRun` | `0x0040` |
| `kPowerTi` | `0x0080` |
| `kPowerHu` | `0x0100` |
| `kPowerWait` | `0x0200` |
| `kPowerAlarm` | `0x0400` |

## 3. `StepLevel`（优先级）

| 枚举 | 值 |
| --- | --- |
| `kStepLevelNone` | `0` |
| `kStepLevelPass` | `1` |
| `kStepLevelPlay` | `10` |
| `kStepLevelWait` | `8` |
| `kStepLevelAlarm` | `9` |
| `kStepLevelEat` | `100` |
| `kStepLevelPeng` | `200` |
| `kStepLevelRun` | `300` |
| `kStepLevelHu` | `400` |
| `kStepLevelTi` | `500` |
| `kStepLevelWei` | `500` |

## 4. `CombType`（组合类型）

| 枚举 | 含义 |
| --- | --- |
| `kCombNone` | 无 |
| `kCombEat` | 吃/顺子 |
| `kCombPeng` | 碰 |
| `kCombWei` | 偎 |
| `kCombRun` | 跑 |
| `kCombTi` | 提 |
| `kCombKan` | 坎 |
| `kCombJiao` | 绞 |
| `kCombPair` | 对子 |
| `kCombSingle` | 单张 |

## 5. 牌值

| 范围 | 含义 |
| --- | --- |
| `1..10` | 小字 1-10 |
| `11..20` | 大字 1-10 |
| `21` | 王霸 `kCvWang` |
| `22` | 牌背 `kCvBack` |

`TFace` 为 `1..10`；`TSuit` 为 `kSuitNone/kSuitSmall/kSuitBig`；`TColor` 为 `kColorNone/kColorRed/kColorBlack`。

## 6. 宿主枚举（`zi_frame/interface/logic_interface.h`）

- `GameStatus`：`kFree`、`kLogicBegin`、`kLogicEnd`、`kServerBegin`、`kSecurityDetect`、`kRandomChair`、`kServerEnd`。
- `GameEndReason`：`kInvalid`、`kNormal`、`kTimeout`、`kVote`、`kQuick`、`kOffline`、`kBot`、`kDead`、`kFilterGame`、`kLogic`、`kLast`。
- `ResultKind`：`kWin`、`kLose`、`kDraw`、`kFlee`。

## 7. 使用约束

- 新增枚举值只追加，不复用旧值。
- 新增 `PowerFlag` / `StepLevel` 前先查是否已有同义位。
- 新增 `CombType` 要同步 `TComb`、拆牌、协议、客户端展示。
- 协议 XYID 与状态号并行生成时先申请租约。
