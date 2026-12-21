# CMake / 游戏注册（how-cmake）

见对照。

## 1. 对照

- 对照：新玩法怎么进入构建与注册，需要改哪些文件。
- 不对照：类职责、空壳怎么造。

## 2. 做法

1. **自动扫描**：根 `CMakeLists.txt` 遍历 `src/game_paohuzi/*/`，只要目录下有 `version/*.cpp` 就注册；`version/<game_id>.cpp` 的文件名 stem 即 game_id。
2. **玩法目标**：`add_game_targets(<game_name> <game_dir> <game_ids>)` 生成 `<game_name>_<game_id>_debug_Logic`，输出 `bin/Debug/<game_id>-debug-Logic.<version>`。
3. **版本号**：`get_unified_game_version` 从 `version/*.cpp` 读 `#define CURRENT_VER "..."`，取排序后第一个。
4. **新增玩法最小接入**：建 `src/game_paohuzi/<game>_server/` + `version/<game_id>.cpp`；无需改根 CMake。
5. **`version/<game_id>.cpp` 必须写**：`kGameLogicVersion`、`kCurrentInterfaceVersion`、`kUploadUrl`、`kUploadBranch`；`game_id` 未落地前可暂用占位，已落地必须用真实 id。
6. **公共层**：`common_game` / `zi_frame` 源文件由根 CMake `GLOB_RECURSE` 自动收集；新增公共 `.cpp` 无需改 CMake。
7. **验收**：`REGISTERED_GAMES` 非空；目标能构建；`bin/Debug` 生成对应 Logic 动态库。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `src/game_paohuzi/*/version/*.cpp` | 自动注册入口 |
| `add_game_targets` | 生成玩法目标 |
| `REGISTERED_GAMES` | 已注册玩法 |
| `CURRENT_VER` | 版本号 |
| `kGameLogicVersion` / `kUploadUrl` | 版本文件必填 |

## 4. 反例

1. 只写业务代码，不建 `version/<game_id>.cpp`。
2. 为新增玩法手工复制整段 CMake target。
3. `game_id` 已落地仍用占位文件名。
4. 把业务逻辑写进 `CMakeLists.txt`。

## 5. RC-*

一类：`RC-ZIPAI-CMAKE-REGISTER`。一类：`RC-ZIPAI-VERSION-FILE`。
