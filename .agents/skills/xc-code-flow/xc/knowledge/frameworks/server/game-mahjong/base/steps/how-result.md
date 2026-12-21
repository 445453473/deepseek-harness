# Result 只排顺序

见对照。

## 1. 对照

- 对照：Result 文件落哪、环怎么接到 Result、行中分与局终分怎么分开、`OnResult` 中分项的调用顺序；局终写分参数、流局判断与封顶位置。
- 不对照：底分×倍数怎么乘；封顶截在哪个分项；`TestHu` / `CheckHu`；Logic 打满局数 / 轮庄。

## 2. 做法

1. 框架那个 `ResultStep` 在 `mah_frame/.../com_ju.h`，基线没有 `com_result.h`。别改引擎，别把框架文件拆开。
2. 系列要派生，就写自己一对：`common_game_com_result.h` / `.cpp`。本 type 只能动这一对 + include，别往框架 `com_ju` 里塞，也别为了对齐去翻 `com_ju.cpp`。
3. 有结算环就得 `SetResultStep`。环要接到 Result，别只挂到 TakeFirst。
4. 别写 `Result::Enter()`，入口是 `Execute` / `OnResult`。
5. 结算分两段，别混。
   - **行中即时分**：当时算完，出口不进 `OnResult`。必须 `AddSettleItem` 先落行再 `SetWinLostItem`。局终 `SetWinLost` 只加总已有行（含流局已落行），禁止空账盖 0，禁止只拿行中即时分账当合计（`RC-SETTLE-ASSEMBLE`）。禁止用流水袋顶结算袋。
   - **局终**：`CheckIsEndGame` 为真才进 Result。
   - 同一笔不要局终再加一遍。
6. `OnResult` 函数体只调已经写好的分项方法。分项公式不要写在 `OnResult` 函数体里。先后看需求。禁止因为不规定先后就把 `OnResult` 整段删掉。分项是**本类独立方法**，一事一方法，有几笔写几笔，名字看需求。**每个分项必须占一组 `### CheckXxx`**，禁止只写「本类独立方法」不写方法名。需求写明仅流局才有的分项，只在荒牌为真时点名；每次局终都走的分项无此门。不要在 `OnResult` 里摊公式，也不要在 `OnResult` 里 `AddWinLost`。打满局数 / 轮庄不在本步，走 Logic。
   **硬卡**：流局谓词只抄本步父类头已有口。禁止 `GetSvrData()->IsDrawn()`。禁止 `GetStep` 调 `TakeStep`（`RC-STEP-PEER`）。
   **硬卡**：需求限定流局才执行的分项，只在流局时调用。荒牌认 `end_type == kEtDrawn`（或本步父类头已有口）。`is_normal_end` 在 `kEtDrawn` / `kEtPassive` / `kEtQuick` 均为假。禁止用「非解散」顶荒牌。
7. 分项方法只写 Data 明细，不在方法里 `AddWinLost` / `SetWinLost`，也不对总分封顶。单项截须格子点名，总分在加总之后截。跨局累计用独立函数累进 Data（`ResetRound` 不清），不当 WinLost 分项，不进 `SetWinLost`。
   **局终分项：先算再写入 Data。**
   缺的是计算过程，不是空读袋。
   计算在本类方法里点名调用，算法口 / 公式看需求。
   算完 `Set` 进已有袋，组包只读已写入的结果。
   禁止跳过计算、禁止写死结果、禁止另造平行袋。
8. 局终 `OnResult` 就按这序点名，别另排一套：本类分项方法写 Data → 只加总已有行 → 总分截完再一次 `SetWinLost` → 按 `GetGameInterface()->GetGameMode() == kGameModeGold` 二选一写分 → `GetContext()->Send*` 结算袋（须在 `SendEndGame` 之前；流局才 Drawn）→ `SendEndGame()` → `GetGameInterface()->EndGame(is_normal_end)`。别把 `FillMsg*` 挂成 Result 方法。别把 `WriteScoreInGame` / `CalcTotalScore` 塞进本序。
   **硬卡**：局终写分走 `GetGameInterface()`。分支只写 `GetGameInterface()->GetGameMode() == kGameModeGold`：真则金币场 `WriteVirtualScore`（7 参），假则好友房 `WriteScore`（6 参）。禁止裸 `GetGameMode()`，ResultStep 上没有这口。禁止比 `0` / `1` / `2`。金币场枚举是 `kGameModeGold`，好友房是 `kGameModeBox`。禁止两套全调、禁止无参、禁止只传座位和分数。`tax` 好友房 `GetSvrCfg()->GetTax()`，金币场 `GetSvrData()->GetVirtualScores(seat).GetTax()`。`ResultKind` 按分正负取 `kWin` / `kLose` / `kDraw`。`str_data` 是该座结果串。金币场 `virtual_scores` 是全桌座→分。`is_normal_end` 流局为假。
   **硬卡**：分项方法不对总分封顶；总分在加总之后截，单项截须格子点名。退税的对象、付款方、计算方式和展示内容以需求及冻结协议为准；不得套用其他玩法的退税公式（`RC-SETTLE-ASSEMBLE`）。
9. 结算分项方法必须有已确定的计算依据；公式或调用缺失时登记缺口，禁止用空函数冒充已完成。
11. `MsgEndGame` 是当局最后一包，不是整场大结算。中途胡别发 EndGame。轴 B 说了接着打，第一人胡不能直接 EndGame；要挂 `HuChooseStep`，`CheckIsEndGame` 为真才进 Result。接着打落到环上是 `NextTakeStep`，不是焊回 Action。这一响的即时分仍然当场走完。


### 分项展开硬卡（防漏）

- 每个分项一 `### CheckXxx`；一个方法只算一笔，禁止合并多规则。
- 结算分项及其输入、公式、付款方、执行条件、封顶和展示按需求确定。
- 行中即时分只 `AddSettleItem` + `SetWinLostItem`；局终只加总，不重算。
- 自检：Σ赢家正分 = Σ付款负分；没有负向行的分项 = 未完成。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `ResultStep` | 框架在 `com_ju.h`；系列一对 `common_game_com_result.h` / `.cpp` |
| `SetResultStep` | 有结算环就必须挂 |
| `Execute` / `OnResult` | 局终入口；`OnResult` 函数体只调分项方法，不写公式；先后看需求 |
| `kEtDrawn` / `is_normal_end` | 按需求判断流局分项；`is_normal_end` 流局为假；禁止非解散顶荒牌 |
| `AddWinLost` / `SetWinLost` | 分项方法不调；局终加总后截总分，再一次 `SetWinLost` |
| `CalcWinLost` / `WriteScoreInGame` / `MsgHuEx` | 行中即时分，不进 `OnResult` |
| `WriteScore` / `WriteVirtualScore` | 6 参 / 7 参；禁止只传座位和分数 |
| `GetGameInterface()->GetGameMode()` / `kGameModeGold` / `kGameModeBox` | 写分分支只比枚举名；禁止裸 `GetGameMode()`；禁止比 `0` / `1` / `2` |
| `SendEndGame` / `EndGame` | 袋发完再 EndGame |
| `MsgEndGame` | 当局最后一包；中途胡不发 |
| `HuChooseStep` / `CheckIsEndGame` | 接着打时，为真才进 Result |
| `NextTakeStep` | 接着打的下一跳，不是 Action |
| `CalcTotalScore` | 整场，不在局终 |
| `CheckXxx` | 本类分项方法；每个分项一组标题 |
| `Result::Enter()` | 禁止当结算入口 |

## 4. 反例

1. 框架基线拆成 `com_result.h`（系列派生那一对不叫这个错）。
2. `Enter()` 当结算入口；分项里 `AddWinLost` / `SetWinLost`，或没点名就在分项里截总分，或堆进 `OnResult`。
3. 详设写「细则不抄 / 归结算侧」，或只写「本类独立方法」不占 `### CheckXxx`。
4. 轴 B 接着打，第一人胡就发 EndGame。
5. 把「还握着不该握的花色」写进发权 `Judge`。
6. 行中已经 `CalcWinLost` 过的胡分，局终再算一遍。
7. `OnResult` 里 `WriteScore` 和 `WriteVirtualScore` 全调，或把 `WriteScoreInGame` / `CalcTotalScore` 塞进来；或裸调 `GetGameMode()`；或跟 `2` / `1` 比。
8. 加总漏流局已落行。

## 5. RC-*

一类：`RC-RESULT-ORDER`。一类：`RC-RESULT-FILE`。一类：`RC-RESULT-PHASE`。
