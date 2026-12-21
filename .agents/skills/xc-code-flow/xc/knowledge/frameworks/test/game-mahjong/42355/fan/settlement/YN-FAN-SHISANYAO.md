# YN-FAN-SHISANYAO 结算

## 绑定

| 项 | 值 |
| --- | --- |
| 番型ID | 1009 |
| 语义键 | shisanyao |

## 期望结算

| 胡法 | 赢家 | 放铳 | 番型ID列表 | 番型分 | point | 逐座位净分 | 文案 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 自摸 | 0 | — | [1009, 1029, 1032] | [3, 1, -1] | 8 | 0:24,1:-8,2:-8,3:-8 | 十三幺+鸡归位+有小鸡自摸，三家各付 8 |

## 结算绑定

| 项 | 值 |
| --- | --- |
| entry_layer | L1 |
| hu | zimo |
| winner | 0 |
| from_seat | — |
| dealer | 0 |
| resolved_fans | 1009:3:base;1029:1:stack;1032:-1:malus |
| channels | — |
| config_overrides | — |

## 分层点算

| 层 | 内容 |
| --- | --- |
| L0 配置变量 | base_score=1; cap=0(不封); players=4 |
| L1 认番解析 | resolved_fans=[1009:3:base;1029:1:stack;1032:-1:malus]; consumed=— |
| L2 胡法归类 | hu=zimo; payout_class=zi_mo_class |
| L3 聚合 | agg=pow2_fan; values=[3,1,-1]; total_fan=3; theoretical=8 |
| L4 封顶 | actual=8; point=8; is_capped=false; post_cap_extra=0 |
| L5 赔付 | unit=8; payer_seats=[1,2,3]; nets=0:24,1:-8,2:-8,3:-8 |
| L6 并行通道 | channel_deltas=—; final_nets=0:24,1:-8,2:-8,3:-8 |
