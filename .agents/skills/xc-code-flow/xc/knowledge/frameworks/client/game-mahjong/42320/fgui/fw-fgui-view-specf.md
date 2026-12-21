<!--
@xc.asset id: fw-fgui-view-specf
@layer: fw
@stage: -
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/fgui/fw-fgui-view-specf.md
@delta: override
@source: assets/42320/script/layer/HangzhouMahjongMahSpecfView.ts, fgui_game/fgui_game_42320/assets/hangzhoumahjong_mah_specf/**
@purpose: 杭州麻将做牌面板、触摸拖选、按钮与座位口径
@consumers: design-detail-skill, task-skill, code-implement-skill
-->

# FGUI · SpecfView（做牌面板）

> 42320 使用独立包 `hangzhoumahjong_mah_specf`（Pop 层），**不是** `game_mah/Mah2DCheat`。
> 总指南见 [fw-fgui-guide.md](fw-fgui-guide.md)。

## 1. 装饰器

```ts
@FguiView({
    name: HangzhouMahjongMahViewName.Specf,
    layer: gf.ViewLayer.Pop,
    bundle: ResBundle,
    packages: [HangzhouMahjongViewPackage.Common, HangzhouMahjongViewPackage.Specf],
    safeArea: true,
})
export class HangzhouMahjongMahSpecfView extends gf.mvc.UIController<FGUI_hangzhoumahjong_mah_specf_HangzhouMahjongMahSpecfView_Declare> {
```

## 2. 元件

| 元件 / 控制器 | 用途 |
|---|---|
| `C_SpecfType` | `0 hand`（做发牌）/ `1 take`（做牌墙） |
| `KW_List` | 牌墙列表，触摸拖选 |
| `KW_TxtSeat` | 当前座位 |
| `KW_TxtSelect` | 已选张数 |
| `KW_TxtTakeSeat` | 目标座位输入 |
| `KW_BTN_Commit_Next` | 确认并下一座（`sendSpecfHand(finish=false)`） |
| `KW_BTN_Commit_End` | 确认并结束（`finish=true`，清 `specfPower`） |
| `KW_BTN_Take_For_Seat` | 给指定座位抓牌（`sendSpecfTake(dir=0)`） |
| `KW_BTN_Take_Wall_Asc` | 牌墙正序抓牌（dir=1） |
| `KW_BTN_Take_Wall_Desc` | 牌墙倒序抓牌（dir=2） |
| `KW_BTN_Del_Wall` | 删除牌墙（`sendSpecfWall`） |

## 3. 交互

1. `initUI(data?)`：按 `specfMah` 排序、刷新牌墙、按 `isPlayCardStep()` 切 `C_SpecfType`。
2. `KW_List` 绑定 `TOUCH_BEGIN/MOVE/END`；触摸区间染灰并累计 `_selected`。
3. `updateAllCards` 按牌墙建列表；`FanPai` 显示牌面 / 牌背。
4. `onBtnCommitNext/End` 发包；`nextSeatSpecfFrist` 轮转座位。
5. `onSpecfData` / `onSpecfPower` 刷新；`closeView` 解绑触摸。

## 4. 座位口径

- `BaseMahSpecfPowerCmd` 把协议座位转成本地座位存 `specfLoaclSeat`。
- `initUI(data.seat)` 收到的也是本地座位，但代码又 `seatToLocal` 一次 → 显示座位被二次转换。
- `_refreshSpecf` 又把 `specfLoaclSeat` 用 `localToSeat` 转回服务端座位存 `_seat`。
- `sendSpecfHand` / `sendSpecfTake` 参数名是 `localSeat`，内部再 `localToSeat`。
- `nextSeatSpecfFrist` 把 `_seat` 当本地座位传给 `getNextSeat`。

> 结论：`initUI` 路径与 `_refresh` 路径的 `_seat` 语义相反；非 0 号位会经过两次换座，发送的座位与预期不同。改做牌前先统一为本地座位。

## 5. 真相源

- `assets/42320/script/layer/HangzhouMahjongMahSpecfView.ts`
- `assets/42320/base_mahjong/protocol/gameCmd/BaseMah02SpecfPowerCmd.ts`
- `assets/42320/base_mahjong/control/BaseMahController.ts`（sendSpecf*）
- `fgui_game/fgui_game_42320/assets/hangzhoumahjong_mah_specf/**`
