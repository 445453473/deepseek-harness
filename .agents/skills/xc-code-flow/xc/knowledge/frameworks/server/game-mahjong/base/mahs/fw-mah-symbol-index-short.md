<!--
@xc.asset id: fw-mah-symbol-index-short
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: symbol index short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

﻿# 符号索引短卡片（窄读入口）

| 符号 | 落点提示 |
|------|----------|
| `CommonGameLogic` | `game_<series>/common_game/`（新式） |
| `CommonGameInit` | 同上；`InitStepForBox/Gold` |
| `CommonGameFanType` | 番型**判定库**（`IsFanType*`）；注册在 Init::AddFanType |
| `BoxXxxStep` / `GameXxxStep` | 新系列 Step 命名 / 旧系列命名习惯 |
| `ServerData` / `ServerConfig` | AutoProperty 字段；common 基类 / server 子类 |
| `GameAIModelLogic` | `ai_model_game/replay/` |
| Fan / State / LiuShui / Proto 段 | **`id_registry.yaml`** |

## 框架宏 / 无效值（强制 · 禁裸 `-1`）

| 符号 | 定义 | 用途 |
|------|------|------|
| `INVALID_SEAT` | `mah_frame/base/base_define.h`（`-1`） | **无效座位**（`piao_seat_` / `GetPiaoSeat` / `GameClock.chair_id`…） |
| `INVALID_ID` | `mah_frame/interface/logic_interface.h`（`-1`） | 通用无效编号；`GetNextSeat` 失败返回值 |
| `GetNextSeat(seat)` | `BaseData`（已声明有参） | 相对下一座 `(seat+1)%n` |
| AutoProperty 无参 Get | 如 `GetPreSeat()` | **状态/步骤字段**，不是相对座位几何；禁臆造有参重载（见 `fw-mah-api-signatures-short` §6 / **G8** `G8_FRAME_API_BAD_ARITY`） |
| 相对上一座 | 手算 `(seat+n-1)%n` | 勿用状态 Get「凑」上一座 |
| `MV_NONE` | 牌值无效 | **无牌/未翻开**（`GetOpen`/`GetJustPlay`）；**禁止**把牌值无效再映射成座位式 `-1` |
| `INVALID_TABLE` | `logic_interface.h`（`0`） | 无效桌子号（非座位） |

座位比较/赋值用 `INVALID_SEAT`；牌值用 `MV_NONE`。`SetFanMult(id,-1)` 禁用番仍用 `-1`（番倍数语义，见 `fw-mah-api-signatures-short` §5）。

需要更深符号表时：先 Grep `src/game_<series>/`，再按需扩本 Pack 短卡。
