<!--
@xc.asset id: fw-fgui-view-ani
@layer: fw
@stage: 3-design,4-code
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/fgui/fw-fgui-view-ani.md
@delta: override
@source: assets/42320/script/layer/HangzhouMahjongMahAniView.ts, fgui_game/fgui_game_42320/assets/hangzhoumahjong_mah_tipAni/**
@purpose: 杭州麻将 TipAni 动画/特效的结构、事件与资源
@consumers: client 3-design/4-code
-->

# hangzhoumahjong_mah_tipAni（杭州麻将）

> 文件名 `HangzhouMahjongMahAniView.ts`，类名 / 注册名 `HangzhouMahjongMahTipAniView`。
> 包：`hangzhoumahjong_mah_tipAni`（ID `5kpo3aw1`）；bundle `"42320"`；依赖 `hangzhoumahjong_mah_common`。

## 1. View

| 项 | 内容 |
|---|---|
| 类 | `HangzhouMahjongMahTipAniView extends gf.mvc.UIController<...TipAniView_Declare>` |
| 层序 | `FuiCommonGameViewSorting.Ani`（10） |
| `safeArea` | true |
| 根节点 | `KW_Main: ScmjTipAniComponent` |
| 生命周期 | `initUI()`：`resetUI()` + `initWithPlayCnt(TableData.playCnt)` |

## 2. 关键节点

| 节点 | 用途 |
|---|---|
| `KW_Start.KW_Ani` | 开局 Spine `GameStart` |
| `KW_Main.C_GameEnd` / `KW_GameEnd` | 结束横幅（hu / drawn / pass / quick） |
| `KW_Text_Tips` | 通用文字提示 `GameTipsText` |
| `KW_RandomSeatTip` | 换座提示 |
| `KW_Ani_CPG_0..3` | 胡牌 / 点炮容器 `AniResult` |
| `KW_Ani_CPG_i.KW_Ani_Hu` | 胡 / 自摸标（`Paixing_wz04`） |
| `KW_Ani_CPG_i.KW_Ani_DP` | 点炮（`Paixing_wz02`） |
| `KW_Ani_CPG_i.KW_Ani_Hu_Type` | 番型位（当前只隐藏，不播） |
| `KW_Ani_CPG_i.KW_Ani_Hu_BG` | 胡牌底光（当前不使用） |
| `KW_Ani_PengGang_0..3` | 碰 / 杠 / 飘 / 三摊字效（`Paixing_wz03`） |
| `KW_ResultScore0..3` | 结算飘分（`ShowResultScore`） |
| `KW_MixCard_0..3` | 洗牌（`Xipai_dh`） |
| `KW_GANG_POS_0..3` | 声明但未使用 |

## 3. 事件与表现

| 事件 | 行为 |
|---|---|
| `BaseMahGameEvent.StartGame` | 首局播 `KW_Start.KW_Ani`；非首局直接 `StartAniEnd` |
| `BaseMahGameEvent.EndWait` | 补发 `sendEndWait` |
| `BaseMahGameEvent.ComboMah` | 按组合 flag 选 chi / peng / gang skin，播 `Paixing_wz03` |
| `BaseMahGameEvent.HuMah` | 自摸 / 点炮音；点炮挂 `KW_Ani_DP`，胡标挂 `KW_Ani_Hu`；完成后 `sendEndWait` |
| `HangzhouMahjongGameEvent.HangzhouMahjongResultHu` | 逐座 `PlayerUpdata`；按 `endType` 选横幅；飘分 |
| `BaseMahGameEvent.Power` | 庄家首出提示 |
| `BaseMahGameEvent.PlayMah` | 隐藏庄家首出提示 |
| `HangzhouMahjongMahUIEvent.onShowTextTips` / `onShowTextTimeTips` | 文字提示 |
| `BaseMahGameEvent.ActionNotify` | 动作失败提示（1.5 秒） |
| `BaseMahGameEvent.NotifyInfo` | 框架 flag 1–4 |
| `BaseMahGameEvent.NotifyInfoEx` | 杭麻扩展 7/8/9/10/11/13；12 不展示 |
| `HangzhouMahjongGameEvent.HangzhouMahjongMixCard` | `KW_MixCard_i` 播 `Xipai_dh` |
| `HangzhouMahjongGameEvent.HangzhouMahjongTanUpdate` | `tan_count >= 3` 时播“摊”字效 |
| `HangzhouMahjongGameEvent.HangzhouMahjongPiao` | 开飘座位播“飘” |
| `GameCommonUIEventDefine.onRandomSeat` | 显示换座提示 |
| `HangzhouMahjongMahUIEvent.tipPlayHuLight` | 胡牌光柱（查找 `KW_HuPaiAni_i`，当前节点不存在） |

## 4. 资源与音效

| 场景 | 资源 | 音效 |
|---|---|---|
| 开局 | `GameStart` | — |
| 吃 / 碰 / 杠 | `Paixing_wz03`（skin chi/peng/gang） | `playActionSound(PENG/GANG)` |
| 胡 / 自摸 | `Paixing_wz04`（skin zimo/hu） | `playActionSound(HU/ZIMO)` |
| 点炮 | `Paixing_wz02`（skin dianpao） | — |
| 洗牌 | `Xipai_dh` | — |
| 飘 / 三摊 | `Paixing_wz03`（skin default） | — |
| 结算飘分 | `ResultScoreCom` | — |

## 5. 落点与步骤

1. **新增动画**：在 `HangzhouMahjongMahTipAniView` 加 `@gf.listen`；在 `hangzhoumahjong_mah_tipAni` 加节点 / transition。
2. **新增 skin**：改对应节点的 `skinName`；不要新建一套同义节点。
3. **新增提示**：优先 `KW_Text_Tips` / `onShowTextTips`，不要新开 View。
4. **动画结束回调**：只在真正结束时继续流程；保留兜底超时。
5. **改结算时序**：注意 3 秒小结算由 Main/Controller 控制，不由 TipAni 回调驱动。

## 6. 真相源

- `assets/42320/script/layer/HangzhouMahjongMahAniView.ts`
- `assets/42320/script/config/HangzhouMahjongGameDefine.ts`
- `assets/42320/script/config/HangzhouMahjongGameSoundConfig.ts`
- `fgui_game/fgui_game_42320/assets/hangzhoumahjong_mah_tipAni/**`
