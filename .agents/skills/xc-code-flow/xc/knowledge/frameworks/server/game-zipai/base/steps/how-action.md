# 行牌动作与仲裁（how-action）

见对照。

## 1. 对照

- 对照：新增/修改吃碰偎跑提胡出牌时，权限、收包、仲裁、广播、交环怎么接。
- 不对照：具体牌型判定、番型、结算。

## 2. 做法

1. 动作 Step 继承 `PowerStep`：
   - `InitPower()` 清/初始化本动作权限；
   - `Judge()` 判断本座是否有该动作；
   - `MakePower(TPowers&)` 写 `PowerFlag` 与候选组合；
   - `GetLevel()` 返回 `StepLevel`；`GetPower()` 返回 `PowerFlag`。
2. C→S 动作包只由 `ActionStep::HandleMessage` 按 `msg_id` 转发到 `OnMsgChowC/PungC/WeiC/RunC/TiC/HuC/PlayC/Cancel/WaitC`。
3. `OnMsg*C`：`ValidateActionBase` 校验座位/askid/权限，再解析组合，再 `DoAction*`。
4. `DoAction*`：汇总各座响应，按 `GetConActionWeight` / `GetSeatWeight` 选胜者，跳转到对应 Step。
5. 执行成功：更新 `BaseData`（`hands`、`all_combs`、`just_play` 等）→ `Send*` 广播 → `ChangeNextStep`。
6. 失败：返回 `ActionFlag` 码，不改状态。
7. 超时/托管：`TryAuto*` / `ForceAuto*` 与正常入口共用合法集。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `ActionStep` | 收包 + 仲裁 |
| `OnMsg*C` / `DoAction*` | 解析 / 仲裁 |
| `PowerStep` | 动作基类 |
| `PowerFlag` / `StepLevel` | 权限 / 优先级 |
| `ValidateActionBase` | 统一校验 |
| `GetConActionWeight` / `GetSeatWeight` | 权重 |

## 4. 反例

1. 在 `PlayStep` 里另写 `HandleMessage` 收动作包。
2. 客户端组合直接写 `all_combs`。
3. 按消息到达顺序裁决。
4. 超时另造一套合法集。

## 5. RC-*

一类：`RC-ZIPAI-ACTION-ENTRY`。一类：`RC-ZIPAI-ACTION-ARBITRATE`。
