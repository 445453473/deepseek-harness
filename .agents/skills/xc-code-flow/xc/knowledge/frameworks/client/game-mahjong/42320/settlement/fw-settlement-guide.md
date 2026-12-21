<!--
@xc.asset id: fw-settlement-guide
@layer: fw
@stage: 3-design,4-code,6-test-verify
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/settlement/fw-settlement-guide.md
@delta: override
@source: assets/42320/script/protocol/gameCmd/HangzhouMahjongResultHuCmd.ts, assets/42320/script/control/HangzhouMahjongController.ts, assets/42320/script/layer/HangzhouMahjongMahMainView.ts, assets/42320/script/layer/HangzhouMahjongMahResultView.ts
@purpose: 杭州麻将小结算/总结算的入口、链路、数据、时序与约束
@consumers: client 3-design/4-code/5-test
-->

# 结算总览（杭州麻将 42320）

> 小结算入口是 `MsgResultHu(1286)`，不是 `ScoreNotify`；总结算入口是 `BoxScoreNotify`。
> 小结算 = 公共壳 + 杭麻 Mid/Left；总结算 = 公共 `BoxRoomTotalResultView`。

## 1. 适用范围

- 改小结算 / 总结算的触发、数据组装、展示、回放。
- 排查「结算不弹」「分数不对」「流水缺失」「重连结算空白」。
- 不覆盖：ResultItem 控制器细节（见 [../fgui/fw-fgui-view-result.md](../fgui/fw-fgui-view-result.md)）。

## 2. 基础标准（Base）

| 主题 | 标准 |
|---|---|
| 小结算 | `BaseMahController.gameResult(ScoreNotify)` → `BoxRoomMahResultView` |
| 总结算 | `BaseMahController.gameTotalResult(BoxScoreNotify)` → `BoxRoomTotalResultView` |
| 数据 | `BoxRoomMahResultViewData` + 流水 |
| 约束 | 结算 View 复用公共弹窗；禁本地终局裁决 |

42320 的差异：小结算不走 `ScoreNotify`，改由 1286 + 3 秒延迟驱动。

## 3. 小结算链路

```
MsgResultHu(1286)
  → HangzhouMahjongResultHuCmd.dealData
    → 写 GameData（endType / huItems / winLosts / playerScore / playerHands /
      extraScore / remainingWallCards / fanDetails / baoSettles /
      threeCaiDouble / fourCaiDouble / doubleItems / bankerLevel / tanItems）
    → justUpdateData ? 只写数据
    → 否则 _playHuAni(data) + dispatch HangzhouMahjongResultHu
  → HangzhouMahjongMahMainView.onResultHu
    → 隐藏操作区 / 放大牌
    → _buildResultPayload(gameData)
    → controller.storeFupanResult(payload)
    → controller.showResultAfterDelay()   // 3 秒
  → HangzhouMahjongController.showResult()
    → 防重复；TableData.setPopResult(true)
    → pfbm.uiFgui(Result).showFgui(payload)
  → HangzhouMahjongMahResultView
    → super.initUI()
    → onInitGameContent() → _bindResultMid / _bindResultLeft
```

### 3.1 关键点

- `HangzhouMahjongResultHuCmd` 只写数据 + 播胡牌动画；**不组装 View payload**。
- payload 由 `HangzhouMahjongMahMainView._buildResultPayload` 组装。
- `storeFupanResult` 重置 `_resultShown` / `_waitHuAni`。
- 固定延迟 `RESULT_DELAY_SEC = 3`；`_resultDelayToken` 防止前一次定时器覆盖。
- 回放模式：`HangzhouMahjongController.gameResult(ScoreNotify)` 直接弹已暂存 payload。
- `hideFupanResultView` 关闭并作废延迟 token。

### 3.2 写入字段

| 字段 | 来源 |
|---|---|
| `endType` | `MsgResultHu.end_type` |
| `huItems` | `hu_items` |
| `winLosts` | `win_losts` |
| `playerScore` | `player_score` |
| `playerHands` | `player_hands` → `IMsgHands[]` |
| `extraScore` | `extra_score` |
| `remainingWallCards` | `remaining_wall_cards` |
| `fanDetails` | `fan_details` |
| `baoSettles` | `bao_settles` |
| `threeCaiDouble` / `fourCaiDouble` | 对应布尔 |
| `doubleItems` | `double_items` |
| `bankerLevel` | `banker_level > 0` 时写 |
| `tanItems` | `tan_items` 全量替换，过滤自身 / 零记录 |

## 4. 总结算链路

```
BoxScoreNotify(306)
  → tableController.respGameTotalResult
  → HangzhouMahjongController.gameTotalResult(dataMsg)
    → _setBoxRoomTotalResult(dataMsg.getContent())
      → user_results 按 chair_id 排序
      → nWinLost
      → 构造 BoxRoomTotalResult
      → JSON.parse(playerData.data) 取 zimo_cnt
      → BoxRoomData.setBoxRoomTotalResult
    → super.gameTotalResult(dataMsg)
      → 停安全监控；setIsTotalEndGame(true)
      → dispatch GameCommonUIEventDefine.onTotalResult
      → 打开 BoxRoomTotalResultView
```

- 末局：`HangzhouMahjongMahResultView.onBtnGoon` 直接 `GameEndController.boxRoomBackHall()`，不弹总结果。
- `onTotalResult` 在 Result 子类中转发到基类，切末局态并改按钮文案。

## 5. 落点与步骤

1. **改小结算触发**：改 `HangzhouMahjongResultHuCmd` / `HangzhouMahjongController.showResultAfterDelay`。
2. **改小结算数据**：改 `_buildResultPayload` + `IhangzhoumahjongMahResultViewData`。
3. **改小结算 UI**：改 `HangzhouMahjongMahResultView` / Mid / Left；行内细节见 result 分册。
4. **改总结算数据**：改 `_setBoxRoomTotalResult`。
5. **改总结算时机**：改 `gameTotalResult` / 末局按钮。
6. **改回放结算**：改 `storeFupanResult` / `gameResult` / `hideFupanResultView`。

## 6. 真相源

- `assets/42320/script/protocol/gameCmd/HangzhouMahjongResultHuCmd.ts`
- `assets/42320/script/control/HangzhouMahjongController.ts`
- `assets/42320/script/layer/HangzhouMahjongMahMainView.ts`（`_buildResultPayload` / `onResultHu`）
- `assets/42320/script/layer/HangzhouMahjongMahResultView.ts`
- `assets/42320/script/layer/comp/HangzhouMahjongMahResultMidInfoComp.ts` / `LeftInfoComp.ts`
- `assets/common_game/layer/boxRoom/BoxRoomMahResultNewView.ts`
- `assets/common_game/layer/boxRoom/BoxRoomTotalResultView.ts`
