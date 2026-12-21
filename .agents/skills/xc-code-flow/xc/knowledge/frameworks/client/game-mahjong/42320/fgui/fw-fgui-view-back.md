<!--
@xc.asset id: fw-fgui-view-back
@layer: fw
@stage: -
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/fgui/fw-fgui-view-back.md
@delta: override
@source: assets/42320/script/layer/HangzhouMahjongMahBackView.ts, fgui_game/fgui_game_42320/assets/hangzhoumahjong_mah_back/**
@purpose: 杭州麻将背景层 View、房间类型与底分展示
@consumers: design-detail-skill, task-skill, code-implement-skill
-->

# FGUI · BackView（背景层）

> 42320 的 BackView 不是纯静态：它负责房间类型、房间名、底分，并监听金币场虚拟分信息。
> 总指南见 [fw-fgui-guide.md](fw-fgui-guide.md)。

## 1. 装饰器

```ts
@FguiView({
    name: HangzhouMahjongMahViewName.Back,
    layer: gf.ViewLayer.Base,
    bundle: ResBundle,
    packages: [HangzhouMahjongViewPackage.Back],
    sortingOrder: FuiCommonGameViewSorting.Back,
    safeArea: false,
})
export class HangzhouMahjongMahBackView extends gf.mvc.UIController<FGUI_hangzhoumahjong_mah_back_HangzhouMahjongMahBackView_Declare> {
```

## 2. 元件

| 元件 / 控制器 | 用途 |
|---|---|
| `C_Match` | `0 好友房 / 1 金币房` |
| `C_GameTxt` | `0 图片游戏名 / 1 文本游戏名` |
| `KW_Icon_Game` | 玩法图标 |
| `KW_Txt_Game_Name` | 玩法名称 |
| `KW_Txt_Match_Room_Name` | 房间名 / 等级 |
| `KW_Txt_Match_Base_Score` | 底分 / 台费 |

## 3. 行为

| 时机 | 行为 |
|---|---|
| `initUI` | 隐藏大厅 FGUI、注册动态层级、初始化房间类型、显示房间名 |
| `showGameName(url, name)` | 按 `C_GameTxt` 切图标 / 文本 |
| `showRoomBaseScore(score)` | 仅匹配场且分数 > 0 时显示 |
| `showRoomName(name)` | 仅匹配场显示 |
| `initRoomType()` | 按 `isMatchRoom` 切页 |
| `onVsPlayerInfo` | 金币场按本座虚拟分信息覆写房间等级 / 底分 |

## 4. 真相源

- `assets/42320/script/layer/HangzhouMahjongMahBackView.ts`
- `fgui_game/fgui_game_42320/assets/hangzhoumahjong_mah_back/HangzhouMahjongMahBackView.xml`
- `assets/42320/fgui_uideclare/hangzhoumahjong_mah_back/**`
