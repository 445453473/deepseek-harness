# YN-FAN-ZIYISE 结算

## 绑定

| 项 | 值 |
| --- | --- |
| 番型ID | 1014 |
| 语义键 | ziyise |

## 期望结算

| 胡法 | 赢家 | 放铳 | 番型ID列表 | 番型分 | point | 逐座位净分 | 文案 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 自摸 | 0 | — | [1014, 1016] | [3, 2] | 32 | 0:96,1:-32,2:-32,3:-32 | 字一色+大对子自摸，三家各付 32 |

## 结算绑定

| 项 | 值 |
| --- | --- |
| entry_layer | L1 |
| hu | zimo |
| winner | 0 |
| from_seat | — |
| dealer | 0 |
| resolved_fans | 1014:3:base;1016:2:stack |
| channels | — |
| config_overrides | — |

## 分层点算

| 层 | 内容 |
| --- | --- |
| L0 配置变量 | base_score=1; cap=0(不封); players=4 |
| L1 认番解析 | resolved_fans=[1014:3:base;1016:2:stack]; consumed=— |
| L2 胡法归类 | hu=zimo; payout_class=zi_mo_class |
| L3 聚合 | agg=pow2_fan; values=[3,2]; total_fan=5; theoretical=32 |
| L4 封顶 | actual=32; point=32; is_capped=false; post_cap_extra=0 |
| L5 赔付 | unit=32; payer_seats=[1,2,3]; nets=0:96,1:-32,2:-32,3:-32 |
| L6 并行通道 | channel_deltas=—; final_nets=0:96,1:-32,2:-32,3:-32 |
