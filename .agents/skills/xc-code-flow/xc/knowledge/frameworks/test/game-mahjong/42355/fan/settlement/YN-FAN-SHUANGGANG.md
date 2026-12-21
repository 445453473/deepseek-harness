# YN-FAN-SHUANGGANG 结算

## 绑定

| 项 | 值 |
| --- | --- |
| 番型ID | 1027 |
| 语义键 | shuanggang |

## 期望结算

| 胡法 | 赢家 | 放铳 | 番型ID列表 | 番型分 | point | 逐座位净分 | 文案 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 自摸 | 0 | — | [1025, 1027, 1031] | [1, 1, 0] | 4 | 0:12,1:-4,2:-4,3:-4 | 杠上开花+双杠自摸，三家各付 4 |

## 结算绑定

| 项 | 值 |
| --- | --- |
| entry_layer | L1 |
| hu | zimo |
| winner | 0 |
| from_seat | — |
| dealer | 0 |
| resolved_fans | 1025:1:stack;1027:1:base;1031:0:stack |
| channels | — |
| config_overrides | — |

## 分层点算

| 层 | 内容 |
| --- | --- |
| L0 配置变量 | base_score=1; cap=0(不封); players=4 |
| L1 认番解析 | resolved_fans=[1025:1:stack;1027:1:base;1031:0:stack]; consumed=— |
| L2 胡法归类 | hu=zimo; payout_class=zi_mo_class |
| L3 聚合 | agg=pow2_fan; values=[1,1,0]; total_fan=2; theoretical=4 |
| L4 封顶 | actual=4; point=4; is_capped=false; post_cap_extra=0 |
| L5 赔付 | unit=4; payer_seats=[1,2,3]; nets=0:12,1:-4,2:-4,3:-4 |
| L6 并行通道 | channel_deltas=—; final_nets=0:12,1:-4,2:-4,3:-4 |
