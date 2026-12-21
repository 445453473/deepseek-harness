# 回放验证接法（how-replay）

见对照。

## 1. 对照

- 对照：新增协议/阶段后，回放验证需要补哪些分类与字段比对。
- 不对照：回放文件格式、OSS 工具。

## 2. 做法

1. 新协议先在 `ClassifyServerMsg` 归类：
   - 流程核心 → `kStrictPush`；
   - 通知类 → `kOptionalPush`；
   - 握手 → `kAutoReply`；
   - 权限/做牌 → `kReplayReply`。
2. 权限类补 `GetReplySeats` / `FindReplyRangeEnd`，保证 C→S 注入范围正确。
3. 新字段补 `VerifyMsgFields`；仅新增字段时走兼容回退。
4. 新阶段补 `SendSceneOnRelink*`，回放重连才能对齐。
5. 严格模式回归用同版本录像；兼容模式用于历史录像。
6. 失败即停：单局失败不继续该包厢剩余局。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `ClassifyServerMsg` | 协议分类 |
| `GetReplySeats` / `FindReplyRangeEnd` | 注入范围 |
| `VerifyMsgFields` | 字段比对 |
| `SendSceneOnRelink*` | 重连场景 |

## 4. 反例

1. 新协议默认归到 `kStrictPush`，导致历史录像误报。
2. 只补发送不补重连。
3. 严格模式拿旧录像跑。

## 5. RC-*

一类：`RC-ZIPAI-REPLAY-CLASSIFY`。
