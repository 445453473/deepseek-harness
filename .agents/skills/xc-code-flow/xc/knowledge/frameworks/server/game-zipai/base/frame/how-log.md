# 日志写法（how-log）

见对照。

## 1. 对照

- 对照：日志宏、参数个数、可复现字段。
- 不对照：日志内容规范、告警级别策略。

## 2. 做法

1. 宏：`LOGE` / `LOGI` / `LOGD` / `LOGW`；`LOGE` 两参（消息、错误码），其余一参字符串。
2. 要拼值先 `CommonUtils::Format` / `FormatR` 收成一个 `std::string`，再交给宏；禁止 `LOGD(fmt, a, b)`。
3. 关键链路日志带 `round_id`：`CommonUtils::FormatR(GetRoundID(), "...")`。
4. 牌/座位/阶段日志用 `TComb::ToString()`、`GetGameStateString()` 等既有格式化，不重复造。
5. 不在循环里打全量牌墙；只打差异或计数。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `LOGE(msg, code)` | 两参 |
| `LOGI` / `LOGD` / `LOGW` | 一参字符串 |
| `CommonUtils::Format` / `FormatR` | 拼字符串 |
| `TComb::ToString()` | 组合日志 |

## 4. 反例

1. `LOGD("x=%d y=%d", x, y)`。
2. 日志里直接解引用空指针。
3. 无 `round_id` 的关键流程日志。
4. 每个摸打回合打印整副牌墙。

## 5. RC-*

一类：`RC-ZIPAI-LOG-ARITY`。一类：`RC-ZIPAI-LOG-TRACE`。
