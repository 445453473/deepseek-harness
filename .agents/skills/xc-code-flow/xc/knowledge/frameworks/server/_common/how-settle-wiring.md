# 结算分项构建契约（麻将 / 牌牌通用）

见对照。

## 1. 对照

- 对照：谁构建本小局结算分项、参数从哪来、结果如何入账。
- 不对照：分项名称与倍数档位（见 `base/settle/fact-settle.md` 与 `settle_matrix`）。

## 2. 做法

1. 分项构建口分两层：系列 `CommonGameServerData` 声明 `virtual BuildRoundSettleItems(end_type, base_score)` 默认空实现；玩法 `ServerData` 重写并调用各分项方法。
2. 调用点固定在 Result 步：`SendSettle` 之前先构建分项，再汇总入账（`AddSettleItem`/`AddWinLost`）。
3. 参数来源固定：`base_score` 取 Config；番倍取本人 `GetHuFanPoint`；放铳者取 `GetHuDfFrom`；承包按 `GetTanCount/GetTanDelay`；胡牌者取 `GetSureHuSeat`。
4. 自摸→自摸分项；点炮/抢杠→按 `GetHuType` 区分 `kSettleItemDianPao` / `kSettleItemQiangGang`；承包/反承包/链式各自成套，禁止按座位覆盖。
5. 分项方法必须有调用点；只声明不调用视为未实现。

## 3. 符号

- `BuildRoundSettleItems` / `AddSettleItem` / `SendSettle`
- `AddZiMoSettleItems` / `AddDiscardSettleItems` / `AddChengBaoSettleItems` / `AddLianShiChengBaoSettleItems`
- `GetSureHuSeat` / `GetHuFanPoint` / `GetHuDfFrom` / `GetHuType` / `GetTanCount` / `GetTanDelay`
- `kSettleItemZiMo` / `kSettleItemDianPao` / `kSettleItemQiangGang` / `kSettleItemSanTanChengBao` / `kSettleItemFanChengBao` / `kSettleItemLianShiChengBao`

## 4. 反例

1. 分项方法写成 ③ 却没人调用，Result 直接 `SendSettle`。
2. 把 `base_score` 在 Data 里读 Config（违反 Data 不读 Config）。
3. 承包分项按"取牌座"覆盖写，丢失多条供牌关系。
4. 链式承包只在文档里写，代码无调用点。

## 5. RC

`RC-SETTLE-WIRING`
