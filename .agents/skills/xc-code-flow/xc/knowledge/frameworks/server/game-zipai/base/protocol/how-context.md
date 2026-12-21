# 协议上下文（how-context）

见对照。

## 1. 对照

- 对照：发送、填充、重连场景分别写在哪一层，什么时候 override。
- 不对照：消息字段的业务含义、客户端表现。

## 2. 做法

1. `BaseContext` 提供通用 `Send*` / `FillMsg*` / `HandleMessage` / `SendSceneOnRelink*`。
2. `CommGameContext` 负责公共玩法的重连与虚拟分：`SendTakeFirstByRelink`、`SendVsPlayerInfo`、`SendMixCard`、`FillMsgVsPlayerInfo`。
3. `GameContext` 只补本玩法差异：override 对应 `SendSceneOnRelink*` 或 `FillMsg*`。
4. 重连先补基础场景（`StartGame`、`JuData`、`WallCards`、`PlayerCards`、`OutCards`、`TurnData`），再补阶段特有（`Power`、`Clock`、`WaitInfos`、`FlowRecords`）。
5. 广播用 `Send*`，点对点用带 `seat` 的 `Send*`；重连场景按接收者裁剪可见信息。
6. 新消息先有 `.proto`，再加 `Send`/`Fill`；不要在 Step 里直接拼 protobuf。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `BaseContext` | 通用收发与重连 |
| `CommGameContext` | 公共重连/虚拟分 |
| `GameContext` | 玩法差异 |
| `SendSceneOnRelink*` | 阶段重连 |
| `FillMsg*` | 填充消息 |
| `SendMessage` / `SendScene` | 出口 |

## 4. 反例

1. 在 `PlayStep` 里直接构造并发送 protobuf。
2. 重连只补手牌，不补当前阶段与操作权。
3. 新协议只加 `Send`，不加重连。
4. 把所有内部数据广播给所有座位。

## 5. RC-*

一类：`RC-ZIPAI-CONTEXT-SEND`。一类：`RC-ZIPAI-CONTEXT-RELINK`。
