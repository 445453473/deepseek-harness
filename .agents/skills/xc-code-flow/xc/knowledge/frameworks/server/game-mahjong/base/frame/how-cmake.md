# CMake / 工程接入

见对照。

## 1. 对照

- 对照：本系列怎么挂进可执行目标。
- 不对照：类职责、空壳怎么造。

## 2. 做法

1. **硬卡**：禁止通读无关系列业务 `.cpp` 交差。
    **新建系列（`mode=new`）**：在 `{code_root}` 的 `CMakeLists.txt` 中完成系列扫描、源码收集和目标注册。
2. **系列目录扫描 / 白名单**：把 `game_<series>` 加入「可扫描的系列目录」列表（或等价 `if(EXISTS …/game_<series>)`）。禁止只硬编码旧三系列导致同步后本系列不可见。
3. **`common_game` 源码收集**：为本系列收集 `src/game_<series>/common_game/**/*.cpp`（及协议/必要头路径），与已有系列同模式。勿漏 `com_game/`、`protocol/` 生成物依赖（按工程既有写法）。
4. **`add_game_targets`（或等价）分支**：为 `src/game_<series>/<game>_server` 注册玩法目标（如 `hmj_server` / `hmj_server_debug`）。保证 `REGISTERED_GAMES`（或工程等价变量）非空且含本玩法。
5. **已有系列只加玩法（`mode=existing`）**：系列扫描 / common_game 收集已存在 → **只补**该 `<game>_server` 的 `add_game_targets` 分支。禁止重写整份 CMake「平行拷贝」。
6. **硬卡**：`game_id` 已落地必须改成 `version/<game_id>.cpp`，禁止再留 `10000.cpp`。
7. **正式包宏（强制）**：`CMakeLists.txt` 用 `DM_BUILD_CHANNEL=prod|test` 控制构建通道；`prod` 必须给目标加 `DM_FORCE_DISABLE_SPECF`，`test` 不加。代码里的 `#ifdef DM_FORCE_DISABLE_SPECF` 分支按此宏生效：正式包强制 `SetIsGod(false)` / `SetIsOpenCard(false)`，`BaseData::GetIsAIModel` 固定返回 `false`。该读写口在 `mah_frame`，非虚函数，系列和玩法不得再声明；禁止在玩法层另造等价宏或绕过。
   **验收**：`CMakeLists.txt` 出现 `game_<series>`（目录或变量）；common_game 源收集覆盖本系列；`add_game_targets`（或等价）含 `<game>_server`；配置后存在可构建目标（如 `<game>_server_debug`），不再出现 `No games registered`；`tool/active_games.json` 含本玩法 `version/<game_id>.cpp` 对应 id；`version/10000.cpp`：拷贝自 simple 的正式 id，真实 `game_id` **未**落地可暂留，**已落地**必须改成 `version/<game_id>.cpp`，禁止再留 `10000.cpp`；未改 `mah_frame/`；未把业务逻辑塞进 CMake。

### VS 工程与 version 文件

- 本工程 VS 解决方案由工程脚本按磁盘实际文件重生成；新增 / 删除源文件后必须先重生成再编译，禁止手改工程文件清单。
- `version/<game_id>.cpp` 必须先存在（脚手架按模板生成）；工程按 `version/*.cpp` 识别 GameID，缺文件必现 C1083。这只决定 VS 工程认哪个 GameID，不代替系列扫描。
- **硬卡**：禁止因为 `version/*.cpp` 已在、或本地 `simulator.sln` 已有本玩法配置，就跳过 CMake。`game_<series>` 未写进系列扫描列表时，远端配置扫不到该目录，`REGISTERED_GAMES` 为空，停在 `No games registered`。
- 生成顺序：同步 proto → 生成 `.pb.h` / `.pb.cc` → 重生成工程 → 编译。
- 缺文件报 C1083 时先查"磁盘有没有这个文件"，再去查工程登记，禁止反向猜。
- 跨目录引用系列 common 头用全路径 `game_<series>/common_game/...`；生成器加 include 目录时必须同时含 `src/game_<series>` 与 `src/game_<series>/common_game` 根，只列子目录会因短包含报 C1083。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `game_<series>` | 可扫描系列目录 / `if(EXISTS …)` |
| `add_game_targets` | 注册 `<game>_server` / `<game>_server_debug` |
| `REGISTERED_GAMES` | 非空且含本玩法 |
| `tool/active_games.json` | 含本玩法 `version/<game_id>.cpp` 对应 id |
| `version/10000.cpp` | `game_id` 已落地则必须改成 `version/<game_id>.cpp` |
| `DM_BUILD_CHANNEL` | CMake 缓存变量，`prod` / `test`，默认 `test` |
| `DM_FORCE_DISABLE_SPECF` | `prod` 时 define；正式包强制关做牌；`BaseData::GetIsAIModel` 固定返回 `false`，且不可重写 |

## 4. 反例

1. 只脚手架 / 只写业务代码，假定「同步 build-game 会自动注册」。
2. 仅改本地缓存，不改 `code_root` 下真实 `CMakeLists.txt`。
3. 复制他系列整段 CMake 却漏改系列名。
4. 漏 `add_game_targets`。
5. `game_id` 已落地仍留本玩法 `version/10000.cpp`。
6. 模板默认 version 文件名不一定是 10000.cpp（当前 game_simple/simple_server/version 为 42296.cpp）；脚手架整目录复制后必须清理与 simple 模板同内容的非 <game_id>.cpp，禁止只看 10000。
7. 看见 `version/*.cpp` 或本地 sln 已有玩法配置就跳过 CMake，不把 `game_<series>` 写进系列扫描列表。
