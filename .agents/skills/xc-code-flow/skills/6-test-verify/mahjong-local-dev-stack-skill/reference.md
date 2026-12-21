# 新 local-dev stack — 改哪些文件

运行时以 `scripts/_common.py` 的 `STACKS`、`GAME_NAME_STACK` 为唯一事实源。
本文件是登记 **新独立 stack** 时的改文件清单。

根目录：`xcodeDev/game/local-dev`

占位符：

| 占位符 | 示例 |
| --- | --- |
| `<stack>` | `newmj`（compose 项目名 + `--stack` 键，ascii） |
| `<label>` | `新玩法中文名` |
| `<game_name>` | `newmj_server` |
| `<gameid>` | `42xxx` |
| `<series>` | `game_newmj` |
| `<ui>` | `10001` |
| `<mock_port>` | 下一空闲端口，如 `4109` |
| `<logic_port>` | 下一空闲端口，如 `9704` |
| `<env_file>` | `.env.<stack>`（个别 stack 用无后缀 `.env`，以 `_common.py` 的 `env_file` 为准） |

## 1. `scripts/_common.py`

写入 `STACKS`：

```python
"<stack>": {
    "label": "<label>",
    "project": "<stack>",
    "env_file": ".env.<stack>",
    "mock_port": <mock_port>,
    "logic_port": <logic_port>,
    "ui": "<ui>",
},
```

写入 `GAME_NAME_STACK`：

```python
"<game_name>": "<stack>",
```

同步改模块顶部的 stack 列表注释。`stack_help()` / `--stack` 选项会自动带上新项。
`compile_game.py` / `restart_services.py` / `stop_services.py` 的 argparse **不必**再手写一行 `choices=`。

可选：在 `compile_game.py` 文件头注释里补一行新映射。

## 2. `game.env.<stack>.example`

```text
# <label> 独立环境。复制为 local-dev/.env.<stack>，或直接:
#   python3 scripts/compile_game.py <gameid> --up
# 会写本文件并启动 compose 项目 <stack>（端口 <mock_port>/<logic_port>）。
# 不会 recreate 其它 stack 的容器。
#
# 客户端预览:
#   ?env=-1&gameid=<gameid>&ui=<ui>&mock=127.0.0.1:<mock_port>

GAME_ID=<gameid>
GAME_NAME=<game_name>
GAME_SERIES=<series>
GAME_TARGET=<game_name>_<gameid>_debug_Logic
APP_ID=<gameid>
ROOM_ID=<gameid>
MOCK_PUBLISH_PORT=<mock_port>
LOGIC_HOST_PUBLISH_PORT=<logic_port>
COMPOSE_PROJECT_NAME=<stack>
SCENARIO_MODE=0
```

## 3. `.gitignore`

追加：

```
.env.<stack>
```

（`scripts/.current_game.*.json` 已经 ignore。）

## 4. `README.md`

在并行 stack 表里加一列/一行，并补启动/停止示例：

```bash
python3 scripts/compile_game.py <gameid> --up
python3 scripts/restart_services.py --stack <stack>
python3 scripts/stop_services.py --stack <stack>
```

客户端：

```
?env=-1&gameid=<gameid>&ui=<ui>&mock=127.0.0.1:<mock_port>
```

可选：顺手改 `game.env.example`、`so.yaml`、`docker-compose.yml` 里的主机端口说明。

## 5. 不要改

- `docker-compose.yml` 的 **services**（已插值 `MOCK_PUBLISH_PORT` / `LOGIC_HOST_PUBLISH_PORT` / `GAME_*`）
- 其它 stack 的 `.env` 及其它 stack 专属文件
- Logic C++ / Cocos 源码

## 6. 当前已登记清单

不要在文档里抄具体 gameid / series / 端口；运行时以 `scripts/_common.py` 的 `STACKS`、`GAME_NAME_STACK` 为唯一事实源：

```bash
python3 scripts/compile_game.py --list
```

需要举例时从上面输出里取当前真实值，禁止凭记忆或文档写死。
