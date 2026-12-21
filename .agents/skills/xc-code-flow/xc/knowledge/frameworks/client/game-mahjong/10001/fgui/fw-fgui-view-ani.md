# FGUI · AniView（Ani 层 · 动画特效）

> 总指南见 [fw-fgui-guide.md](fw-fgui-guide.md)。10001 模板 `XxxMahAniView`。

## 1. 装饰器

```typescript
@FguiView({
    name: "XxxMahAniView",
    layer: gf.ViewLayer.Base,
    bundle: ResBundle,
    packages: ["xxx_mah_ani"],
    fguiObject: "XxxMahAniView",
    sortingOrder: FuiCommonGameViewSorting.Ani,
    safeArea: false,
})
export class XxxMahAniView extends gf.mvc.UIController<FGUI_xxx_mah_ani_XxxMahAniView_Declare> {
```

## 2. 元件 ID（均 `fgui.GLoader3D` spine）

| 组件 | ID | 说明 |
| --- | --- | --- |
| 开局动画 | `KW_GameStart_Ani` | 开局 spine（重连/复盘跳过） |
| 组合特效 | `KW_Combo_Ani_0~3` | 吃/碰/杠特效（按玩家数缓存） |
| 胡特效 | `KW_Hu_Ani_0~3` | 胡/自摸特效（播完自动隐藏） |

## 3. 事件监听

- `onPlayerCntChange` → `initWithPlayCnt`（按人数缓存 `_ComboAni`/`_HuAni`）
- `BaseMahGameEvent.StartGame` → `onStartGame`（播 `KW_GameStart_Ani`）
- `BaseMahGameEvent.ComboMah` → `onComboMah`（按 CombType 切 chi/peng/gang skin）
- `BaseMahGameEvent.HuMah` → `onHuMah`（按 `hu_seat == df_from` 切 zimo/hu skin）

## 4. 要点

- spine 播放：`gf.sp.onSpineLoaded` + `setAnimation(0, "animation", false)` + `setCompleteListener` 后隐藏
- 组合特效 skin：`CMF_CHOW`→chi / `CMF_PONG`→peng / 杠类→gang / 其他→default
- 胡特效 skin：`hu_seat == df_from`（自摸）→zimo，否则→hu

## 5. 扩展

番型飘字、杠分飘字、呼叫转移飘字在 AniView 扩展（`HuMah` 处理 `MsgHuEx.hu_items[].fan_ids`）。

## 6. 禁止

- 禁止在 AniView 直写 GameData（读 gameData 判断动画）
