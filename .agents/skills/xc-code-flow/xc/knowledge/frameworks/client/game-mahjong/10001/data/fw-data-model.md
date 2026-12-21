# 客户端数据模型

> `BaseMahGameData` 是局内数据的唯一真相源。公共数据（`TableData`、`BoxRoomData`）在平台层，跨玩法共享。

## 1. BaseMahGameData 字段全表（真相源 `base_mahjong/data/BaseMahGameData.ts`）

| 字段 | 类型 | 读写 | 说明 |
| --- | --- | --- | --- |
| `hands: number[][]` | `number[][]` | 只读 | 手牌，下标=本地座位索引 |
| `mopais: number[]` | `number[]` | 只读 | 刚摸的牌 |
| `outs: number[][]` | `number[][]` | 只读 | 出牌区，下标=本地座位 |
| `combos: ComboData[][]` | `ComboData[][]` | 只读 | 组合牌（碰/杠/吃），下标=本地座位 |
| `walls: number[]` | `number[]` | 只读 | 牌墙（0 号=自己方向左边第一张） |
| `maxWallNum: number` | `number` | 只读 | 牌墙总张数（默认 144） |
| `wallLeftNum: number` | `number` | 只读 | 牌墙剩余张数（客户端自记） |
| `jokerPos: number` / `jokerValues: {[k]:number}` | — | 只读 | 财神位置 / 财神牌值 map（支持多财神） |
| `dice: number[]` / `diceSeat: number` | — | 只读 | 骰子点数 / 丢骰玩家 |
| `zhuangSeat` / `zhuangSeverSeat` / `dongFengSeat` | `number` | 只读 | 庄家本地/服务端座位 / 东风位 |
| `curPower: number` | `number` | 只读 | 操作权限位掩码 |
| `curPowerSeat` / `curPowerAskid` | `number` | 只读 | 当前操作座位 / askid |
| `curPowerHuMah` / `curPowerHuPoint` / `curPowerHuType` | `number` | 只读 | 可胡的牌 / 分数 / 类型 |
| `curPowerCombosChi/Peng/Gang: ICombInfo[]` | 数组 | 只读 | 吃/碰/杠供选列表 |
| `canTingVaule` / `curTingVaule` | 对象 | 只读 | 可听牌信息 / 当前听牌信息 |
| `allMahCounter: {[k]:number}` | 对象 | 只读 | 已知所有牌张数（客户端计算） |
| `isRelink: boolean` | `boolean` | 只读 | 是否重连中 |
| `isHuiFang: boolean` | `boolean` | 只读 | 是否复盘模式 |
| `gameState: number` | `number` | 只读 | 当前游戏状态 |
| `endType: EndType` | 枚举 | 只读 | 结束类型（流局/胡等） |
| `endWaitAskid: number` | `number` | 只读 | endWait 协议 askid |
| `base_score: number` | `number` | 只读 | 底分 |
| `specfMah` / `specfLoaclSeat` / `specfPower` | — | 只读 | 做牌牌值/座位/权限 |
| `playLmtsValueMap` / `playLmtsDanFang` | — | 只读 | 出牌限制 |
| `sortRule` | 函数 | 只读 | 牌排序算法（有财神时需要） |
| `huIdx` / `huFanPoints` / `huFanIds` / `huTypes` | 数组 | 只读 | 胡牌顺序/分数/番型 id/类型 |

### 1.1 操作权限位掩码（`curPower`，真相源 `mahModule/MahDefine.PowerType`）

| 值 | 常量 | 含义 |
| --- | --- | --- |
| `0x0001` | `POWER_ID_CANCEL_C` | 过（大，无需发回服务端） |
| `0x0002` | `POWER_ID_CANCEL_S` | 过（小，需发回服务端） |
| `0x0004` | `POWER_ID_PLAY` | 可出牌 |
| `0x0008` | `POWER_ID_CHOW` | 可吃 |
| `0x0010` | `POWER_ID_PONG` | 可碰 |
| `0x0020` | `POWER_ID_HU` | 可胡 |
| `0x0040` | `POWER_ID_KONG` | 可杠 |
| `0x0080` | `POWER_ID_WAIT` | 可听 |
| `0x0100` | `POWER_ID_REPLACE` | 可补 |

组合牌类型 `MahDefine.CombType`：`CMF_CHOW=0x0101`（吃）/ `CMF_PONG=0x0201`（碰）/ `CMF_MKONG=0x0301`（明杠）/ `CMF_CKONG=0x0302`（暗杠）/ `CMF_TKONG=0x0303`（补杠）/ `CMF_PWAIT=0x0601`。

### 1.2 ICombInfo / ComboData 结构

`ICombInfo`（协议/供选用）：`{ flag, from_seat, mahs, in_mahs }`

| 字段 | 说明 |
| --- | --- |
| `flag` | 牌组类型（`MahDefine.CombType`） |
| `from_seat` | 来源座位（服务端） |
| `mahs` | 组合中的牌 |
| `in_mahs` | 进牌 |

`ComboData`（GameData 存储，构造时由 ICombInfo 转换）：

| 字段 | 说明 |
| --- | --- |
| `nIdx` | 第几个组合 |
| `nFlag` | 牌组类型 |
| `nSeat` | 来源座位（转本地） |
| `nFromSeat` | 方向指示座位 |
| `nMahs` | 组合牌（已去掉进牌） |
| `nInMahs` | 进牌 |

> 暗杠遮罩在渲染层 `Mah2D*_Box` 处理，ComboData 本身不存 `is_an_gang_hidden`。

### 1.3 BaseMahGameData 方法

| 方法 | 说明 |
| --- | --- |
| `init()` | 清空所有局内数据 |
| `getHand(seat, withMoPai?)` | 返回手牌拷贝（默认合并 mopai） |
| `sortHand(seat?)` | 手牌排序（按 sortRule） |
| `addCombo(comb, localSeat)` | 增加组合牌（补杠 CMF_TKONG 特殊处理） |
| `resetWall(nAsc, nDesc, maxWallNum?, isRelink?, nWallLeft?)` | 重置牌墙（重连/非重连两套） |
| `takeWalls(nDir, nTcnt)` | 计算牌墙被抓走的牌 |
| `calcAllMahCount()` | 计算已知所有牌张数 |
| `calcCanTingInfo()` | 可听牌大/荐/优标记 |
| `calcTingInfo(tingInfo)` | 单张听牌张数/收益/maxFan（按 `getGameRule().max_mult` 封顶） |
| `getMoMahAni()` | 摸牌凑牌动画检测（static `isShunzi`/`isKezi`/`isGang`） |

## 2. 平台公共数据

### 2.1 TableData

| 方法/字段 | 说明 |
| --- | --- |
| `TableData.inst.seatToLocal(seat)` | 服务端座位 → 本地座位 |
| `TableData.inst.localToSeat(local)` | 本地座位 → 服务端座位 |
| `TableData.inst.playCnt` | 当前桌人数 |
| `TableData.inst.getSelfSeat()` | 自己本地座位 |
| `TableData.inst.getPlayerByLocalSeat(localSeat)` | 按本地座位取玩家（PlayerView init 用） |
| `TableData.inst.getPlayerInfo(localSeat)` | 玩家信息（头像/昵称/分数） |
| `TableData.inst.getPlayerSex(localSeat)` | 玩家性别（音效用） |
| `TableData.inst.setIsGameStart(bool)` | 对局开始状态 |

### 2.2 BoxRoomData

| 方法/字段 | 说明 |
| --- | --- |
| `BoxRoomData.inst.getGameRule().max_mult` | 房间封顶倍数 |
| `BoxRoomData.inst.getGameRule(boxid?)` | 读取创房规则对象（含 `max_mult`/`play_speed` 等） |
| `BoxRoomData.inst.isFupanMode()` | 是否复盘模式 |

## 3. 玩法扩展模式

```typescript
// ③ 玩法自建
class XxxGameData extends BaseMahGameData {
    // ② 重写
    calcCanTingInfo(): void { /* 可重写或复用基类 */ }
    calcTingInfo(tingInfo): void { /* 可重写或复用基类 */ }

    // ③ 新增字段
    queMenColor: number;           // 本座缺门花色
    huanOutMahs: number[];         // 换出牌
    huanInMahs: number[];          // 换入牌
    fanIds: number[];              // 番型 ID 列表
}
```

> 模板 `XxxGameData`：仅重写 `calcCanTingInfo`/`calcTingInfo`（与基类实现一致），不新增字段。

## 4. 字段更新语义

协议数据写入 `GameData` 前，必须根据协议约定明确更新方式，禁止仅根据字段类型推断。

| 更新方式 | 含义 | 处理要求 |
| --- | --- | --- |
| 全量替换 | 本次下发的是指定范围内的完整数据 | 替换该范围旧数据；空数据按协议约定处理 |
| 增量操作 | 本次下发的是新增、移除或修改操作 | 在已有数据上执行操作，不将本次内容当完整快照 |
| 局部更新 | 本次只下发部分对象或字段的最新值 | 按稳定标识更新对应内容，不覆盖未涉及的数据 |

- 更新范围必须明确，如整桌、单个玩家或单个列表；单个玩家的全量数据不能覆盖其他玩家。
- 按对象更新时必须明确匹配标识，如座位、记录 ID；禁止默认用数组位置对应对象。
- 必须明确缺失字段、空列表、零值和 `false` 的处理；不得因值为假而跳过合法更新。
- 不得假定 protobuf 解码后仍能区分“未下发”和默认值；需要区分时，以协议提供的存在性标记或操作类型为准。
- 同一字段被多个消息更新时，各消息的更新范围和方式必须一致、可衔接。

## 5. 服务端结果

服务端已经给出最终值时，客户端只保存并展示。不重算分数、番型、分配和结束条件，不等待，不补默认分支。

- 不新增 `triggered` / `settled` / `ended` / `wait` 来镜像服务端状态。
- game-data 只组装字段，不改写展示文案。
- `BaseMahGameData` 已有的字段不在子类再定义一次。
- 可空容器的赋值见 `rules/fw-rules-coding.md` §3.1：声明 `| null` 且 `init()` 置 null 的，先构造完整对象再整体赋值，并核对 `init()` / `_new*`。

## 6. 禁止

- 禁止绕过 `getHand()` 直接读 `hands` 数组（防显示层改源）
