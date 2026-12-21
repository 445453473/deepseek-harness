# 创房规则配置基线（fact-cfg）

见对照。

## 1. 对照

- 对照：父类已有哪些高频字段；人数在不在 Config；Init 是否带 JSON；已冻 JSON key 是否都被 Logic 消费；局数在不在 `BaseConfig`；系列 `CommonGameServerConfig` 口在不在 `BaseConfig`；本系列 Config 头已有访问器算不算有。
- 不对照：`AutoProperty` 怎么写；JSON key 怎么起名；Relink 配置袋字段号。不写死本局 JSON 字段名。

## 2. 做法

1. 父类已有字段以 `mah_frame/base/base_config.h` 为准（路径相对 `{code_root}/src/`）。这份**不**维护字段总表。写 Config 前对表该类 `SetXxx`/`GetXxx`：已有**禁止**再声明。人数不在 Config，落 `BaseData::PlayerCount`。详设落点 = 声明所在层：父类字段即使策略②，落点仍填框架。
   **硬卡**：系列 `CommonGameServerConfig` 已有的访问器不在 `BaseConfig`，禁止当父类口。本系列 Config 头已有访问器 = 有，禁止当没有。
2. Init 不带 JSON。禁止 Config 内 `contains`（`RC-CFG-ATOMIC`）。本玩法实际读哪些 key，以本局已冻结的创房 JSON / 已落盘配置袋（`Msg` + 系列 stem + `Config`）为准。
   **硬卡（key 以已落盘为准）**：2-arch 阶段配置 key 的字段名与字段号，以已落盘配置袋（`Msg` + 系列 stem + `Config`）/ 已冻 JSON 为准；没有落盘才按需求命名。禁止另起一套同义 key（如 `maima_count` 对 `ma_count`），改名前先查已落盘 proto。
   **硬卡（单一正名）**：一个配置语义只允许一个 `lower_snake_case` 字段名；同义双登记只保留已落盘 / 已冻的一个，展示名、中文、斜杠、`*` 不得当 `field`。同义跨创房 JSON 与对局配置袋同判：同一开关两边各起近义名（如带 `_play` / `_x4` 后缀的平行 key）也算双登记。
   **硬卡（一名一行）**：名册 config 分册同一 `field` 只允许一行；同义 / 重复行合并到保留 id，绑定迁到保留 id。
   **硬卡（一维一 key）**：同一配置项的「模式」与「数值」是两维时必须拆两个 key（如某玩法的「模式」与「档位」）；禁止把模式和默认数值塞进同一 `int32`。
   **硬卡（禁占位）**：合法取值写闭集（如 8 / 16 / 24 / 32），默认值写单一具体值；禁止「按需求表」「需求明文…」「待定」这类占位进配置表或配置袋。
   **硬卡（全量覆盖）**：配置袋必须逐 key 覆盖本局已冻结的全部配置字段，一个 key 一个字段，禁止只抄一部分。
   **硬卡**：已写出完整 key 且不是「不另开 key」的项，必须被 Logic 消费。禁止只消费其中几个。
3. **高频误判点**（不是字段总表，只防重复声明和漏复用）。**硬卡**：下表是父类字段 / 访问器，禁止把通配或截断成员名抄进创房 JSON。

| 需求侧说法 | `BaseConfig` 字段 | 访问器 | 取值 / 枚举 |
| --- | --- | --- | --- |
| 底分 | `base_score` | `SetBaseScore` / `GetBaseScore` | — |
| 封顶倍数 | `max_mult` | `SetMaxMult` / `GetMaxMult` | 倍数，不是番档。`-1` 不封顶；2 番=`4`、3 番=`8`、4 番=`16`。需求写 N 番时默认列写这个倍数，禁止改成番档 `2/3/4` |
| 轮庄 / 换庄 | `zhuang_type` | `SetZhuangType` / `GetZhuangType` | `base/macros.h`：`kZtRobBanker`=0 抢庄（赢家坐庄）/ `kZtTurnBanker`=1 轮庄（顺序轮庄） |
| 连庄次数 / 流局连庄 | —（不在 Config） | `GetLianZhuang` / `AddLianZhuang` | `BaseData` / `MsgJuData.lian_zhuang`；流局无人胡 → `ChangeZhuang` 不换庄。禁止当创房 key / 配置袋字段 |
| 初始手牌数 | `first_count` | `SetFirstCount` | — |
| 荒局张数 | `drawn_cnt` | `SetDrawnCnt` | 配 `CountWalls` / `GetDrawnCnt` 判流局 |
| 花色个数 | `suit_count` | `SetSuitCount` / `GetSuitCount` | 缺一门是另一回事，别拿它顶；禁止另造平行访问器 |
| 摸牌张数 / 杠后补张 | `take_count` / `kong_take_count` | `SetTakeCount` / `SetKongTakeCount` | — |
| 自摸加倍类型 | `self_take_mult_type` | `SetSelfTakeMultType` | `SelfTakeMultType` 枚举 |
| 起胡番 | `min_fan_` | `GetMinFan` / `SetMinFan` | — |
| 番型倍数 | `fan_mult_` | `SetFanMult(fanid, mult)` / `GetFanMult` | 按番 id，别另开倍数表 |
| 一炮多响 / 点炮胡 / 抢杠胡 | `duo_xiang_` / `discard_` / `rob_kong_` | `IsDuoXiang` / `IsDiscard` / `IsRobKong`（在 `BaseConfig`，不在 Data；禁止 `GetDuoXiang`） | 基线默认开。配置表写了本玩法默认（含默认关）就 `Set*`，禁止因基线默认开标复用 |
| 过手胡 / 加番胡 / 碰 / 吃后不能打 / 补杠 | `is_xun_limit_hu_` / `is_xun_limit_hu_add_fan_` / `is_xun_limit_pung_` / `is_xun_limit_chow_play_` / `is_xun_limit_pung_tkong_` | `IsXunLimitHu` / `IsXunLimitHuAddFan` / `IsXunLimitPung` / `IsXunLimitChowPlay` / `IsXunLimitPungTKong`（写口 `Set` + 同名；禁止 `GetIsXunLimitHu` 这类） | — |
| 托管开关 | `bot_enable` | `SetBotEnable` | — |

4. 轮庄的**行为**也在框架：`ZhuangStep::JudgeZhuang`（`com_basic/com_ju.cpp`）已做首局随机 + 非首局按 `GetZhuangType()` 分流（`kZtTurnBanker` → `GetNextSeat`，否则 `GetHuSeat()`）。要改的只是 `zhuang_type` 取值，别重写这段。连庄见上表，不在 Config。
   **硬卡**：`zhuang_type` 只管**非首局换庄**（抢庄 / 轮庄）。需求里的「首局定庄（随机庄 / 房主庄）」不是 `zhuang_type`：首局随机已在 `JudgeZhuang`，房主庄读 `BaseData::GetHostChairId()`；创房下发另立 key，禁止塞进 `zhuang_type` 或复用它取值。
5. 局数不在 `BaseConfig`。别看着「创房基础参数」就当复用，落点得单独确认。
   局数（8/16/24/32）只由平台与框架房间参数受理：玩法 Config 不解析 `round_count`、不映射 `player_count`，覆盖判定归『框架已承接』。
6. 创房差异走 JSON。对局内要同步的规则走带号配置袋（协议消息，不是 JSON 本身），别用 `StartGame` 顶。袋**内容**跟 JSON 对齐，袋的 XYID 不跟 JSON 对齐。不为开关造行牌 XYID。需求判定「不实现为配置项」→ **不得**当复用继续暴露（即使 simple 有同名字段）；按 Init 默认实现。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `BaseConfig` / `SetXxx` / `GetXxx` | 已有禁止再声明；系列口不在这里 |
| `CommonGameServerConfig` | 系列 Config；独有访问器不在 `BaseConfig`；头里已有访问器 = 有 |
| `BaseData::SetPlayerCount` | 人数不在 Config |
| `InitConfigByBox` | 只默认，不带 JSON |
| `LoadBoxJsonConfig` / `LoadGoldJsonConfig` | 每个已冻 key 都要被消费；禁止抽样 |
| `kZtRobBanker` / `kZtTurnBanker` | 轮庄取值；行为在框架 `JudgeZhuang` |
| `GetLianZhuang` / `AddLianZhuang` | 连庄次数；不在 Config；禁止当创房 key |

## 4. 反例

1. Config 再声明 `player_count` / `base_score`。
2. `InitConfigByBox(..., Json)`；Config 内 `contains`。
3. 局数当 `BaseConfig` 复用。
4. 用 `suit_count` 顶缺一门。
5. 父类已有字段落点填系列；或系列头已有访问器当没有。
6. 用 `StartGame` / JSON 顶对局配置袋。
7. 需求判定不实现仍暴露 simple 同名字段；或为流局连庄另开 JSON / 配置袋字段。
8. 为开关另造行牌 XYID，或袋号跟 JSON 数字对齐。
