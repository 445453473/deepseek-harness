# 步骤名册事实（fact-steps）

见对照。

## 1. 对照

- 对照：框架与公共层有哪些 Step、继承关系、对应状态与职责。
- 不对照：某步内部规则、焊环边。

## 2. 做法

| Step | 头文件 | 基类 | 状态 | 职责 |
| --- | --- | --- | --- | --- |
| `StartStep` | `com_ju.h` | `Step` | `kGameStateStart` | 开局 |
| `ZhuangStep` | `com_ju.h` | `Step` | `kGameStateBanker` | 定庄 |
| `TakeFirstStep` | `com_ju.h` | `Step` | `kGameStateTakeFirst` | 首轮发牌 |
| `LiangStep` | `com_ju.h` | `Step` | `kGameStateLiang` | 亮张、初始提、天胡 |
| `AfterLiangStep` | `com_ju.h` | `Step` | `kGameStateAfterLiang` | 亮牌后 |
| `ResultStep` | `com_ju.h` | `Step` | `kGameStateResult` | 结算 |
| `EndStep` | `com_ju.h` | `Step` | `kGameStateEnd` | 结束 |
| `NextTakeStep` | `com_take.h` | `Step` | `kGameStateTake` | 后续摸牌 |
| `ActionStep` | `com_action.h` | `Step` + `ConAction` | `kGameStateAction` | 动作仲裁 |
| `PlayStep` | `com_play.h` | `PowerStep` | `kGameStateSubPlay` | 出牌 |
| `DiscardStep` | `com_discard.h` | `Step` | `kGameStateDiscard` | 公示张入河并下发通知后，回出牌 / 报听等待 |
| `PlayDiscardStep` | `com_discard.h` | `Step` | `kGameStatePlayDiscard` | 出牌后弃牌后 |
| `ChowStep` | `com_chow.h` | `PowerStep` | `kGameStateSubEat` | 手牌 + 目标张成顺子 / 绞；他人出牌仅下家可吃，明示墙张按规则；含下伙链 |
| `PungStep` | `com_pung.h` | `PowerStep` | `kGameStateSubPeng` | 他人出牌、手中 2 张同牌 → 碰组，扣 2 张后转出牌 |
| `WeiStep` | `com_wei.h` | `PowerStep` | `kGameStateSubWei` | 自摸第 3 张同牌 → 偎组，扣手牌后转出牌 |
| `RunStep` | `com_run.h` | `PowerStep` | `kGameStateSubRun` | 已碰 / 偎 3 张 + 他人打出第 4 张 → 跑组，补 1 张（类明杠） |
| `TiStep` | `com_ti.h` | `PowerStep` | `kGameStateSubTi` | 手牌 4 张同牌，或偎组 + 手牌 1 张 → 提组，补 1 张（类暗杠） |
| `HuStep` | `com_hu.h` | `PowerStep` | `kGameStateSubHu` | 自摸 / 点炮满足胡牌条件 → 算胡息后转结算 |
| `WaitStep` | `com_wait.h` | `PowerStep` | `kGameStateSubWait` | 报听（可选，规则启用才挂）；后续只能按听牌约束出牌 |
| `SpecfStep` | `com_specf.h` | `Step` | `kGameStateSpecf` | 做牌 |
| 公共：`GoldCommGameStartStep` / `GoldCommGameTakeFirstStep` / `GoldCommGameResultStep` / `GoldCommGameHuStep` / `CommGameMixCardStep` | `common_game/com_game/*.h` | 对应框架 Step | 对应/`kGameExStateMixCard` | 金币场与洗牌 |

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `PowerStep` | 需权限/仲裁的步骤基类 |
| `IsBaseStep()` | `Step=true`；`PowerStep=false` |
| `GetLevel()` / `GetPower()` | 优先级 / 权限位 |
| `kStepExNameStrings` | 扩展状态名 |

## 4. 反例

1. 把动作 Step 继承 `Step` 而不是 `PowerStep`。
2. 自建阶段复用父类 `GameState`。
3. 把 `TakeFirstStep` 当 `com_take.h`。

## 5. RC-*

一类：`RC-ZIPAI-STEP-ROSTER`。
