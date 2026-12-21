# YN-FAN-GANGKAI_MING_3 结算

## 绑定

| 项 | 值 |
| --- | --- |
| 番型ID | 1015 |
| 语义键 | gangkai-ming-3 |

## 期望结算

| 胡法 | 赢家 | 放铳 | 番型ID列表 | 番型分 | point | 逐座位净分 | 文案 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 自摸 | 0 | — | [1015, 1027, 1031] | [3, 1, 0] | 16 | 0:48,1:-16,2:-16,3:-16 | 三杠上开花+双杠自摸，三家各付 16 |

## 结算绑定

| 项 | 值 |
| --- | --- |
| entry_layer | L1 |
| hu | zimo |
| winner | 0 |
| from_seat | — |
| dealer | 0 |
| resolved_fans | 1015:3:base;1027:1:stack;1031:0:stack |
| channels | — |
| config_overrides | — |

## 分层点算

| 层 | 内容 |
| --- | --- |
| L0 配置变量 | base_score=1; cap=0(不封); players=4 |
| L1 认番解析 | resolved_fans=[1015:3:base;1027:1:stack;1031:0:stack]; consumed=— |
| L2 胡法归类 | hu=zimo; payout_class=zi_mo_class |
| L3 聚合 | agg=pow2_fan; values=[3,1,0]; total_fan=4; theoretical=16 |
| L4 封顶 | actual=16; point=16; is_capped=false; post_cap_extra=0 |
| L5 赔付 | unit=16; payer_seats=[1,2,3]; nets=0:48,1:-16,2:-16,3:-16 |
| L6 并行通道 | channel_deltas=—; final_nets=0:48,1:-16,2:-16,3:-16 |
