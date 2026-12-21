# YN-FAN-GANGKAI_MING_2 结算

## 绑定

| 项 | 值 |
| --- | --- |
| 番型ID | 1022 |
| 语义键 | gangkai-ming-2 |

## 期望结算

| 胡法 | 赢家 | 放铳 | 番型ID列表 | 番型分 | point | 逐座位净分 | 文案 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 自摸 | 0 | — | [1022, 1027, 1031] | [2, 1, 0] | 8 | 0:24,1:-8,2:-8,3:-8 | 双杠上花+双杠自摸，三家各付 8 |

## 结算绑定

| 项 | 值 |
| --- | --- |
| entry_layer | L1 |
| hu | zimo |
| winner | 0 |
| from_seat | — |
| dealer | 0 |
| resolved_fans | 1022:2:base;1027:1:stack;1031:0:stack |
| channels | — |
| config_overrides | shuang_gang_shang_hua=2 |

## 分层点算

| 层 | 内容 |
| --- | --- |
| L0 配置变量 | base_score=1; cap=0(不封); players=4; shuang_gang_shang_hua=2 |
| L1 认番解析 | resolved_fans=[1022:2:base;1027:1:stack;1031:0:stack]; consumed=— |
| L2 胡法归类 | hu=zimo; payout_class=zi_mo_class |
| L3 聚合 | agg=pow2_fan; values=[2,1,0]; total_fan=3; theoretical=8 |
| L4 封顶 | actual=8; point=8; is_capped=false; post_cap_extra=0 |
| L5 赔付 | unit=8; payer_seats=[1,2,3]; nets=0:24,1:-8,2:-8,3:-8 |
| L6 并行通道 | channel_deltas=—; final_nets=0:24,1:-8,2:-8,3:-8 |
