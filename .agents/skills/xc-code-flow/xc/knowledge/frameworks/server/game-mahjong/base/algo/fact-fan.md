# 番型基线（fact-fan）

见对照。

## 1. 对照

- 对照：番挂在哪、点数怎么加成、`Recommend*` 谁写。
- 不对照：能不能胡；完整地区番表（simple 不附带）。

## 2. 做法

1. **番挂在哪**：

| 用途 | 挂哪里 |
| --- | --- |
| 创房倍率表 | Config `Set/GetFanMult`（JSON key 以本局已冻结为准，不写死）。已写数字（含各档 `×n` / `×m`、固定 / 默认）→ Config `InitConfigByBox` 用这个数 `SetFanMult`。Init 只 `AddFanType`，禁止再 Set 一遍。「可配」不是没写。三处都没数字才等创房 JSON `LoadBox`。**禁止**按口诀补数字 |
| 客户端展示 | `MsgHuItem.fan_ids` / `fan_point` |
| 这手是不是这个番 | 每个番一条 `IsFanType*`：只看牌和过程，不算分。这些函数写 FanType，别塞进 Algorithm |
| 加成一个点数 | 开局 `AddFanType` 登记，对局 `TestFan` 加成。拼参数、加成、`Recommend*` 都写 Algorithm |

2. 不为每个番造 XYID。番 ID 只进 `*_fan_type.h`，不进 proto/define。
   **硬卡**：番型编号只给谓词、互斥总则、挂番 ident。禁止拿番号去标拆牌 / 听牌 / 拼参入参。
3. **点数怎么加成**：先判定命中哪些番，再按互斥表裁，最后加成一个点数。**入哪只桶只说明番从哪推断，不自动等于互斥；取高不等于成立条件互斥，成立关系以需求为准。**
   1. **全选**：成立的都留下。不要碰到高倍就停。
   2. **互斥取高**：只对 `InitFanType` 登过的组生效；组内只留倍率最高的一条。没登过的可以同时成立。不要把「基础桶」当成全家互斥。
   3. **加成**：基线是倍率相乘。若玩法是相加（或先加后乘），必须在需求里写明，不要在结算另开一套。
4. `InitFanType` 只登冲突组，落在开局 Init 的 `InitFanType`（层跟详设落点：系列共用写系列，仅本玩法不同才玩法 override；`RC-INIT-FAN`）；`TestFan` 必须 `CanCon` 消费（表和 if 不要两套）。不要写进 FanType / Algorithm。

| 桶 | 含义（分类，不是互斥） |
| --- | --- |
| 叠加 | 靠操作 / 流程 / 外部环境 |
| 基础 | 能从手牌 + 副露推断 |

5. 互斥取高只走 `TestFan`，不要在 `IsFanType*` 里自建取高。客户端要展示的番项必须进 `fan_ids`。
   **硬卡**：有独立番编号且客户端要展示的项都占番 ID，不限结构基础番；组合展示名、加倍项同样收。禁止只收结构基础番。一局可并存的按份计倍必须按份展开，禁止合成一行。一局只取一倍的换档（同一番 ×2/×4）禁止按档拆行（`RC-FAN-IDENT`）。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `SetFanMult` / `GetFanMult` | 创房倍率；别另开倍数表 |
| `IsFanType*` | FanType 谓词；不算分 |
| `AddFanType` / `TestFan` / `InitFanType` | 登记 / 加成 / 只登冲突组；禁止另造 `AddFan` 当挂番口 |
| `CanCon` | `TestFan` 必须消费；禁止表和 if 两套 |
| `*_fan_type.h` | 番 ID 只进这里 |

## 4. 反例

1. 为每个番造 XYID。
2. 番 ID 写进 proto / define.h。
3. 碰到高倍就停，其余成立番丢掉。
4. 把「基础桶」当成全家互斥。
5. `IsFanType*` 里自建取高。
6. 结算另开一套加成公式。
7. 客户端要展示的番不进 `fan_ids`。
8. 需求没写数字却按口诀 `SetFanMult`；或需求写了数字却不 Set；或为无 JSON 的死倍率另造 JSON key。
