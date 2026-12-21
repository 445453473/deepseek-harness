# 消息命名与后缀（how-play-affix）

见对照。

## 1. 对照

- 对照：消息名后缀、包名前缀、动作消息在哪一层被消费。
- 不对照：字段内容、业务判定。

## 2. 做法

1. **后缀**：`MsgXxxC` 客户端请求；`MsgXxxS` 服务端广播/回包。`C`/`S` 是方向，不是玩法名。
2. **包名**：C++ 里必须写 `package::MsgXxxC`（如 `base_protocol::MsgPlayC`、`hyshk_protocol::MsgXxxC`），禁止裸 `MsgXxxC`。
3. **头文件**：`#include "protocol/<key>_protocol.pb.h"`；禁止只写文件名。
4. **动作消息**：`MsgChowC` / `MsgPungC` / `MsgWeiC` / `MsgRunC` / `MsgTiC` / `MsgHuC` / `MsgPlayC` / `MsgCancel` / `MsgWaitC` 统一由 `ActionStep` 的 `HandleMessage` 按 `msg_id` 转发到 `OnMsg*C`。
5. **非动作消息**：当前 Step 的 `HandleMessage` 只处理本阶段消息，其余交父类。
6. **字段命名**：沿用 `.proto` snake_case；C++ 访问用 protobuf 生成接口。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `MsgXxxC` / `MsgXxxS` | 请求 / 回包 |
| `package::MsgXxxC` | 带包名 |
| `ActionStep::HandleMessage` | 动作消息入口 |
| `OnMsg*C` | 动作回调 |

## 4. 反例

1. 写裸 `MsgPlayC` 导致命名空间/包解析失败。
2. 动作消息在 `PlayStep` 里另起 `HandleMessage`。
3. 只 include `.proto` 不 include `.pb.h`。
4. 自造 `MsgXxxReq` / `MsgXxxResp` 等非约定后缀。

## 5. RC-*

一类：`RC-ZIPAI-PROTO-AFFIX`。一类：`RC-ZIPAI-PROTO-ACTION-ENTRY`。
