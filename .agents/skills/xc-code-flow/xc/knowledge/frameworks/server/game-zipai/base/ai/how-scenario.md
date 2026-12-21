# Scenario / AI 场景（how-scenario）

见对照。

## 1. 对照

- 对照：用固定牌局/录像跑一条场景时，入口和产物在哪。
- 不对照：回放协议字段、验证算法。

## 2. 做法

1. 场景输入：回放二进制（`ai_model_input.bin`）或 `box_<id>/` 目录。
2. 运行：`proj_win32/simulator` → `AIModeRunner`。
3. 好友房：同包厢共享 `GameServerImpl`，`ResetForNextGame()` 保留 `context_`。
4. 结果：`PostAutoTestModelResult(ok, json)`；失败含 `expected_index` / `actual_index` / `reason`。
5. 新玩法接场景：复用 `ai_model`，只补协议分类与字段比对；不改 `AIModelLogic` 主流程。
6. 场景 fixture 与代码一起维护，避免“代码生成了但没有可执行场景”。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `AIModeRunner` | 场景运行器 |
| `SetModelInitialData` | 注入回放 |
| `ResetForNextGame` | 续局 |
| `PostAutoTestModelResult` | 结果上报 |

## 4. 反例

1. 场景直接调 Step 私有口。
2. 续局不保留 `context_`。
3. 失败后继续跑后续局。

## 5. RC-*

一类：`RC-ZIPAI-SCENARIO`。
