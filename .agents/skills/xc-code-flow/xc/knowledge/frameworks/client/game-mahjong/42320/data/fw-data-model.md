<!--
@xc.asset id: fw-data-model
@layer: fw
@stage: 3-design,4-code
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/data/fw-data-model.md
@delta: override
@source: assets/42320/base_mahjong/data/BaseMahGameData.ts, assets/42320/script/data/HangzhouMahjongGameData.ts, assets/42320/script/protocol/**
@purpose: 杭州麻将局内数据模型：基座字段、玩法扩展字段与更新语义
@consumers: client 3-design/4-code
-->

# 客户端数据模型（杭州麻将 42320）

> `BaseMahGameData` 是局内基座数据；`HangzhouMahjongGameData extends BaseMahGameData` 是杭麻唯一玩法数据对象。
> 公共 `TableData` / `BoxRoomData` 在平台层；当前 42320 没有 `PlayerCardsData`，手牌 / 河牌 / 副露都在 GameData 上。

## 1. BaseMahGameData 字段全表

真相源：`base_mahjong/data/BaseMahGameData.ts`。

| 字段 | 类型 | 说明 |
|---|---|---|
| `hands: number[][]` | `number[][]` | 手牌，下标 = 本地座位 |
| `mopais: number[]` | `number[]` | 刚摸的牌，下标 = 本地座位 |
| `outs: number[][]` | `number[][]` | 出牌区，下标 = 本地座位 |
| `combos: ComboData[][]` | `ComboData[][]` | 副露，下标 = 本地座位 |
| `lastOut` | `{ seat, mah } / null` | 最后出牌 |
| `walls: number[]` | `number[]` | 牌墙（0 号 = 自己方向左边第一张） |
| `maxWallNum` / `wallLeftNum` | `number` | 牌墙总数 / 剩余数 |
| `initHandCount` | `number` | 初始手牌数 |
| `jokerPos` / `jokerValues` | `number` / `{[k]:number}` | 财神位置 / 财神牌值集合 |
| `dice` / `diceSeat` | `number[]` / `number` | 骰子 / 丢骰座位 |
| `zhuangSeat` / `zhuangSeverSeat` / `dongFengSeat` | `number` | 庄家本地 / 服务端座位 / 东风位 |
| `curPower` / `curPowerSeat` / `curPowerAskid` | `number` | 权限位 / 座位 / askid |
| `curPowerHuMah` / `curPowerHuPoint` / `curPowerHuType` | `number` | 可胡牌 / 点 / 类型 |
| `curPowerCombosChi/Peng/Gang` | `ICombInfo[]` | 吃 / 碰 / 杠候选 |
| `canTingVaule` / `curTingVaule` | 对象 | 可听 / 当前听牌 |
| `allMahCounter` | `{[k]:number}` | 已知牌张数（客户端计算） |
| `isRelink` / `isHuiFang` / `gameState` | `boolean/boolean/number` | 重连 / 复盘 / 状态 |
| `endType` / `endWaitAskid` | `EndType` / `number` | 结束类型 / endWait askid |
| `base_score` / `bot_time` | `number` | 底分 / 机器人时间 |
| `specfMah` / `specfLoaclSeat` / `specfFirstSeat` / `specfPower` | — | 做牌 |
| `playLmtsValueMap` / `playLmtsDanFang` | 对象 / `number` | 出牌限制 |
| `sortRule` | 函数 | 牌排序算法 |
| `huIdx` / `huFanPoints` / `huFanIds` / `huTypes` / `huItems` | 数组 | 胡牌数据 |

> `maxWallNum`：`init()` 默认 144，`MsgStartGame.wall_all` 覆盖；`wallLeftNum` 由 `MsgWallMah.wall_left` 更新。
> `jokerValues` 是 `value -> value` 映射，不是计数表。

### 1.1 权限位（`MahDefine.PowerType`）

| 值 | 常量 | 含义 |
|---:|---|---|
| `0x0001` | `POWER_ID_CANCEL_C` | 过（本地，无需发服务端） |
| `0x0002` | `POWER_ID_CANCEL_S` | 过（需发服务端） |
| `0x0004` | `POWER_ID_PLAY` | 可出牌 |
| `0x0008` | `POWER_ID_CHOW` | 可吃 |
| `0x0010` | `POWER_ID_PONG` | 可碰 |
| `0x0020` | `POWER_ID_HU` | 可胡 |
| `0x0040` | `POWER_ID_KONG` | 可杠 |
| `0x0080` | `POWER_ID_WAIT` | 可听 |
| `0x0100` | `POWER_ID_REPLACE` | 可补 |

组合类型 `MahDefine.CombType`：`CMF_CHOW=0x0101`、`CMF_PONG=0x0201`、`CMF_MKONG=0x0301`、`CMF_CKONG=0x0302`、`CMF_TKONG=0x0303`、`CMF_PWAIT=0x0601`。

### 1.2 基座方法

| 方法 | 说明 |
|---|---|
| `init()` | 复位局内数据 |
| `getHand(seat, withMoPai?)` | 返回手牌副本（默认合并摸牌） |
| `sortHand(seat?)` | 按 `sortRule` 排序 |
| `addCombo(comb, localSeat)` | 增加副露（补杠特殊处理） |
| `resetWall(...)` | 重置牌墙 |
| `takeWalls(dir, cnt)` | 抓牌并扣减 |
| `calcAllMahCount()` | 统计已知牌张数 |
| `calcCanTingInfo()` | 可听牌标记 |
| `calcTingInfo(tingInfo)` | 单张听牌张数 / 番 / 封顶 |
| `isFirstPlayTurn()` | 是否首巡 |
| `clearPower()` / `clearPlayLmts()` | 清权限 / 出牌限制 |
| `canPlayCard(mah, isDanFang)` | 是否可出 |

## 2. 平台公共数据

| 对象 | 常用接口 | 用途 |
|---|---|---|
| `TableData.inst` | `seatToLocal` / `localToSeat` / `playCnt` / `getSelfSeat` / `getAllPlayers` / `getPlayerByLocalSeat` / `getPlayerSex` / `setPlayCardStep` / `isPlayCardStep` | 座位、玩家、性别、打牌阶段 |
| `BoxRoomData.inst` | `isBoxRoom` / `isMatchRoom` / `isFupanMode` / `getGameRule` / `isStartBoxGame` | 房间类型、房规、复盘、封顶 |
| `ReportController` | `getClock()` | 倒计时 |

## 3. 玩法扩展模式（杭州麻将）

### 3.1 类关系

```ts
export class HangzhouMahjongGameData extends BaseMahGameData {
    // ② 重写
    public override init(): void { /* 清扩展字段 → super.init() → bankerLevel=1 */ }
    public override calcCanTingInfo(): void { super.calcCanTingInfo(); }
    public override calcTingInfo(tingInfo: TingMahInfos): void { /* super + max_mult 封顶 */ }
    public override calcAllMahCount(): void { /* super + 财神计数置 0 */ }

    // ③ 新增字段
    public tanItems: ITanItem[] = [];
    public doubleItems: IDoubleSeatItem[] = [];
    // ...
}
```

### 3.2 玩法扩展字段

| 分组 | 字段 | 写入 |
|---|---|---|
| 开关 / 局 id | `mustBaoTouWithCai`、`enableThreeTanBao`、`roundId`、`simpleMode` | `HangzhouMahjongGameConfigCmd` |
| 局数据 | `juCount`、`quanCount`、`firstZhuang`、`quanFeng`、`menFeng`、`lianZhuang`、`isKongTakeAsc`、`bankerLevel` | `HangzhouMahjongJuDataCmd` / `ResultHuCmd` / `RelinkOnAction` |
| 摊 / 承包 | `tanItems: ITanItem[]` | `TanUpdateCmd`（增量 upsert）/ `ResultHuCmd`（全量）/ 重连（全量） |
| 飘 | `piaoCounts: number[]`（服务端座位） | `PiaoCmd` / 重连 |
| 加倍 | `doubleRemainSec`、`doubleIsEnd`、`doubleItems` | `DoubleUpdateCmd` / `ResultHuCmd` / 重连 |
| 洗牌 | `mixCardSeats: number[]` | `MixCardCmd` |
| 虚拟分 / 机器人 | `vsPlayerInfos`、`robotGanYuConfigs` | `VsPlayerInfoCmd` / `RobotGanYuConfigCmd` |
| 跟庄 / 升庄 | `followBankerChip`、`bankerLevelUp` | `FollowBankerChipCmd` / `BankerLevelUpCmd` |
| 结算 | `winLosts`、`playerScore`、`playerHands`、`extraScore`、`remainingWallCards`、`fanDetails`、`baoSettles`、`threeCaiDouble`、`fourCaiDouble` | `ResultHuCmd` / 重连 |
| 三财 / 四财 | `threeCaiDouble`、`fourCaiDouble` | `ResultHuCmd` |

### 3.3 扩展接口

| 接口 | 字段 |
|---|---|
| `IHangzhouMahjongGameConfig` | 房间规则快照（`baseScore`、`caiShenType`、`mustBaoTouWithCai`、`enableThreeTanBao`、`maxMult`、`enableDouble`、`followBanker`、`guardDealer`、`simpleMode` 等） |
| `ITanItem` | `fromSeat`、`toSeat`、`tanCount`、`baoRelation` |
| `IDoubleSeatItem` | `seat`、`state`（0 未选 / 1 不加倍 / 2 加倍） |
| `IFanDetailItem` | `fanId`、`mult` |
| `IBaoSettleItem` | `fromSeat`、`toSeat`、`score`、`relation` |
| `IMsgHands` | `seat`、`hands`、`combs`、`danFang` |
| `IExtraScore` / `IMsgExtraScoreItem` | 座位额外分 / 分项（`type` 2 = 跟庄分） |
| `IVsPlayerInfo` | `seat`、`roomLv`、`baseScore`、`tax` |
| `IRobotGanYuConfig` | `seat`、`ganYuConfig` |
| `IFollowBankerChip` | `seat`、`chips`、`sum` |
| `IBankerLevelUp` | `seat`、`chips`、`sum`、`levelUp`、`bankerLevel` |

### 3.4 生命周期

| 时机 | 行为 |
|---|---|
| `BaseMahStartGameCmd.dealData` | `gameData.init()`；写 `maxWallNum` / `initHandCount` / `base_score` / `bot_time` |
| `BaseMahController.resetForNextRound` | `gameData.init()` + 关结算 + `ResetUI` |
| `HangzhouMahjongGameData.init()` | 先清扩展容器 / 标量，再 `super.init()`，最后 `bankerLevel=1` |
| 重连快照 | 各 `HangzhouMahjongMsgRelinkOn*Cmd` 写对应字段；不调用 `init()` |

> `init()` **不复位 `playerScore`**；下一局结算前会保留上一局累计分。

### 3.5 更新语义

| 方式 | 例子 | 要求 |
|---|---|---|
| 全量替换 | `MsgStartGame`、`MsgWallMah`、`MsgResultHu.player_hands`、`MsgResultHu.tan_items/baoSettles/fanDetails` | 清空后重建；空值按协议约定 |
| 增量操作 | `MsgTake`、`MsgPlayS`、`MsgChow/Pung/KongS`、`MsgPiao`、`MsgTanUpdate(1282)` | 在已有数据上追加 / 移除 |
| 局部更新 | `MsgPower`、`MsgPlayLmts`、`MsgGameConfig`、`MsgDoubleUpdate` | 按座位 / 标识更新，不覆盖未涉及数据 |

- 更新方式必须来自协议 / 上游设计；未明确时停止，不自行选择。
- 先完成全部关联数据更新，再派发事件。
- `justUpdateData` 与正常模式使用同一数据逻辑，只控制表现。

## 4. 落点与步骤

### 4.1 新增 GameData 字段

1. 判断字段是否基座通用；通用放 `BaseMahGameData`（并同步 42320 这份 copy），玩法放 `HangzhouMahjongGameData`。
2. 加 `public xxx` 或 `private _xxx` + getter/setter；成员顺序跟随现有分组。
3. 在 `HangzhouMahjongGameData.init()` 中复位；判断是“每局清”还是“跨局保留”。
4. 在 Cmd 中写；写完再 dispatch。
5. 若参与重连，补 `HangzhouMahjongMsgRelinkOn*Cmd` 的写入。

### 4.2 新增组合 / 手牌行为

1. 先判断是“手牌 / 摸牌 / 副露 / 河牌 / 胡元信息”。
2. 改 `BaseMahGameData` 的 `addCombo` / `getHand` / `sortHand` 时同步 42320 的 `base_mahjong` copy。
3. 涉及排序走 `sortRule` / `sortHand`，不要另写一套。
4. 涉及移除牌时校验牌值；不要依赖静默兜底。

## 5. 服务端结果

服务端已经给出最终值时，客户端只保存并展示。不重算分数、番型、分配和结束条件，不等待，不补默认分支。不新增 `triggered` / `settled` / `ended` / `wait`。game-data 只组装字段。父类已有字段不在子类再定义。可空容器见 `rules/fw-rules-coding.md` §3.1。

## 6. 真相源

- `assets/42320/base_mahjong/data/BaseMahGameData.ts`
- `assets/42320/script/data/HangzhouMahjongGameData.ts`
- `assets/42320/script/protocol/gameCmd/**`
- `assets/42320/script/protocol/recoverCmd/**`
- `assets/common_game/data/TableData.ts`
- `assets/common_game/data/BoxRoomData.ts`
