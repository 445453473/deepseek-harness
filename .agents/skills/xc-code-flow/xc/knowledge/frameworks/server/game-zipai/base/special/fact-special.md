# 字牌特殊规则事实（fact-special）

见对照。

## 1. 对照

- 对照：字牌特有规则在框架/公共层的落点与开关。
- 不对照：某玩法是否开启、具体数值。

## 2. 做法

| 规则 | 落点 | 开关/字段 |
| --- | --- | --- |
| 过手（忍吃/忍碰/忍胡） | `ActionStep` 记录 + `ChowStep/PungStep/HuStep` 判定 | `is_xun_limit_hu`、`is_xun_limit_pung`、`is_xun_limit_hu_add_fan` |
| 禁张（偎牌方本巡不能吃碰） | `ChowStep` / `PungStep` 检查 `jin_zhang_seat` | `enable_jin_zhang` |
| 一五十 | `Algorithm::FindYiWuShiCards` / `TestEat` | `enable_yi_wu_shi` |
| 下伙 | `Algorithm::TestEatWithXiaHuo`、`ChowStep::ApplyXiaHuoChain` | — |
| 亮张胡 | `HuStep::JudgeLiangHu`、`LiangStep` | `enable_liang_card`、`enable_liang_hu_all` |
| 天胡/地胡/海底胡 | `HuStep::JudgeStwkTianHu` / `LiangStep`、`Algorithm::IsTianHu/IsDiHu` | `enable_tian_di_hai_di_hu`、`three_ti_five_kan_zimo_require_liang` |
| 飘胡/卡胡 | `HuStep` 判定 + `fan` | `enable_maohu`、`enable_ka_hu`、`ka_hu_*` |
| 飘分 | `BaseData::piao_fen` + 结算 | 房间配置 |
| 八块 | `Step::IsBaKuai` | `enable_ba_kuai` |
| 自动提 | `Step::ApplyAutoTiIfNeeded`、`LiangStep` | `enable_auto_ti`、`enable_liang_auto_ti` |
| 打鸟/剥皮 | 玩法层扩展（娄底/邵阳） | 房间配置 |

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `passed_chi_cards` / `passed_peng_cards` / `passed_hu_cards` | 过手记录 |
| `jin_zhang_seat` | 禁张座位 |
| `TestEatWithXiaHuo` / `ApplyXiaHuoChain` | 下伙 |
| `JudgeLiangHu` / `JudgeStwkTianHu` | 亮张/天胡 |
| `IsBaKuai` / `ApplyAutoTiIfNeeded` | 八块/自动提 |

## 4. 反例

1. 过手记录只在客户端做。
2. 禁张按“打牌人”而不是“偎牌人”判断。
3. 下伙只组主吃，不消化剩余手牌。
4. 亮张当普通点炮胡，不区分来源。

## 5. RC-*

一类：`RC-ZIPAI-SPECIAL-PASS`。一类：`RC-ZIPAI-SPECIAL-XIAHUO`。
