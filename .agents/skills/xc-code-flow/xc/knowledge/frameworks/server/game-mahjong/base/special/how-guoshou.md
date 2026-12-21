# 过手

见对照。

## 1. 对照

- 对照：过手开关怎么查、巡怎么切、弃权事实落哪；开不开怎么问框架；弃权袋谁清、什么时候清。
- 不对照：起胡门槛、番谓词、焊环；`GetMinFan`；`IsFanType*`；`CreateStep`。

## 2. 做法

1. 怎么查：走框架这些口——胡 `IsXunLimitHu`、加番胡 `IsXunLimitHuAddFan`、碰 `IsXunLimitPung`、吃后不能打 `IsXunLimitChowPlay`、碰后不能补杠 `IsXunLimitPungTKong`；写口 `Set` + 同名。
   **硬卡**：过手读口只认上列五只，禁止 `GetIsXunLimitHu` 这类（`RC-XUN-QUERY`）。
   创房 key **不写死**：本局已冻结 JSON 才 `LoadBox` 覆盖。别抄 simple 长名当必选。LoadBox 校验：加番胡和过手胡打架就关加番胡。
2. 过手是**该座同巡限制**：弃权事实落 Data（`XunLimit*` 牌袋 / 点数），**下一巡清**。「巡」不是全桌 round，也不是协议 `MsgTurnData`（那是展示）。
3. 切边 = 对应 Step **做完动作之后**清该座 `XunLimit*` 袋。框架里至少三类，**对表源码，别自造第四套**：摸牌开巡（该座 `Take*` 做完）、出牌开巡（该座 `Play*` 做完）、动作开巡（该座吃 / 碰 / 杠等操作 Step 做完）。清谁也对表：只清该座，还是顺带清别人，以框架已有清理点为准。本玩法用哪一种看需求；**不要**三类混用，也别在 Judge 里另写一套「巡」。当前实现用了哪一种，这份不写死。
4. `HuStep::TestHu(seat, is_xun_limit_hu)` 里查上列读口 + Data；没到加番阈值发 `kNIFLimitHu`。
   **硬卡**：过手加番只认父类这一口。子类先调父类，禁止改 `is_xun_limit_hu`，禁止另造平行判断（`RC-XUN-QUERY`）。
   **硬卡**：巡键只认 `GetXunBaseAll`，禁止 `GetXunBaseTake`。比番用父类里 `TestFan` 现算的点，禁止调父类前用 `GetHuFanPoint` / `GetNextHuPoint` 预判。
5. 过手碰开时，点炮牌不记入未胡座的过手碰袋（框架 `CheckHu` 已经处理）。
6. 别在玩法 Judge 里手搓平行 `can_peng` 替代 Config 查询。别为过手开关造行牌 XYID。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `IsXunLimitHu` / `IsXunLimitHuAddFan` / `IsXunLimitPung` / `IsXunLimitChowPlay` / `IsXunLimitPungTKong` | Config 查询；写口 `Set` + 同名；读口禁止 `GetIsXunLimitHu` 这类；Init 默认全关 |
| `XunLimit*` | Data 里该座弃权袋 / 点数 |
| `Take*` / `Play*` / 吃碰杠 Step | 三类切边，做完再清袋 |
| `HuStep::TestHu(seat, is_xun_limit_hu)` | 过手胡 / 加番发权；子类先调、禁止改入参 |
| `GetXunBaseAll` / `GetXunLimitHuPoint` | 过手巡键 / 同巡已弃最高点；禁止 `GetXunBaseTake` |
| `kNIFLimitHu` / `kNIFLimitPeng` / `kNIFLimitChi` | 通知码，在 `base_define.h` |
| `MsgTurnData` | 展示用，不是巡 |

**表现边界**：`「当前未过手，无法胡牌」` 这类浮动提示属客户端表现，服务端只发通知码 `kNIFLimitHu`（`mah_frame/base/base_define.h:48`）；开关与查询口在基类 `mah_frame/base/base_config.h:30-35`，禁止为提示新开协议或新起 XYID。

## 4. 反例

1. Config 没开关、Judge 写死「弃后再碰一律禁」。
2. 过手加番胡开了，过手胡却关着。
3. 把过手资格写进 `IsFanType*` / `CheckHu`。
4. 过手开关另开一套，Judge 回头去另一层读。
5. 摸牌清、出牌清、动作清混在同一玩法里，或 Judge 自造巡计数。
6. overlay `TestHu` 时改 `is_xun_limit_hu`，或用 `GetXunBaseTake` / 调父类前的 `GetHuFanPoint` 判加番。

## 5. RC-*

一类：`RC-XUN-QUERY`。一类：`RC-XUN-EDGE`。
