# 10001 番型挂阶

> **角色=挂阶差分**：只记「挂了谁 / 为何未挂」。登记全表见 `index.md`；穷举联接见 `kb-catalog.json`。
> `cli.py kb` 读本表进 catalog。勿在此维护第二套完整用例清单叙事。

## 挂阶

| 用例ID | 阶ID | 基准例 | 挂阶状态 | 来源 |
| --- | --- | --- | --- | --- |

## 未挂

| 用例ID | 理由 |
| --- | --- |
| NJ-FAN-PINGHU | 基座库存；不入阶 |
| NJ-FAN-QIDUI | 基座库存；不入阶 |
| NJ-FAN-DUIDUI | 基座库存；不入阶 |
| NJ-FAN-GANGSHANGHUA | 基座库存；不入阶 |
| NJ-FAN-QIANGGANG | 抢杠胡；胡法键不挂加番阶，只登记 |
| NJ-FAN-QINGYISE | 基座库存；不入阶 |
| NJ-FAN-QINGQIDUI | 基座库存；不入阶 |
| NJ-FAN-GANGSHANGPAO | 基座库存；不入阶 |
| NJ-FAN-DADIAO | 基座库存；不入阶 |
| NJ-FAN-SHIFENG_CHUPAI | 基座库存；不入阶 |

## 不启用

| 阶ID | 备注 |
| --- | --- |
| FAN-NJ-DADUI | 与 FAN-NJ-DUIDUI 同签名，互斥 |

## 说明

基准例由 fan/rules 经 cli.py kb --write 产出，来源已人工确认；源码不符项为服务端缺陷。点炮段属 FAN-DP 套，套在 ladder-list 为 deferred。未入阶卡须列「未挂」，禁止静默漏挂。
