# 吃碰杠操作去重清单

> **生成清单，勿当教材。** 由 `xc-test kb --write` 生成，禁止手改。学习脊柱：`_common/README.md`；跨基座发现附录：`_common/CONSUME.md`。
> 数据来自各游戏 operation index/data；`identical`=同名且同功能才过滤，`mode_variant`=仅模式/财神不同，`diverged`=同名但功能不同，`unique`=独有。名=用例维度冒号前，功能=冒号后的功能项。

## 概览

| 动作 | 维度数 | identical | mode_variant | diverged | unique |
| --- | --- | --- | --- | --- | --- |
| chi | 7 | 0 | 0 | 0 | 7 |
| peng | 5 | 0 | 0 | 1 | 4 |
| gang | 24 | 0 | 0 | 4 | 20 |

## 吃

| 用例维度 | 按钮权限 | 边界 | 代表用例 | 同组用例 | 关系 |
| --- | --- | --- | --- | --- | --- |
| 吃操作-不可吃 | 无 | positive | [NJ-CHI-011](../../../10001/operation/data/NJ-CHI-011.md) | — | unique |
| 吃操作-单吃选择 | {吃,过} | positive | [NJ-CHI-001](../../../10001/operation/data/NJ-CHI-001.md) | — | unique |
| 吃操作-多吃选择 | {吃,过} | positive | [NJ-CHI-007](../../../10001/operation/data/NJ-CHI-007.md) | — | unique |
| 吃操作-多吃选择 | {吃,过} → 选组 | positive | [NJ-CHI-005](../../../10001/operation/data/NJ-CHI-005.md) | — | unique |
| 吃杠操作-多吃选择 | {出牌,杠,过} | positive | [NJ-CHI-008](../../../10001/operation/data/NJ-CHI-008.md) | — | unique |
| 吃杠操作-多吃选择 | {吃,过}；{出牌,杠} | positive | [NJ-CHI-012](../../../10001/operation/data/NJ-CHI-012.md) | — | unique |
| 吃碰杠操作-多吃选择 | {吃,碰,杠,胡,过} | positive | [NJ-CHI-004](../../../10001/operation/data/NJ-CHI-004.md) | — | unique |

## 碰

| 用例维度 | 按钮权限 | 边界 | 代表用例 | 同组用例 | 关系 |
| --- | --- | --- | --- | --- | --- |
| 吃碰杠操作-吃碰杠选择 | {吃,碰,杠,胡,过} | positive | [NJ-PENG-010](../../../10001/operation/data/NJ-PENG-010.md) | — | unique |
| 吃碰满两次后第三次无吃碰 | — | positive | [YN-OP-LOU-JIN-CAP](../../../42355/operation/data/YN-OP-LOU-JIN-CAP.md) | — | unique |
| 漏碰：放过后再出同面无碰窗 | — | boundary | [YN-OP-LOU-JIN-BND](../../../42355/operation/data/YN-OP-LOU-JIN-BND.md) | — | unique |
| 碰操作-单碰选择 | {碰,过} | positive | [NJ-PENG-001](../../../10001/operation/data/NJ-PENG-001.md) | NJ-PENG-006(10001/none) | diverged |
| 碰杠操作-碰杠选择 | {吃,碰,杠,胡,过} | positive | [NJ-PENG-011](../../../10001/operation/data/NJ-PENG-011.md) | — | unique |

## 杠

| 用例维度 | 按钮权限 | 边界 | 代表用例 | 同组用例 | 关系 |
| --- | --- | --- | --- | --- | --- |
| 吃碰杠操作-吃碰杠选择 | {吃,碰,杠,胡,过} | positive | [NJ-GANG-012](../../../10001/operation/data/NJ-GANG-012.md) | — | unique |
| 吃碰杠操作-吃碰杠选择：直杠后从墙尾两张里选补 | {吃,碰,杠,胡} | positive | [YN-GANG-012](../../../42355/operation/data/YN-GANG-012.md) | — | unique |
| 杠操作-单杠选择 | {出牌,杠,过} | positive | [NJ-GANG-007](../../../10001/operation/data/NJ-GANG-007.md) | NJ-GANG-016(10001/none) | diverged |
| 杠操作-单杠选择 | {出牌,杠} | positive | [NJ-GANG-020](../../../10001/operation/data/NJ-GANG-020.md) | NJ-GANG-025(10001/none) | diverged |
| 杠操作-单杠选择 | {杠,过} | positive | [NJ-GANG-008](../../../10001/operation/data/NJ-GANG-008.md) | — | unique |
| 杠操作-单杠选择 | {杠,过}；D {胡,过} | positive | [NJ-GANG-013](../../../10001/operation/data/NJ-GANG-013.md) | — | unique |
| 杠操作-单杠选择 | {碰,过} → {出牌,杠}；D {胡,过} | positive | [NJ-GANG-021](../../../10001/operation/data/NJ-GANG-021.md) | NJ-GANG-023(10001/none) | diverged |
| 杠操作-单杠选择：暗杠后从墙尾两张里选补 | {出牌,杠} | positive | [YN-OP-AN-GANG](../../../42355/operation/data/YN-OP-AN-GANG.md) | — | unique |
| 杠操作-单杠选择：有杠权直接出牌 | {杠} | positive | [YN-GANG-016](../../../42355/operation/data/YN-GANG-016.md) | — | unique |
| 杠操作-单杠选择：补杠后从墙尾两张里选补 | {碰} → {出牌,杠}；D {胡,过} | positive | [YN-OP-BU-GANG](../../../42355/operation/data/YN-OP-BU-GANG.md) | — | unique |
| 杠操作-单杠选择：补杠被抢杠胡 | {碰} → {出牌,杠}；D {胡} | positive | [YN-GANG-013](../../../42355/operation/data/YN-GANG-013.md) | — | unique |
| 杠操作-多杠选择 | {出牌,杠,过} | positive | [NJ-GANG-015](../../../10001/operation/data/NJ-GANG-015.md) | — | unique |
| 杠操作-多杠选择 | {出牌,杠,过} → 候选+取消 | positive | [NJ-GANG-017](../../../10001/operation/data/NJ-GANG-017.md) | — | unique |
| 杠操作-多杠选择 | {出牌,杠} | positive | [NJ-GANG-024](../../../10001/operation/data/NJ-GANG-024.md) | — | unique |
| 杠操作-多杠选择 | {出牌,杠} → 连杠 | positive | [NJ-GANG-027](../../../10001/operation/data/NJ-GANG-027.md) | — | unique |
| 杠操作-多杠选择 | {出牌,杠} → 选组 | positive | [NJ-GANG-026](../../../10001/operation/data/NJ-GANG-026.md) | — | unique |
| 杠操作-多杠选择：双暗杠候选后从墙尾两张里选补 | {杠} → {出牌,杠} | positive | [YN-OP-LIAN-BND](../../../42355/operation/data/YN-OP-LIAN-BND.md) | — | unique |
| 杠操作-多杠选择：连杠每段从墙尾两张里选补 | {出牌,杠} → 连杠 | positive | [YN-OP-LIAN-MULTI](../../../42355/operation/data/YN-OP-LIAN-MULTI.md) | — | unique |
| 流局-末局杠补 | {碰,杠,过} | positive | [NJ-GANG-018](../../../10001/operation/data/NJ-GANG-018.md) | NJ-GANG-028(10001/none) | diverged |
| 流局-末局杠补：余22起测可杠并选补 | {碰,杠} | positive | [YN-OP-YUPAI-BND](../../../42355/operation/data/YN-OP-YUPAI-BND.md) | — | unique |
| 流局：余牌未到 0 仍可直杠 | {碰,杠,过} | positive | [YN-OP-YUPAI-DRY](../../../42355/operation/data/YN-OP-YUPAI-DRY.md) | — | unique |
| 碰杠操作-碰杠选择 | {碰,杠,过} | positive | [NJ-GANG-005](../../../10001/operation/data/NJ-GANG-005.md) | — | unique |
| 碰杠操作-碰杠选择：直杠后从墙尾两张里选补 | {碰,杠} | positive | [YN-OP-MING-GANG](../../../42355/operation/data/YN-OP-MING-GANG.md) | — | unique |
| 补牌限制：未选候选不入手不可打 | {出牌,杠} → {出牌}；gang=[] | positive | [YN-OP-HOLD](../../../42355/operation/data/YN-OP-HOLD.md) | — | unique |
