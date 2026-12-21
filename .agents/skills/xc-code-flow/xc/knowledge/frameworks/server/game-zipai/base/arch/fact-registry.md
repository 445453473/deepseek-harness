# 名册与符号事实（fact-registry）

见对照。

## 1. 对照

- 对照：字牌工程里“步骤、状态、协议、配置、数据”的名册事实分别以什么为准。
- 不对照：名册怎么推导、怎么映射到 OU。

## 2. 做法

1. **没有独立注册表文件**。名册必须从代码派生，禁止臆造。
2. **步骤名册**：以 `game_init.cpp` 的 `InitStepForBox` / `InitStepForGold` 实际 `CreateStep<T>` 与 `AddNext/AddNexts` 为准。
3. **状态名册**：基础阶段在 `zi_frame/define/base_define.h` 的 `GameState` + `kStepNameStrings`；扩展阶段在 `common_game/comm_game_define.h` 的 `GameStateEx` + `kStepExNameStrings`，两数组必须与枚举顺序一致。
4. **协议名册**：`zi_frame/protocol/base_protocol.proto`（`BP_XYID`）+ `common_game/protocol/gm_protocol.proto`（`GMXY_XYID`）+ 本玩法 `protocol/*.proto`。
5. **配置名册**：`zi_frame/base/base_config.h` 的 `AutoProperty` 字段 + `CommGameServerConfig` + 本玩法 `server_config.h`。
6. **数据名册**：`zi_frame/base/base_data.h` + `CommGameServerData` + 本玩法 `server_data.h`。
7. **类名约定**：框架 `BaseXxx`，公共层 `CommGameXxx`，玩法层 `GameXxx` 或直接复用框架/公共 Step。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `GameState` / `kStepNameStrings` | 基础阶段与名称 |
| `GameStateEx` / `kStepExNameStrings` | 扩展阶段与名称 |
| `BP_XYID` / `GMXY_XYID` | 协议号段 |
| `BaseConfig` / `CommGameServerConfig` / `ServerConfig` | 配置三层 |
| `BaseData` / `CommGameServerData` / `ServerData` | 数据三层 |
| `CreateStep<T>` | 步骤名册真实来源 |

## 4. 反例

1. 从文档抄步骤名，不核对 `game_init.cpp`。
2. 只改 `GameStateEx`，不补 `kStepExNameStrings`。
3. 给扩展阶段复用基础 `GameState` 值。
4. 把配置默认值写成 Step 里的常量。

## 5. RC-*

一类：`RC-ZIPAI-REGISTRY-SOURCE`。一类：`RC-ZIPAI-STATE-NAME`。
