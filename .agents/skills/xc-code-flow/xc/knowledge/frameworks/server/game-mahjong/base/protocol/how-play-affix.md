# 出牌附带值的计算与回放

见对照。

## 1. 对照

- 对照：已落盘 proto 把提交口冻为“走原动作 C 字段”时，这个附带值由谁算、值域怎么登记、回放怎么还原；状态机方向的“过 / 亮”与出牌附带值怎么区分。
- 不对照：走原动作 C 字段还是独立三跳（这是协议合同，由已落盘 proto 冻结）；出牌合法性；失败码；消息分层与 Relink。

## 2. 做法

1. **先认已冻的提交口**：已落盘 proto 写的是原动作 C 字段（如 `<PlayC>.flag`）才走本卡；写的是独立三跳就按独立三跳，本卡不改选型。附带值的解析 / 校验 / 分发只在 `ActionStep::OnMsgPlayC`；等待步只发候选 / 权限，不解析出牌附带值。
2. **本巡值由系列算**：overlay `AdjustPlayFlag(seat, card_values, proto_askid, default_flag)`（`ai_model/scenario/scenario_logic.h`），默认取回放 `ActionItem.flag`。正常对局与回放共用这一口，不是只给 AI 路径。Step / Context 不另 `set_flag`。
3. **值域按已冻规则**：`<PlayC>.flag` 只是承载字段，不是值域；值域可以是动作枚举、组合号或位掩码。是枚举时，公共段与系列段（`scenario_<series>_enums.proto`）由 define / 协议冻结点决定，公共段已占值不改义，系列私有值先登记占位；是组合号 / 位掩码时按已冻号段与编码规则，禁止魔法数，也不能套 `ActionFlag` 枚举。
4. **回放必须能还原**：值能从 `ActionItem.flag` 还原；还原不出就不能只靠该字段承载。
5. **状态机方向的「过 / 亮」用消息自己的字段**（如 `<ActionC>.<status_field>`），不要和出牌附带值共用同一字段；字段名按已落盘 proto，不一定叫 `flag`。若某只 `S` 之后还要靠它 `ChangeNextStep` / 失败回执，它就不是展示-only，不能只靠出牌 flag。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `<PlayC>.flag` | 已冻为原动作附带值时，出牌附带值的承载字段；不是所有玩法都必须 |
| `AdjustPlayFlag(...)` | 系列算本巡值的口；默认取 Fixture |
| `ActionItem.flag` | 回放侧还原来源；对不上就是漏记 |
| `ActionStep::OnMsgPlayC` | 出牌附带值的解析 / 校验 / 分发入口；等待步不解析 |
| `ActionFlag` / `<Series>ActionFlag` | 仅值域是动作类型时用；组合号 / 位掩码不用；公共 / 系列归属按冻结点，KB 不写具体值 |
| `<ActionC>.<status_field>` | 状态机方向字段；与出牌附带值分开 |

## 4. 反例

1. 已落盘 proto 还没冻就按 flag 写，或已冻独立三跳又改回 flag。
2. 系列自定值不登记，和公共段已占值撞号。
3. Step 里直接 `set_flag(数字)`，绕过 `AdjustPlayFlag`，回放对不上。
4. 用 flag 承载需要回执的选择结果，客户端拿不到失败回包。
5. 「过 / 亮」状态字段与出牌附带值混成一个字段。
6. 回放侧只按 `ActionItem.flag` 复原，却漏记系列私有值。

## 5. RC-*

一类：`RC-PLAY-AFFIX-VALUE`。一类：`RC-PLAY-AFFIX-RT`。
