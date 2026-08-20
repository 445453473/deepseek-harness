<!--
@xc.asset id: fw-mah-architecture-short
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: architecture short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

﻿# 架构短卡片（麻将）

**总则（全模块）**：①优先用父类 → ②继承重写差异 → ③最后才自己生成。
细则见默认挂载卡 `fw-mah-inherit-priority-short`。

1. 分层：`mah_frame` → `common_game` → `<game>_server`；禁止跨层继承、禁止跳层。
2. **首款新系列**：可运行逻辑默认写在 **`common_game`（③）**；`<game>_server` **默认空派生 stub（①）**
   `class GameXxx : public CommonGameXxx {};`（须有空类；禁止只 `#include`）。
   `DYNAMICCREATE` **只在**玩法 `game_logic`。
3. **禁止双实装**：同一 Step/组件不要在 common 与 server 各写一套完整 `.cpp`。
   server/com_game 仅在有明确玩法差异时 **② override**；无差异保持空 stub。
4. **Context = 协议出口**（SendSceneOnRelink* / SendXxx / FillMsgXxx + `*.pb.h`），不是缓存容器；先复用父类发包能力。
5. Step 改数据后调 Context 发包；禁止 Step 内直发；焊装优先父类/common `Box*`。
6. **Logic 边界**（见 `fw-mah-logic-short`）：对局从 `OnGameStart`/StartStep 起；Enter/Ready 不属于 Logic。
   HandleMessage 按 `lml`+增量 XYID 段转发 Context；**禁止**在 `*_logic.h` 内嵌 CmdId 1001~1009。
7. **枚举落点**：①框架/`base_define` → ②`common_game_define.h` → ③`game_define.h`；XYID → `.proto`。
   **番型 ID 例外**：→ `common_game_fan_type.h` / `game_fan_type.h`（`fw-mah-fantype-short`），不进 define。
8. **协议**：①`lml_protocol` → ②系列 proto → ③玩法 proto（可空）；见 `fw-mah-proto-short`。
9. **番型**：`IsFanType*` + `Init::AddFanType→AddFan`（见 `fw-mah-fantype-short`）；禁 fan_type 内 static map 注册表。
10. **Data/Config**：`AutoProperty`/`AutoPropertyBySeat`（见 `fw-mah-data-config-short`）；禁手写 Get/Set 袋。
11. 改 `common_game` / `mah_frame` 须授权；细节以系列 index / id-registry 为准。
12. 执行期不足时换本 Pack 其它短卡或 `.bp.md` 摘录；禁止通读他系列/`mah_frame` 全文交差。
13. **CMake 工程接入（新建系列强制）**：`scaffold_game` ≠ 可编译。须改 code_root `CMakeLists.txt`：
    系列目录扫描 + `common_game` 源收集 + `add_game_targets` 分支（见 `fw-mah-cmake-short`）。
    否则 `build-game` 只留本系列时 `REGISTERED_GAMES` 为空、无 `<game>_server_debug`。
