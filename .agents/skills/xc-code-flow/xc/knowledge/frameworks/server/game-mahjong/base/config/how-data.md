# Data 运行态

见对照。

## 1. 对照

- 对照：什么进 Data、过程袋怎么立项、袋里存什么、`Reset` 与 `ResetRound` 谁清哪一层。
- 不对照：创房开关与 JSON key；番型公式；Step 签名。

## 2. 做法

### 边界

1. Data 只放对局进行中的状态，放 `CommonGameServerData` / `ServerData`；创房开关、档位、JSON key 一律进 Config，Data 不立项开关（`RC-DATA-SWITCH`）。
2. Data 不调 Config，Config 不调 Data；创房值由 Step / Logic / Init 当参数传入。

### 过程袋

1. 协议 `Msg*Rec` / `Msg*C` / `Msg*S` 各占一个过程袋：`GetXxxRec` / `GetXxxCommit` / `GetXxxResult`；`Xxx` = 消息名去 `Msg` 与后缀。
2. 袋类型只允许 `TMahs`、标量或 define 已占结构；禁止存 `Msg*` / `.pb.h` 类型，组包时由 Context 抄进 proto。
3. 用 `AutoProperty` / `AutoPropertyBySeat` 立项，禁止手写双胞胎 Get/Set；`Set` 第三参 `Name` 决定读口 `GetName`。
4. 读取已有口必须写 `Get` + 第三参 `Name`；父类已有 `IsXunLimit*` / `IsDiscard` / `IsRobKong` / `IsDuoXiang` 直接复用，禁止加 `Get` 造平行口。
   **硬卡**：Step 调用的 `Set<Name>` 必须已在父类或本篇立项。父类 `AutoProperty` 已有的直接复用，不在本篇再立一条。本篇没有的先立项，禁止在步骤里先造写口。
   **硬卡**：父类 `AutoProperty` / `AutoPropertyBySeat` 生成的访问器固定是 `Get<Name>` / `Set<Name>`（字段叫 `IsXxx` 时读口也是 `GetIsXxx`）。子类禁止重定义同名方法，也禁止另造同义的 `IsXxx` / `GetXxx` 别名去包装或空实现；重连 / 组包会读到常量。需要差异时先调父类访问器再补逻辑。
   **硬卡**：`is_ai_model` 落在 `mah_frame` 的 `BaseData`，不走 `AutoProperty`。`GetIsAIModel` / `SetIsAIModel` 在 `BaseData` 手写且非虚函数。系列和玩法不得再声明。`DM_FORCE_DISABLE_SPECF` 存在时 `GetIsAIModel` 固定返回 `false`。

### 生命周期

1. 字段按依据记录类型、写入事件、读取方和清除时机；具体调用尚未确定时保留待定，禁止猜 Step 方法。跨局读取所需的值不得在读取前清除。
2. `ResetRound` 清当局袋；`Reset` 调完父类后再调 `ResetRound`，只清跨局字段。
3. 父类已有袋不平行再造：手牌 `GetHands`、骰子 `GetChips`、已胡 `GetHuIdx`、流局 `CountWalls` / `GetDrawnCnt`、刚摸 `GetDanFang(seat)` 返回 `TMahs`、实际财神 `GetJokers`、翻开牌 `GetOpen`。
   **硬卡**：实际财神与翻开牌只读 `GetJokers` / `GetOpen`；禁止在 Data 另立财神或翻牌镜像字段。
4. 父类历史口不跟 `AutoPropertyBySeat` 对称；按座输赢标量写 `SetWinLost` / `AddWinLost`，结构写 `SetWinLostItem`，读 `GetWinLostBySeat` 或 `GetWinLostItem(seat, item)`。这两个写口不是同一个操作。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `GetXxxRec` / `GetXxxCommit` / `GetXxxResult` | 过程袋三段；`Xxx` 由消息名词根决定 |
| `AutoProperty` / `AutoPropertyBySeat` | 标量 / 按座袋；第三参 `Name` 决定读口 |
| `ResetRound` / `Reset` | 当局袋 / 跨局字段 |
| `GetHands` / `GetChips` / `GetHuIdx` / `GetDanFang` / `GetJokers` / `GetOpen` | 父类已有袋，禁止平行再造 |
| `AddSettleItem` / `SetWinLost` / `GetWinLostBySeat` | 分项袋与输赢口 |

## 4. 反例

1. 把创房开关、档位、JSON key 声明进 Data。
2. 过程袋存 proto 对象；用 Commit 袋顶推荐袋；用过程袋顶手牌。
3. `Reset` 与 `ResetRound` 各清一遍当局袋；`Reset` 漏 `ResetRound`。
4. 给父类已有口加同义名或 `Get` 前缀变体。
5. 系列或玩法再声明 `is_ai_model`，或把 `GetIsAIModel` 写成虚函数。

## 5. 纪律

- Data 只放运行态，开关归 Config（`RC-DATA-SWITCH`）。
- Data / Config 不互调（`RC-DATA-CFG`）。
- 复位走 Setter，禁止直接改成员（`RC-DATA-RESET`）。
