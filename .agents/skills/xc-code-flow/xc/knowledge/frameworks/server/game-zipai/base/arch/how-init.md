# 步骤图装配（how-init）

见对照。

## 1. 对照

- 对照：新增/删除步骤时，Box 与 Gold 两条链怎么焊、动作如何汇入 `ActionStep`、终点怎么收束。
- 不对照：某个 Step 的内部规则、配置值。

## 2. 做法

1. **两条链独立**：`GameInit::InitStep` 按 `game_mode` 分发到 `InitStepForBox` / `InitStepForGold`；任何步骤变更默认两条都改，需求明确只改一条时在详设写明。
2. **Box 链**：
   `StartStep → ZhuangStep → CommGameMixCardStep → [is_god ? SpecfStep → TakeFirstStep : TakeFirstStep] → LiangStep → ActionStep{AfterLiangStep, PlayStep, HuStep}`
3. **Gold 链**：无 `CommGameMixCardStep`；`StartStep → ZhuangStep → [is_god ? SpecfStep : —] → TakeFirstStep → LiangStep → ActionStep{...}`；金币场用 `GoldCommGameStartStep` / `GoldCommGameTakeFirstStep` / `GoldCommGameResultStep` / `GoldCommGameHuStep`。
4. **创建**：`auto step = CreateStep<T>(gi);`，`CreateStep` 内部 `new T(gi)` + `StepManager::AddStep`。
5. **焊边**：线性 `from->AddNext(next)`；多动作并发 `from->AddNexts(action_step, {动作步骤...})`。
6. **动作汇入**：所有行牌动作先汇入 `ActionStep`，由它按权限与 `StepLevel` 仲裁。
7. **回环**：`NextTakeStep → ActionStep{DiscardStep, ChowStep, PungStep, WeiStep, RunStep, TiStep, HuStep}`；`PlayStep → ActionStep{PlayDiscardStep, ...}`；动作完成回 `ActionStep` 或 `NextTakeStep`。
8. **终点**：`HuStep → ResultStep → EndStep`；荒庄走 `OnEndResult()`。
9. **起点**：`SetFirstStep(start_step)` 只设置一次。
10. 新增扩展阶段要同时登记 `GameStateEx` 与 `kStepExNameStrings`。
11. **硬卡**：主清单只列独立 Step；蓝图只给焊装表每个 ②/③ 行写 `### `，正文点名 `CreateStep` 该层类与 `AddNext`；① 复用行不另开蓝图。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `CreateStep<T>(gi)` | 创建并注册 |
| `AddNext` / `AddNexts` | 线性 / 多分支 |
| `SetFirstStep` | 起点 |
| `ActionStep` | 动作仲裁中枢 |
| `NextTakeStep` | 后续摸牌 |
| `ResultStep` / `EndStep` | 结算 / 结束 |
| `OnEndResult()` | 提前收束到结算 |
| `GameStateEx` / `kStepExNameStrings` | 扩展阶段 |

## 4. 反例

1. 只改 Box，漏 Gold。
2. 动作 Step 直接 `AddNext` 到另一个动作 Step，绕过 `ActionStep`。
3. `SetFirstStep` 设成中间步骤。
4. 新增步骤不登记扩展状态/名称。
5. 在 `game_init.cpp` 写规则判定或结算公式。

## 5. RC-*

一类：`RC-ZIPAI-FLOW-BOX-GOLD`。一类：`RC-ZIPAI-FLOW-ACTION-HUB`。一类：`RC-ZIPAI-FLOW-EDGE`。
