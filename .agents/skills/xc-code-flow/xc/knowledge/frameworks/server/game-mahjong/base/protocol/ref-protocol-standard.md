# 标准协议集（②系列 / ③玩法）

## 1. 作用

- 每款麻将在 2-arch 必须定义下列标准协议；缺项即协议未交卷。
- 字段语义以框架 `lml_protocol.proto` 为准；玩法只增分项行，不改基类字段语义。

## 2. 必备消息

| 消息 | 层 | 方向 | 必备字段 | 用途 |
| --- | --- | --- | --- | --- |
| `MsgGameConfig` | ② | S→C | 创房配置全量 key | 进桌下发一次，每只 Relink 携带 |
| `MsgSettle` | ② | S→C | 见 §3 | 每小局结算袋 |
| `MsgMixCard` | ② | S→C | 触发座集合 | 好友房必备；需求未写洗牌也保留 |
| `Msg*Flow` | ② | S→C | `flag`/`seat`/对象座/计数值 | 局内中间状态按变化单条广播，按需 |
| 本层 Relink / Idle | ② | S→C | 系列从基类拿一只再加差量 | 玩法无差量则按照父类实现；Idle 继承 |

## 3. 结算消息形状（硬卡）

1. `end_type` 必带，取值覆盖自摸、点炮、抢杠、黄庄、解散终止。
2. 胡牌行用 `repeated lml_protocol.MsgHuItem`：胡张、番型、倍数、胡方式都在其中，禁止平铺。
3. 输赢明细用 `repeated lml_protocol.WinLost`：按座 delta + 倍数 + 封顶状态。
4. 累计积分用 `lml_protocol.MsgPlayerScore`；按座牌面用 `repeated lml_protocol.MsgHands`。
5. 玩法分项行（自摸/点炮/杠分/承包等）单独一行消息，带归属座、来源座、得失分、倍数、承包标识。
6. 财神用 `lml_protocol.MsgJoker`，余牌数用整型字段。

## 4. 中间状态通知

- 中间状态通知按业务对象取语义名（`Msg<业务对象>Notify`），禁止用 `Msg*Flow` 表达非流水语义；`Msg*Flow` 只用于行中流水（`FlowRecord`）。具体名字落在名册，本卡不点名。
- 基类 `MsgNotifyInfo` / `MsgActionNotify` 值域不含该状态时，禁止硬塞常量或改框架枚举。
