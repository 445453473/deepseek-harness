# Step 钩子与交环（how-step-hook）

见对照。

## 1. 对照

- 对照：进入、等待、超时、托管、重连、结束分别该在哪个钩子做，怎么交下一阶段。
- 不对照：动作规则、权限优先级。

## 2. 做法

1. **进入**：`Execute()`；需要等人时 `StartWait(GetSvrCfg()->GetStartWaitTime())` 开窗，并配 `DealTimeOutAction`。
2. **交环**：`ChangeNextStep(合法座, GetNextStep())` 或 `ChangeNextStep(合法座, 目标 Step*)`；禁止直接调另一只 Step 的业务口。
3. **结束本局**：`OnEndResult()`；禁止把 `GetNextStep()` 当结算。
4. **动作完成**：`DoActionEnd()` 只在 `ActionStep`；不要在 `*KongStep` 等写。
5. **超时**：`DealTimeOutAction(seat)` 必须与正常 `OnMsg*` 走同一条落账+交环；先调父类。
6. **托管**：`DealAutoAction(seat)`；自动选择必须与正常合法集一致。
7. **重连**：`OnRelink(seat)` 只补当前座场景；有状态阶段必须实现。
8. **离开**：`End()`，不是 `OnEnd`；不要在 `End` 里推进阶段。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `Execute` | 进入 |
| `StartWait` / `DealTimeOutAction` | 等待窗 / 超时收口 |
| `ChangeNextStep` | 交环 |
| `OnEndResult` | 本局结束 |
| `DoActionEnd` | 仅 ActionStep |
| `DealAutoAction` / `OnRelink` / `End` | 托管 / 重连 / 离开 |

## 4. 反例

1. `Execute` 裸 return，不交环。
2. 超时只改手牌不交环。
3. `End` 里 `ChangeNextStep`。
4. `OnRelink` 扫全员。

## 5. RC-*

一类：`RC-ZIPAI-STEP-HOOK`。一类：`RC-ZIPAI-STEP-TIMEOUT`。
