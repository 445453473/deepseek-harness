---
name: fixcode
description: >
  只在对话里修 bug，或按共享知识库校验现有代码规范。
  写法只认知识库；和知识库冲突时停下来问。和第 1 步需求不一致时先记到 run，再停下来问，选定之后才改。
  本次明确传入的 profile、玩法、系列优先于本地配置。
  禁止在 playline 的 1～4 阶段、第 5 步波次环内部、phase-gate 里调用。
  允许：第 5 步开轮前 1-env 回放通道移交；第 5 步外环（内环 handoff 同轮硬接）程序缺陷必修。
  触发：修复bug、修bug、bug修复、fix bug、对话修复、修复代码、修代码、fix code、校验规范、代码规范、对照知识库检查。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# fixcode

对话里的修 bug，以及按知识库校验现有代码，只走本文件。细则在 [`references/rules.md`](references/rules.md)。

## 禁止进入流程

当前任务来自 `/playline` 的第 1～4 阶段、第 5 步**波次环内部**、阶段命令（`brief` 到 `land-source`）、`run/logs/` 或 phase-gate 时，立刻停止。先写一条状态为「拒绝」的日志，不改代码，不改阶段产物，不写 phase。

**carve-out（允许）**：

- 第 5 步**开轮前**：`1-env` 的 `replay_ready` 失败，任务是按 `runtime/1-env/replay-defects.json`（L0–L9 硬缺）补回放通道；常见 L5 构造写死轨迹、L6 Init 无门控绑快速结束，见 rules §8；
- 第 5 步**外环**（内环写出 `program-defects` / `handed_off` 后**同轮硬接**）的程序缺陷必修；移交≠收工，修完必须 `env` + `so-prep --rebuild` 交回复验。

这两种不停止。

## 调用

```text
fixcode [--profile <profile>] [--module <module>] [--series <series>] [--lane server|client]
fixcode check [--profile <profile>] [--module <module>] [--series <series>] [--lane server|client] [--dir <path>]
```

本次参数、原话、编译命令和报错路径里点名的目标优先。没点名的字段才读 `run/change.yaml`，再读 `xc_spce_info.json`。和本地配置不一致时先问。见 rules §1。

## 执行

1. 开工先记日志，结束时补上结果。两次都要跑，路径以脚本打印的为准：

```text
py -3 <技能包根>/skills/playline/fixcode/scripts/tool-fixcode-log.py start --module <module> --request "<用户原话>"
py -3 <技能包根>/skills/playline/fixcode/scripts/tool-fixcode-log.py finish --log <上一步打印的路径> --status 完成 --requirements "<读过的需求文件>" --knowledge "<读过的知识库文件>" --req-diff "<需求偏差记录或无>" --log-pull "<拉了哪份日志或未拉>" --files "<改过的文件>"
```

2. 按 rules §1 定这次的 profile、玩法、端和代码目录。
3. 需求只读第 1 步，按 rules §3。先按 rules §2 分流定要搜的索引问，再打开那一行。写法只认这些卡，只读不改。
4. 拟改写法和知识库硬卡冲突时，停下来问。`finish --status 待确认`。用户选定之前不改代码。
5. 改法和第 1 步需求不一致时，先写 `req-diff`，再停下来问按需求改还是按这次说的改。`finish --status 待确认`。选定之前不改代码。选定按这次说的改之后照改，不因需求对不上而拒绝。
6. `check`：按 rules §4 用当前知识库看点名范围内的现有代码，写出不符合项，不改代码。
7. 需要运行日志时按 rules §5。场景对拍失败按 rules §6，先分 JSON 档和代码档，只改点名的那一层。用户主动要求编译时按 rules §7。
8. **改了服务端 Logic 且 `finish --status 完成` 后**：必须立刻再跑 `env`（确认 `replay_ready`），再按 rules §8 跑 `so-prep --rebuild`，把新 debug SO **覆盖**到 `replay-table/2-so/`。开轮前通道移交：先 `env` 过，再 `so-prep`（`--rebuild` 若改了 Logic）。禁止只改源码不重编、禁止用默认 so-prep 只拷已有 SO。
9. `finish` 之后才算这次调用结束。交卷写明日志路径、`env`/`replay_ready` 结果、是否已 `--rebuild` 覆盖 `2-so`。有需求偏差时一并写明 `req-diff` 路径。

## 禁止

- 禁止在 playline 第 1～4 阶段和第 5 步**波次环内部**调用本技能。开轮前 `replay_ready` 移交、外环（handoff 同轮硬接）程序缺陷必修不在此列
- 禁止对照概要、详设、写码产物来改代码
- 禁止改知识库、需求原文、`brief` 到 `5-test-verify` 的阶段产物和 phase
- 禁止在本目录按服务端、客户端或玩法再维护一份知识库
- 禁止把游戏工程里的拉日志脚本、`config/log_mcp.json`、`tool/build` 拷进本仓库
- 禁止用本地的玩法盖掉本次已经点名的目标
- 禁止修完服务端 Logic 后不跑 `env` + `so-prep --rebuild` 就宣称可复验
