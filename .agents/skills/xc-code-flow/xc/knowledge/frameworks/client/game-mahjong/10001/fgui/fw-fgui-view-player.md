<!--
@xc.asset id: fw-fgui-view-player
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: FGUI PlayerView (avatar area)
@consumers: design-detail-skill, task-skill, code-implement-skill
-->

# FGUI · PlayerView（Player 层 · 玩家头像区）

> 总指南见 [fw-fgui-guide.md](fw-fgui-guide.md)。10001 模板 `XxxMahPlayerView`。

## 1. 装饰器

```typescript
@FguiView({
    name: "XxxMahPlayerView",
    layer: gf.ViewLayer.Base,
    bundle: ResBundle,
    packages: ["xxx_mah_common", "xxx_mah_player"],
    fguiObject: "XxxMahPlayerView",
    sortingOrder: FuiCommonGameViewSorting.Player,
    safeArea: false,
})
export class XxxMahPlayerView extends gf.mvc.UIController<FGUI_xxx_mah_player_XxxMahPlayerView_Declare> {
```

## 2. 元件 ID

| 组件 | ID | 说明 |
| --- | --- | --- |
| 头像区 | `KW_Player_0~3`（`playerHead` 子件，属 `xxx_mah_common` 包） | 4 座头像，座次用 `SC_PLAYER_LOCAL_SEAT_MAP[playCnt]` 映射 |
| 名字/分数 | `KW_Name_Str` / `KW_Money_Str` | 昵称/分数 |
| 庄标 | `KW_Zhuang_Icon` | 庄家图标 |
| 时钟 | `KW_Clock_Ani` | 倒计时动画 |
| 聊天气泡 | `KW_Chat`（`KW_Chat_Back`/`KW_Chat_Text`/`KW_Chat_Ani`） | 表情动画/文字气泡，1.5s 自动隐藏 |

## 3. 事件监听

- `BaseMahGameGPEvent.PlayerUpdata` → `onPlayerUpdata`（刷新名/分数/头像）
- `BaseMahGameEvent.JuData` → `onJuData`（庄家图标）
- `BaseMahGameEvent.Power` → `onPower`（时钟动画）
- `GameCommonUIEventDefine.onChatShow` → `showChat`（表情/普通话快捷语）
- `GameCommonUIEventDefine.onDialectChatShow` → `showDialectChat`（方言快捷语）
- `BaseMahGameEvent.ResetUI` → `resetUI`（清理庄标/时钟）

## 4. 禁止

- 禁止在 PlayerView 直写 GameData（读 gameData 刷新 UI）
