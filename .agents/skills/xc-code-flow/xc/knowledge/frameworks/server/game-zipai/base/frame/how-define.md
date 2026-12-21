# 玩法定义头（how-define）

见对照。

## 1. 对照

- 对照：玩法枚举、扩展状态、常量应该写在哪、怎么 include。
- 不对照：配置字段、数据字段、协议字段。

## 2. 做法

1. `game_define.h` 默认只做转发：
   `#include "common_game/comm_game_define.h"`；无差异不重复定义。
2. 玩法独有枚举/常量追加在 include 之后，并带玩法前缀，避免与公共层同名。创房配置的互斥模式或类别先查已有枚举，无则按归属新增；实际数量或计量不因选项有限就另造枚举。各档数值沿用已冻结配置，业务分支与规则映射使用枚举名。
3. 扩展阶段号只加在 `comm_game_define.h` 的 `GameStateEx`（公共层新增文件或已存在枚举追加），从 `kGameStateCount` 起；数组 `kStepExNameStrings` 同步。
4. 番型 ID 用 `base_define.h` 的 `HengYangShiHuFanType`；玩法新增番型追加在该枚举的 `kHyFanMingTangCount` 之前，并同步倍率配置。
5. 错误码用 `ActionFlag`；新增动作失败码按既有分组追加，不复用旧值。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `#include "common_game/comm_game_define.h"` | 玩法定义头默认内容 |
| `GameStateEx` | 扩展阶段枚举 |
| `kStepExNameStrings` | 扩展阶段名称 |
| `HengYangShiHuFanType` | 番型 ID |
| `ActionFlag` | 操作失败码 |

## 4. 反例

1. 在 `game_define.h` 重新定义 `GameState` / `PowerFlag`。
2. 新增阶段只写枚举，不补名称数组。
3. 番型 ID 跳过 `kHyFanMingTangCount` 边界。
4. 玩法常量与公共层同名。

## 5. RC-*

一类：`RC-ZIPAI-DEFINE-DUP`。一类：`RC-ZIPAI-DEFINE-STATE`。
