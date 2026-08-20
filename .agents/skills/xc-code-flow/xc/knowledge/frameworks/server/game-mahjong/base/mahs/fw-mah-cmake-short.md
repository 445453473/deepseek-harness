<!--
@xc.asset id: fw-mah-cmake-short
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: cmake short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

<!-- weak-model card：新建系列 / 玩法目标能编进工程时强制 -->

# CMake / 工程接入（弱模型短卡）

**总则**：`scaffold_game` 只搭 `src/game_<series>/` 目录树；**不会**自动把系列编进可执行目标。
`build-game` 同步时常**清空远端其它系列、只留本系列**——若 CMake 仍只扫 `game_simple` / `game_scmj` / `game_gzmj`，则 `REGISTERED_GAMES` 为空 → `No games registered` → 无 `<game>_server_debug` 目标。

写/改 `CMakeLists.txt`（及同级 `cmake/*.cmake` 若有）时强制。

## 必须（新建系列 `mode=new`）

在 **code_root**（`…/mahjong_server`）的 `CMakeLists.txt` 中完成与已有系列（simple/scmj/gzmj）**同构**的三处接入：

1. **系列目录扫描 / 白名单**
   - 把 `game_<series>` 加入「可扫描的系列目录」列表（或等价 `if(EXISTS …/game_<series>)`）。
   - 禁止只硬编码旧三系列导致同步后本系列不可见。

2. **`common_game` 源码收集**
   - 为本系列收集 `src/game_<series>/common_game/**/*.cpp`（及协议/必要头路径），与已有系列同模式。
   - 勿漏 `com_game/`、`protocol/` 生成物依赖（按工程既有写法）。

3. **`add_game_targets`（或等价）分支**
   - 为 `src/game_<series>/<game>_server` 注册玩法目标（如 `hmj_server` / `hmj_server_debug`）。
   - 保证 `REGISTERED_GAMES`（或工程等价变量）非空且含本玩法。

## 已有系列只加玩法（`mode=existing`）

- 系列扫描 / common_game 收集已存在 → **只补**该 `<game>_server` 的 `add_game_targets` 分支。
- 禁止重写整份 CMake「平行拷贝」。

## 验收口令

- [ ] `CMakeLists.txt` 出现 `game_<series>`（目录或变量）
- [ ] common_game 源收集覆盖本系列
- [ ] `add_game_targets`（或等价）含 `<game>_server`
- [ ] 配置后存在可构建目标（如 `<game>_server_debug`）；不再出现 `No games registered`
- [ ] `tool/active_games.json` 含本玩法 `version/<game_id>.cpp` 对应 id（G8）
- [ ] 真实 game_id 已落地后，玩法 `version/` **不得再留脚手架 `10000.cpp`**（`simple_server` 除外；闸门 `G8_PLACEHOLDER_VERSION_10000` / `PLACEHOLDER_VERSION_10000`）
- [ ] 未改 `mah_frame/`；未把业务逻辑塞进 CMake

## 禁止

- 只脚手架 / 只写业务代码、假定「同步 build-game 会自动注册」
- 仅改本地缓存、不改 code_root 下真实 `CMakeLists.txt`
- 为对称复制他系列整段 CMake 却漏改系列名（残留 `game_gzmj` 字符串当本系列）

细则对齐工程内既有 `game_gzmj` / `game_scmj` 写法；**禁止**通读无关系列业务 `.cpp` 交差。
