---
name: 1-test-env-skill
description: 回放通道可达性闸 → 1-env/。核心验源码核心流；未过不得 so-prep / run。驱动 fixcode 补齐后再续。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 1-test-env-skill

规则索引：`../test-gamelogic-rule-skill/references/rules.md`（编排）。开轮第一步。核心是**回放通道本身是否具备**（静态核心流）；host / `so_action` 为附属。

实现：`scripts/xc-test/core/pipeline/replay_ready.py`（`scan_replay_ready` / `resolve_scan_roots`），由 `cli.py env` → `env.check` 调用。写法口径对照知识库 `how-scenario.md` / `how-replay.md`。

## 判断（Agent）

- `replay_ready` 失败 → 读 `runtime/1-env/replay-defects.json`，开轮前驱动 `skills/playline/fixcode` 补通道；修完再跑本步。未过 **不得** `so-prep` / `run`。
- `items` 里 `status=soft` **不挡** `replay_ready=pass`（建议修，不强制）；只有 `fail` 进 `defects` 并拉红。
- host 失败 → 修 docker / 拉回放镜像后重验。
- 占位 pass（`bootstrap`）不算过。`data --draft` / `fixtures` 可不依赖 env。

## 核心流检查（L0–L9）

只扫本模块 `logic_series` 对应系列根（`code_root/src/game_<series>/`），不扫同级其它系列。不锁死具体 `AIModelGame*` 类名。

| id | 硬/软 | 查什么 |
| --- | --- | --- |
| L0 | 硬 | 系列下有 `common_ai_model/{scenario,replay}`、`ai_model_game/{scenario,replay}`；覆写 `GetAIModelLogic` / `GetScenarioLogic` |
| L1 | 硬 | 两处 getter 焊 `SetGameInterface`（可跨行/中间变量） |
| L2 | 硬+软 | `InitStep` 使用 `GetIsAIModel`（赋值/`if`/`?:`）；AI 分支无 `CreateStep` 时 **soft** |
| L3 | 硬+软 | `SetIsAIModel` 与 `IsEnabled` 同函数（优先 `OnGameStart`）；仅字符邻近 → soft |
| L4 | 硬 | `GetIsAIModel` 分支把 `OnHandleServerMessage` 分到 scenario，且 scenario 有该函数 |
| L5 | 硬 | 系列源码在 AI/`IsEnabled` 门控下打开轨迹；**构造函数写死打开 → fail** |
| L6 | 硬 | `SetQuickEndCallback` + `kQuick`，且函数体内有 AI/`IsEnabled`/`enabled` 门控；**Init/构造无条件绑 → fail** |
| L7 | 硬+软 | 权威 `code_root/src/ai_model`：`MsgEndGame` → `FinalizeAndReport`；系列 `EndGame`/`OnGameEnd` 调上报 → fail；build_context 副本缺路径 → soft；无框架 → skip |
| L8 | 硬 | 系列调用 `RecordHuSettlement` |
| L9 | 软 | `CMakeLists.txt` 已登记本系列目录名 |

## 脚本 / 动作

```text
py -3 <技能包根>/scripts/xc-test/cli.py env --module <module>
```

写入下面产物。失败时 status=fail，仍落盘。`so_action` 为 `skip`|`copy`|`compile`|`blocked`，供 `2-test-so-prep-skill` 消费（`replay_ready` 未过时为 `blocked`）。

## 产物

| 面 | 路径 |
| --- | --- |
| 人读 | `replay-table/1-env/report.md` |
| 机读 | `replay-table/runtime/1-env/status.json`（含 `replay_ready`、`so_action`、`items`） |
| 缺陷 | `replay-table/runtime/1-env/replay-defects.json`（仅 hard fail） |
| 指纹 | `replay-table/runtime/1-env/source_fingerprint.json`（系列回放相关源；供 so_action skip） |

## 禁止

- 禁止 env 未过时跑 **so-prep（除排查）** 或 **run**。
- 不把「env 未过」当成挡住 `data --draft` / `fixtures` 的理由。
- 禁止把 soft 项当成必须停轮的硬失败；也禁止忽略 hard fail 强行 so-prep。
