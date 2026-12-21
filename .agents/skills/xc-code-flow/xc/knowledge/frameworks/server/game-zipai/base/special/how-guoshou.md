# 过手 / 禁张（how-guoshou）

见对照。

## 1. 对照

- 对照：玩家选择“过”之后，本巡/本局还能不能对同一张牌吃碰胡。
- 不对照：动作优先级、结算。

## 2. 做法

1. 过牌时写对应列表：
   - 过吃：`AddPassedChiCard(seat, card)`；
   - 过碰：`AddPassedPengCard(seat, card)`；
   - 过胡：`AddPassedHuCard(seat, card)`。
2. 再次授权前查：`IsPassedChiCard` / `IsPassedPengCard` / `IsPassedHuCard`。
3. 开关：`is_xun_limit_hu`、`is_xun_limit_pung`（吃默认限制，按需求）；`is_xun_limit_hu_add_fan` 只影响加番，不改能否胡。
4. 清空：每巡/每局按 `ClearRuleMarks()` 口径；不要把过手记录写进跨局字段。
5. 低优先级动作抢先时，按已有规则为高优先级已过家补记（`RecordPassedChiForHigherPriorityCancel`）。
6. 禁张：`jin_zhang_seat` = 打出偎牌的人；`ChowStep` / `PungStep` 检查该座本巡不能吃碰。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `AddPassedChiCard` / `IsPassedChiCard` | 过吃 |
| `AddPassedPengCard` / `IsPassedPengCard` | 过碰 |
| `AddPassedHuCard` / `IsPassedHuCard` | 过胡 |
| `ClearRuleMarks` | 清规则标记 |
| `jin_zhang_seat` | 禁张座 |

## 4. 反例

1. 过牌不记录，下一步又给同一张牌权限。
2. 过手记录跨局残留。
3. 禁张判断成“被偎的人”。
4. 过手胡同时禁了碰吃。

## 5. RC-*

一类：`RC-ZIPAI-GUOSHOU-RECORD`。一类：`RC-ZIPAI-JINZHANG-SEAT`。
