# AI 模型回放事实（fact-ai）

见对照。

## 1. 对照

- 对照：AI 回放验证模块的目录、入口、验证模式。
- 不对照：验证算法细节、OSS 下载工具用法。

## 2. 做法

1. **目录**：`src/ai_model/`，含 `ai_model_logic.h`、`ai_model_parser.h`、`ai_model_verify.h`、`ai_model_data.h`、`ai_model_types.h`、`interface/`、`protocol/replay.proto`。
2. **入口**：`GameLogic` 同时实现 `IExternalInterface`；通过 `GetAIModelInterface()` 拿 `IAIModelInInterface`，`SetModelInitialData(replay_bytes, mode)` 启动。
3. **验证模式**：`VerifyMode::kCompatible`（默认，允许版本差异/字段级回退）/ `kStrict`（同版本字节级严格）。
4. **消息分类**：`kStrictPush`、`kOptionalPush`、`kAutoReply`、`kReplayReply`。
5. **运行器**：`proj_win32/simulator/main/ai_mode/AIModeRunner`；按 `box_<id>/` 子目录走好友房模式（共享 `GameServerImpl`），平铺文件走单局模式。
6. **上报**：`IAIModelOutInterface::PostAutoTestModelResult(ok, json)`。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `src/ai_model/` | 模块目录 |
| `IAIModelInInterface` / `IAIModelOutInterface` | 入/出接口 |
| `VerifyMode` | 验证模式 |
| `AIModeRunner` | 批量回放 |

## 4. 反例

1. 把回放验证逻辑写进 Step。
2. 兼容模式当严格模式用。
3. 好友房模式每局重建 `GameServerImpl`。

## 5. RC-*

一类：`RC-ZIPAI-AI-MODEL`。
