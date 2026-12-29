---
name: mahjong-local-dev-stack
user-invocable: true
description: "麻将 local-dev：为新 gameid 注册独立 Docker stack、编译 Logic、启动 mock-server + logic-host。不进 0～7 阶段链，不 recreate 其它玩法容器。"
---

> DSH：本技能可单独调用。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把工作区联接目录、`.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# mahjong-local-dev-stack

> 工具型能力，**不是** 0～7 节点，不进 `flow.yaml`。
> 调用：读取 `skills/accept-build/mahjong-local-dev-stack-skill/SKILL.md`
> 实现：`xcodeDev/game/local-dev/scripts/`

## 角色

给一个麻将 `gameid` 单独起一套 compose 项目（独立端口 / `.env.<stack>`），或只编译并启动已有 stack。

**不做**：不写 Logic / 客户端代码、不改 `run/change.yaml.phase`、不跑 accept-build、不用裸 `docker compose up` 覆盖血战。

## 输入

```text
mahjong-local-dev-stack --gameid <id> [--game-name <dir>] [--stack <key>] [--up]
```

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `--gameid` | 是 | 如 `10000` / `42272` / `42279` / `42320` |
| `--game-name` | gameid 一对多时必填 | 如 `simple_server` / `hzmj_server`（`10000` 一对多；`42320` 只走 `hzmj_server`） |
| `--stack` | 否 | 已映射则自动选；新玩法要单独 docker 时先登记 stack |
| `--up` | 否 | 编译后启动；默认在用户要求「启动」时打开 |

## 执行

1. 读 `skills/accept-build/mahjong-local-dev-stack-skill/SKILL.md`，按其中「流程」执行。
2. 新 stack 的文件改法见同目录 `reference.md`。
3. 在 `local-dev/` 跑 `python3 scripts/compile_game.py <gameid> --up`。
4. 把 mock 端口和客户端 URL 回给用户。
