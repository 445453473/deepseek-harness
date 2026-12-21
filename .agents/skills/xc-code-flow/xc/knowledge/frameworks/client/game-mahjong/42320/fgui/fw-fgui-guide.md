<!--
@xc.asset id: fw-fgui-guide
@layer: knowledge
@stage: -
@profile: game-mahjong
@variant: hzmj
@template_id: "42320"
@canonical: true
@base: ../../10001/fgui/fw-fgui-guide.md
@delta: override
@purpose: 杭州麻将 FGUI 总指南：包→View 映射、层序、装饰器、包清单与元件命名
@consumers: client 1-spec/2-arch/3-design/4-code/5-test
-->

# 客户端 FGUI 包与 View（杭州麻将 42320）

> 所有 View 继承 `gf.mvc.UIController<FGUI_..._Declare>`（结算 View 继承公共基类）。
> FGUI 源工程：`fgui_game/fgui_game_42320/Game42320.fairy`；发布到 `assets/42320/fgui/`；声明在 `assets/42320/fgui_uideclare/`。
> 2D 牌桌复用 `fgui_lobby/game_mah`；结算壳复用公共包 `box_room_mah_result_new`（`assets/fgui_game/fgui/`）。

## 1. View 层序（FuiCommonGameViewSorting）

| 值 | 常量 | 42320 View | 包 / fguiObject |
|---:|---|---|---|
| 1 | `Back` | `HangzhouMahjongMahBackView` | `hangzhoumahjong_mah_back` |
| 4 | `Card` | `HangzhouMahjongMah2DView` | `game_mah` / `BoxScmjMah2DView` |
| 6 | `Player` | `HangzhouMahjongMahPlayerView` | `hangzhoumahjong_mah_player` |
| 8 | `Main` | `HangzhouMahjongMahMainView` | `hangzhoumahjong_mah_main` |
| 10 | `Ani` | `HangzhouMahjongMahTipAniView` | `hangzhoumahjong_mah_tipAni` |
| 13 | `Result` | `HangzhouMahjongMahResultView` | 公共壳 `box_room_mah_result_new` |
| — | `gf.ViewLayer.Pop` | `TingPai` / `Specf` / `Test` | 各自包 |
| — | 默认 | `HangzhouMahjongMahResultMidInfoComp` / `LeftInfoComp` | `hangzhoumahjong_mah_result` |

## 2. 包→View 映射（模板变量）

> 42320 **不使用** `{PlayKey}` / `{game_key_lower}` 模板变量派生包名；下表是卡内具体映射，设计 / 代码生成直接取用。
> 包目录名与 `@FguiView.packages` 一致；XML 内 `ui://` 使用包 ID（见 §3）。

| FGUI 包（目录） | 包 ID | 根组件 / 关键组件 | View 类 | 注册名 |
|---|---|---|---|---|
| `hangzhoumahjong_mah_back` | `izz1xup7` | `HangzhouMahjongMahBackView` | `HangzhouMahjongMahBackView` | `HangzhouMahjongMahBackView` |
| `hangzhoumahjong_mah_common` | `xmahcomm` | `ActBtn` / `BlackBottomUI` / `UserHead` / `mahHandSelfEx` | 被引用，无根 View | — |
| `hangzhoumahjong_mah_main` | `hzmn2330` | `HangzhouMahjongMahMainView`、`Handler`、`GangGrps`、`ChooseGang`、`CompTing`、`CompCardBig` | `HangzhouMahjongMahMainView` | `HangzhouMahjongMahMainView` |
| `hangzhoumahjong_mah_player` | `hzpl2330` | `HangzhouMahjongMahPlayerView`、`PlayerPanel`、`PlayerSelf/Top/Left/Right` | `HangzhouMahjongMahPlayerView` | `HangzhouMahjongMahPlayerView` |
| `hangzhoumahjong_mah_result` | `iblz87v7` | `HangzhouMahjongMahResultMid`、`HangzhouMahjongMahResultLeft`、`ResultItem`、`comboSefl`、`mahHandSelf` | `HangzhouMahjongMahResultMidInfoComp` / `LeftInfoComp` / `HangzhouMahjongMahResultView`（壳） | 同名 |
| `hangzhoumahjong_mah_specf` | `hzsp2330` | `HangzhouMahjongMahSpecfView` | `HangzhouMahjongMahSpecfView` | `HangzhouMahjongMahSpecfView` |
| `hangzhoumahjong_mah_test` | `k1jbbuy5` | `HangzhouMahjongMahTestView` | `HangzhouMahjongMahTestView` | `HangzhouMahjongMahTestView` |
| `hangzhoumahjong_mah_tingPai` | `flcx0jgq` | `HangzhouMahjongMahTingPaiView`、`TingPai`、`TingCard` | `HangzhouMahjongMahTingPaiView` | `HangzhouMahjongMahTingPaiView` |
| `hangzhoumahjong_mah_tipAni` | `5kpo3aw1` | `HangzhouMahjongMahTipAniView`、`ScmjTipAniComponent`、`AniResult` | `HangzhouMahjongMahTipAniView` | `HangzhouMahjongMahTipAniView` |
| `game_mah`（共享） | — | `BoxScmjMah2DView` | `HangzhouMahjongMah2DView` | `HangzhouMahjongMah2DView` |
| `box_room_mah_result_new`（公共） | — | `BoxRoomMahResultNewView` | `HangzhouMahjongMahResultView` | `HangzhouMahjongMahResultView` |

## 3. FGUI 包清单与关键组件

| 包 | 关键组件 / 元件 |
|---|---|
| `hangzhoumahjong_mah_back` | `C_Match`、`C_GameTxt`、`KW_Icon_Game`、`KW_Txt_Game_Name`、`KW_Txt_Match_Room_Name`、`KW_Txt_Match_Base_Score` |
| `hangzhoumahjong_mah_main` | `KW_Handler`（`C_BtnState`、`KW_BTN_Chi/Peng/Gang/Hu/Bao_Ting/Guo/Guo2/Cancel`）、`KW_GangGrps`、`KW_CompTing`、`KW_ShowCard0..3`、`KW_Comp_Joker`、`KW_Comp_Wall_Mah_Left` |
| `hangzhoumahjong_mah_player` | `C_PlayCnt`、`KW_BTNS_PLAYER_0..3`、`PlayerPanel`（`C_Bank`、`C_ZHUANG_POS`、`stateHost`、`C_Trustee`、`C_Offline`）、`KW_XiPai`、`KW_MYSTIC_HEAD/SIDE` |
| `hangzhoumahjong_mah_result` | `KW_ListPlayers`、`ResultItem`（`C_ShowComp`、`C_ShowHu`、`C_HuType`、`C_IsSelf`、`C_IsBank`、`C_State`、`C_RoomType`、`C_SelfWin`、`KW_Flow`）、`comboSefl`（`C_ComboType`、`C_IsAnGan`）、`KW_mah` |
| `hangzhoumahjong_mah_tipAni` | `ScmjTipAniComponent`（`C_GameEnd`）、`KW_Start`、`KW_Ani_CPG_0..3`、`KW_Ani_PengGang_0..3`、`KW_ResultScore0..3`、`KW_MixCard_0..3`、`KW_Text_Tips` |
| `hangzhoumahjong_mah_specf` | `C_SpecfType`、`KW_List`、`KW_TxtSeat`、`KW_TxtSelect`、`KW_TxtTakeSeat`、`KW_BTN_Commit_Next/End`、`KW_BTN_Take_For_Seat/Wall_Asc/Desc`、`KW_BTN_Del_Wall` |
| `hangzhoumahjong_mah_test` | `KW_ComboAni`、`KW_BTN_Specf/End/Copy/Copy0..2`、`KW_Hand0..2`、`KW_TxtAppid/Boxid/Roundid/SelfSeat` |
| `hangzhoumahjong_mah_tingPai` | `C_Count`、`C_BaoTou`、`KW_PaiGrp`、`KW_BaoTou`、`KW_FengDing`、`KW_HuNum`；`TingCard` 的 `C_Len` / `C_BaoTou` / `KW_Card` / `KW_BeiShuNum` / `KW_LeftNum` |
| `hangzhoumahjong_mah_common` | `ActBtn`、`BlackBottomUI`、`UserHead`、`mahHandSelfEx` |

> 跨包引用使用包 ID（如 `pkg="xmahcomm"`），不是目录名；改包名 / 包 ID 时要同时改 XML 与代码。

## 4. @FguiView 装饰器

```ts
@FguiView({
    name: HangzhouMahjongMahViewName.Main,
    layer: gf.ViewLayer.Base,
    bundle: ResBundle,
    packages: [HangzhouMahjongViewPackage.Common, HangzhouMahjongViewPackage.Main],
    sortingOrder: FuiCommonGameViewSorting.Main,
    safeArea: false,
})
export class HangzhouMahjongMahMainView extends gf.mvc.UIController<FGUI_hangzhoumahjong_mah_main_HangzhouMahjongMahMainView_Declare> {
    @gf.listen(BaseMahGameEvent.Power)
    onPower(): void { /* ... */ }
}
```

| 属性 | 说明 |
|---|---|
| `name` | View 注册名；默认类名 |
| `layer` | `gf.ViewLayer.Base` / `Pop` |
| `bundle` | `"42320"` / `"fgui_lobby"` / `PackageCommonGame.FguiPackageGame` |
| `packages` | 依赖包；本 View 包放最后 |
| `exPkgs` | 跨 module 包（Result 的 Common/Result；Player 的 `game_player_mystic`） |
| `fguiObject` | 元件名；2D=`BoxScmjMah2DView`，Result=`BoxRoomMahResultNewView` |
| `sortingOrder` | `FuiCommonGameViewSorting.*` |
| `safeArea` | 是否避让安全区 |
| `cachable` / `notLoading` | TingPai 使用 |

## 5. 元件命名

| 前缀 | 含义 | 示例 |
|---|---|---|
| `KW_` | 导出到 TS 声明的元件 | `KW_Handler.KW_BTN_Hu`、`KW_HandMah_0` |
| `C_` | 控制器 | `C_BtnState`、`C_Bank`、`C_Count` |
| `KW_BTN_*` | 按钮（自动绑定 `onBtn*`） | `KW_BTN_Chi`、`KW_BTN_Guo2` |
| `KW_BTNS_*` | 按钮组 / 容器（不自动绑定） | `KW_BTNS_PLAYER_0..3` |

## 6. 生命周期

```
Game42320.initUI()
  → pfbm.loadGameResourceProcess({ backView, strViewList, strDelayViewList })
  → 按 @FguiView 声明加载 bundle / package
  → 2D 复用 fgui_lobby/game_mah
  → 玩法包 hangzhoumahjong_mah_*
  → 按 FuiCommonGameViewSorting 层序创建 View
```

- `initUI`：创建控件、绑定列表 / 触摸。
- `onUIBinded`：手动 `addClick`；只有 Test 覆写。
- `onUnUIBinded` / `onDestroy`：清理。
- `assets/42320/fgui/**` 与 `assets/42320/fgui_uideclare/**` 由 FGUI 源工程发布生成；改源工程后重新发布。

## 7. 按钮绑定

静态按钮 `KW_BTN_Xxx` → `onBtnXxx` 自动绑定；动态列表 / 运行时节点用 `addClick`。详细规则见 [../rules/fw-rules-view-bind.md](../rules/fw-rules-view-bind.md)。

> `KW_BTN_Guo2` 与回放的 `KW_BTN_Guo_2` 都归一化为 `onBtnGuo2`；方法内要区分正式 / 回放。

## 8. 真相源

- `fgui_game/fgui_game_42320/Game42320.fairy`
- `fgui_game/fgui_game_42320/assets/**/package.xml` + 组件 XML
- `assets/42320/fgui/**`：发布产物
- `assets/42320/fgui_uideclare/**`：生成声明
- `assets/42320/script/config/HangzhouMahjongGameDefine.ts`：View / 包常量
- `assets/common_game/layer/boxRoom/BoxRoomMahResultNewView.ts`：公共结算壳
