---
name: mahjong-local-dev-stack-skill
description: >-
  为麻将 gameid 登记独立 local-dev Docker stack、编译 Logic、启动 mock-server 与
  logic-host，不 recreate 其它 stack 的容器。当用户说「新加游戏 docker」「单独启动 docker」「编译新 docker」「像已有玩法那样单独起服务」，或提到 compile_game.py / --stack 时使用。
license: MIT
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# mahjong-local-dev-stack-skill

## 概述

在 `xcodeDev/game/local-dev` 下，给一个麻将 `gameid` **单独起一套 compose 项目**。共用同一份 `docker-compose.yml`，靠不同的 `-p` 项目名、主机端口、env 文件隔离。其它 stack 继续跑，不会被 recreate。

## 何时使用

- 「新加一个游戏」「单独起 docker」「像已有玩法那样单独起」
- 「编译 <gameid>」「compile_game」「--stack」
- 重启 / 停止某一套 stack，且不能动其它玩法的容器

## 边界

**做**：登记新 stack、编译 Logic `.so`、启动 / 重启 / 停止该项目的 `logic-host` + `mock-server`。

**不做**：不跑 0～7 流水线、不写 Logic C++ / Cocos UI、不从仓库根裸跑 `docker compose up`。

## 输入

缺项就问。`gameid` 对应多个玩法时（例如多个 `game_name` 共用同一 `gameid`）**禁止猜测** `game_name`。

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `gameid` | 是 | 读 `run/change.yaml` 的 `game_info.game_id` |
| `game_name` | 一对多时必填 | `mahjong_server/src/game_*/` 下的玩法目录名 |
| 是否独立 stack | 用户说「单独 / 新 docker」时默认 **是** | 未映射的 `game_name` **禁止**默默写入已有 stack 的 `.env` |
| `ui` | 新 stack 时 | 读 `run/change.yaml` 的 `client_res_id`；无值先问 |
| `label` | 新 stack 时 | 日志里显示的短名，可用中文 |

## 输出

- 运行中的容器 `{project}-logic-host-1` + `{project}-mock-server-1`
- 生成（gitignore）的 `.env.<stack>` 与 `scripts/.current_game.<stack>.json`
- `so.yaml` 里该 `gameid` → `so/compiled/<gameid>/...`（**编译缓存**；用例跑测权威在 `replay-table/1-so/`，经 `cli.py so-prep`）
- 客户端 URL：`?env=-1&gameid=<id>&ui=<ui>&mock=127.0.0.1:<mock_port>`

## 流程

工作目录：`xcodeDev/game/local-dev`
脚本：`py -3 scripts/compile_game.py` / `restart_services.py` / `stop_services.py`

勾选进度：

```
进度:
- [ ] 1. 查出 gameid / 已有 stack
- [ ] 2. 复用 stack，或登记新 stack
- [ ] 2b. CMake 预检 UNIFIED_GAMES_DIR
- [ ] 2c. logic-host 协议命名同步
- [ ] 3. compile_game.py <gameid> --up
- [ ] 4. 把客户端 URL 和重启/停止命令告诉用户
```

### 步骤 1 — 发现

```bash
cd xcodeDev/game/local-dev
py -3 scripts/compile_game.py --list
```

端口和 env 文件以 `scripts/_common.py` 的 `STACKS`、`GAME_NAME_STACK` 为准，不要凭记忆抄一张过时表。

`gameid` 命中多行且用户没给 `--game-name`：停下问。
（`compile_game.py <gameid>` 不带 `--game-name` 时按 `_common.py` 的映射表解析，不写死某个玩法。）

### 步骤 2 — 复用还是登记

**复用（已映射）：** 映射表以 `scripts/_common.py` 的 `GAME_NAME_STACK` 为准（`<game_name>` → `<stack>`）。命中即不改文件，直接步骤 3。

**登记新独立 stack：** 用户要单独 docker，或 `game_name` 不在 `GAME_NAME_STACK`（否则会落到默认 stack，recreate 其端口）。按 [reference.md](reference.md) 改文件，再步骤 3。

**强行打进已有项目** 仅当用户明确要求：
`py -3 scripts/compile_game.py <gameid> --stack <已有stack> --up`（会动该 stack 的端口）。

### 步骤 2b — CMake 预检

编译前检查 `CMakeLists.txt` 的 `UNIFIED_GAMES_DIR` 是否指向当前 `logic_series` 对应的游戏目录，不匹配则自动修复。

**问题**：`CMakeLists.txt` 第 10 行 `UNIFIED_GAMES_DIR` 硬编码系列目录（如 `game_scmj`）。切换系列时若不修改，CMake 扫描不到游戏目录，报 `No games registered` 致命错误。

```bash
py -3 <技能包根>/scripts/test-verify/ensure_cmake_games_dir.py
```

脚本从 `xc_spce_info.json` 读 `logic_series`，推断 `game_<series>`，检查并修复 `CMakeLists.txt`。只检查不修复加 `--check`；写预检日志加 `--module-dir <dir>`。

输出 `matched`（已匹配）/ `fixed`（已修复）/ `mismatch`（不匹配且 `--check`）/ `error`（文件缺失）。非 0 退出码才阻断。

### 步骤 2c — logic-host 协议命名同步

编译前检查 logic-host 源码是否引用了与 game_scmj 协议定义不配对的旧命名，自动替换。

**问题**：game_scmj 的 `scmj_protocol.proto` 更新协议命名和消息拆分后，logic-host 的 `host_table.cpp` / `series_scmj.cpp` / `CMakeLists.txt` 可能仍引用旧命名，导致编译失败。

```bash
py -3 <技能包根>/scripts/test-verify/sync_logic_host_protocol.py
```

脚本扫描 logic-host 目录下 `CMakeLists.txt` + `src/*.cpp` + `src/*.h`，按已知映射表自动替换。只检查不修改加 `--check`；写预检日志加 `--module-dir <dir>`。

已知映射表覆盖两类问题：
1. protobuf 命名空间/路径变更（`cm_protocol` → `scmj_protocol`、`CMXY_` → `SCMJ_` 等）
2. 协议消息拆分（`SCMJ_HUAN` → `SCMJ_EXCHANGE_REC`、`MsgHuan` → `MsgExchangeRec` 等）

发现新的不配对问题时，在脚本的 `PROTOCOL_RENAMES` 列表追加映射条目。

输出 `synced`（已同步）/ `fixed`（已修复）。退出码 0 不阻断。

### 步骤 3 — 编译并启动

先确认 Docker Desktop 已开。Apple Silicon 首次编 `linux/amd64` 会较慢。

```bash
py -3 scripts/compile_game.py <gameid> --up
# 一对多时:
py -3 scripts/compile_game.py <gameid> --game-name <game_name> --up
```

`--up` 会写该 stack 的 env、构建 `logic-host` + `mock-server`、抽出 `.so`、更新 `so.yaml`，并且 **只** force-recreate 这一套 compose 项目。

只编译不启动：去掉 `--up`，再执行
`py -3 scripts/restart_services.py --stack <stack>`。

### 步骤 4 — 回给用户

报出 stack 名、`project`、mock/logic 主机端口、客户端 URL。之后重启 / 停止：

```bash
py -3 scripts/restart_services.py --stack <stack>
py -3 scripts/stop_services.py --stack <stack>
py -3 scripts/stop_services.py --stack <stack> --down
```

## 约束

- **禁止**对非默认玩法裸跑 `docker compose up`，会 recreate 默认 stack 的容器。
- **禁止**再复制一份 `docker-compose.yml` 服务。隔离靠 `-p` + env + 主机端口。
- 主机端口：取 `STACKS` 里当前最大一对的下一对（现有 `4105/9700`、`4106/9701`、`4107/9702`、`4108/9703` → 下一对 `4109/9704`）。容器内端口仍是 `4105` / `9700`。
- 新 env 文件：`.env.<stack>`（历史上个别 stack 用无后缀 `.env`，以 `_common.py` 的 `env_file` 为准）。写入 `local-dev/.gitignore`。
- `so.yaml` 路径必须在 `$HOME` 下（compose 只挂了家目录）。
- 不要提交生成的 `.env*` 或 `scripts/.current_game*.json`。
- Docker Hub 不通时基础镜像一律走 DaoCloud：`ubuntu:22.04` 用 `BASE_IMAGE`，`node:20-alpine` 用 `NODE_IMAGE`。不要写回 `docker.io/library/...`。
