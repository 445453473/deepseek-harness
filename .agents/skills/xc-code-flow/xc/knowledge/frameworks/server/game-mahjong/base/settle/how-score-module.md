# 行中计分模块

见对照。

## 1. 对照

- 对照：行中杠分、胡分规则落在哪个模块；明杠 / 暗杠 / 补杠 / 胡牌怎么只改一种；步骤传什么、谁读配置、谁写流水、谁发包。
- 不对照：局终分项公式、`SettleItem`、Result 环怎么挂、结算协议字段怎么组。

## 2. 做法

1. 行中杠分、胡分的规则只写在 `CommonGameScoreMgr`（`IGameModule`）。Data 只 `AddWinLost`、`AddFlowRecord`。Context 只把已经落袋的流水组包发送。
   **硬卡**：禁止把杠种、倍数、底分相乘、付款配对写进 Data 或 Context。禁止步骤传入倍数、底分或本笔得失分（`RC-SCORE-MODULE`）。
   **硬卡**：文件在本系列 `game_<series>/common_game/common_game_score_mgr.*`，基类 `IGameModule`。不是 `game_simple` 的脚手架。模板引用了但没有这份文件时，新增系列在本系列补齐。禁止补回模板再标复用。禁止标 `upstream_blocked`。
2. `InitBase` 看到还没有 `kGameModuleScoreMgr` 时，调 `CreateScoreMgr()`，再 `AddModule`。模块经 `SetInterface` 拿到 `IGameInterface`，自己读 Data 和 Config。
3. 步骤用 `GetScoreMgr()`。明杠、暗杠、补杠只决定付款人，然后 `AddKong(seat, payers, kind)`。返回成功后再 `SendKongScoreNotify(seat)`。通知只读该座刚写入的流水。
4. `kind` 只有三值。明杠写刮风 / 被刮风，倍数 `GetMKongMult`。暗杠写下雨 / 被下雨，倍数 `GetCKongMult`。补杠写刮风 / 被刮风，倍数 `GetTKongMult`。都乘 `GetBaseScore`。同一笔共用一次 `GetFlowRecordId`。赢家一条正分，每个付款方一条负分，来源座挂对方。
5. 胡牌在 `CalcWinLost` 之后调 `AddHu()`。不重算番，按已有 `WinLostItem` 写胡流水。需求单份不是框架 `point * GetBaseScore()` 时，系列 `CalcWinLost` 按需求写入后再 `AddHu`。需求写明不计吃碰杠分时，不要调用 `AddKong`。不发计分通知。局终只抄流水袋。
6. 子游戏只改一种杠或胡牌时，继承 `CommonGameScoreMgr`，只重写 `ApplyMKong` / `ApplyCKong` / `ApplyTKong` / `AddHu` 里要改的那个。`CreateScoreMgr` 返回该子类。调用处仍用 `CommonGameScoreMgr*`。
7. 按需生成：本类只生成需求实际要的计分路径——有行中杠分才实现 `AddKong` / `ApplyMKong|ApplyCKong|ApplyTKong` 及对应倍数读口与 `SendKongScoreNotify`；只有胡分才实现 `AddHu`；都没有则保留空实现类（仅供 scaffold 的 `CreateScoreMgr` / `GetScoreMgr` 编译）。接口不是强制清单，按需求取用；框架未提供的接口（`GetMKongMult` / `GetCKongMult` / `GetTKongMult` / `GetFlowRecordId`）用不到就不补，要用才补。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `CommonGameScoreMgr` | 计分模块；`IGameModule` |
| `kGameModuleScoreMgr` | `GameModuleManager` 的 key，禁止 0 |
| `CreateScoreMgr` | `InitBase` 工厂；子游戏 override 换子类 |
| `GetScoreMgr` | 步骤取模块；空则本笔不入账 |
| `AddKong` / `KongScoreKind` | 步骤入口；`kKongScoreMKong` / `kKongScoreCKong` / `kKongScoreTKong` |
| `ApplyMKong` / `ApplyCKong` / `ApplyTKong` | 单种杠虚函数，默认读对应倍数 |
| `AddHu` | 胡流水虚函数；在 `CalcWinLost` 之后 |
| `SendKongScoreNotify` | 只发包；参数只有座位 |
| `GetBaseScore` / `GetMaxMult` | 基类 Config（本仓库已提供） |
| `GetMKongMult` / `GetCKongMult` / `GetTKongMult` / `GetFlowRecordId` | 按需：仅需求含行中杠分时才引入并实现；本仓库框架未提供，用不到不补 |

## 4. 反例

1. `AddKongFlow` / `AddHuFlow` 留在 Data，或 Context 里现算倍数和得失分。
2. 步骤把 `this`、倍数、底分、`gain`、`unit` 传进计分或通知。
3. 子游戏整份复制计分模块，或改调用处去 new 子类。
4. 局终按胡牌列表重拼流水，不抄已落袋的 `FlowRecord`。
5. 把 `common_game_score_mgr.*` 补回 `game_simple`，或因为模板没有这份文件就停在 `upstream_blocked`。

## 5. RC-*

一类：`RC-SCORE-MODULE`。
