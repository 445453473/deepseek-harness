<!--
@xc.asset id: fw-mah-stub-layer-short
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: stub layer short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

﻿# 玩法层 Stub（短卡片）

对应总则 **①优先用父类**（见 `fw-mah-inherit-priority-short`）。

写 `<game>_server` 下 `game_*.h` / `server_*.h` 时：

1. **默认（①）**：空派生即可
   `class GameAlgorithm : public CommonGameAlgorithm {};`
2. **必须**：有空类定义；禁止文件里只有 `#include`。
3. **`game_logic`**：持有派生子系统成员 + covariant getter + `DYNAMICCREATE`；无差异的业务可转发 common。
4. **禁止**：为「目录对称」再实现一套与 common 相同的 Step `.cpp`（那是跳过①直接③）。
5. **允许覆写（②）**：仅当任务 acceptance 写明玩法差异点（design「server 差异覆写」）。
6. Algorithm / FanType / Data / Config / Context 实装面在 common；玩法层默认空 stub；
   stub 卡禁止再写 `TestFan`/`MakeFanFuncParams`/完整业务逻辑。
