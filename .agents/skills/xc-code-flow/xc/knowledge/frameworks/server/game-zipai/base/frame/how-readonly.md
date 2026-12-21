# 只读边界（how-readonly）

见对照。

## 1. 对照

- 对照：哪些文件绝对只读、哪些允许新增、哪些是生成目标。
- 不对照：某个类怎么实现。

## 2. 做法

1. **只读**：`src/zi_frame/**` 全部。
2. **已有文件只读**：`src/game_paohuzi/common_game/**` 现有文件；确需公共能力时只允许新增文件。
3. **生成目标**：`src/game_paohuzi/<game>_server/**`（含 `protocol/`、`version/`）。
4. **构建文件**：根 `CMakeLists.txt` 只做必要接入；新增玩法依赖自动扫描，通常不改。
5. 若公共层新增文件，必须登记文件名、命名空间、用途；合入后视为已有文件，后续只读。
6. 需要改 `zi_frame` 或 `common_game` 已有文件时，停止并升级为框架变更审批，不在玩法生成里做。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `src/zi_frame/**` | 只读 |
| `src/game_paohuzi/common_game/**` 已有文件 | 只读 |
| `src/game_paohuzi/<game>_server/**` | 生成目标 |
| `CMakeLists.txt` | 构建接入 |

## 4. 反例

1. 直接改 `zi_frame` 的 Step 基类。
2. 改 `comm_game_server_config.h` 加玩法字段。
3. 把玩法规则写进 `common_game`。
4. 生成代码回写到框架目录。

## 5. RC-*

一类：`RC-ZIPAI-READONLY-VIOLATION`。
