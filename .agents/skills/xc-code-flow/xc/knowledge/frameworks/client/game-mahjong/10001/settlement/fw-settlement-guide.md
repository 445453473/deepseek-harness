## 快速参考

| 主题 | 位置 |
| --- | --- |
| 小结算 | `BaseMahController.gameResult(dataMsg)`（`ScoreNotify`）→ dispatch `BaseMahGameGPEvent.UserResult` → 打开 `BoxRoomMahResultView` |
| 总结算 | `BaseMahController.gameTotalResult(dataMsg)`（`BoxScoreNotify`）→ `onTotalResult` → 打开 `BoxRoomTotalResultView` |
| 结算 View | 复用公共 `BoxRoomMahResultView` / `BoxRoomTotalResultView`，不新建 |
| 数据来源 | `BoxRoomMahResultViewData`（banker/score/hu_index/hu_type/walls/combs/hands/hu_df）+ 流水 `IFlowRecordStr[]` |
| 胡牌流水 | MainView 组装：`HuType2String`（胡类型）+ `HuFanId2String`（番名） |
| 结算触发事件 | `BaseMahGameGPEvent.UserResult` / `GameCommonUIEventDefine.onTotalResult` |

## 约束

- 结算 View 复用公共弹窗，不新建
- 禁本地终局裁决：结算分项、封顶以服务端广播为准
- 番型 ID→名称映射在 `{PlayKey}GameDefine.ts` 的 `HuFanId2String`
