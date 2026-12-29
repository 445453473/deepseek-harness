# Server Selftest Flow（server 侧自测）

server lane Phase 4.5，在 server_runtime 之后执行。编译通过 + 容器 healthy 只说明"装齐了"，
本阶段回答"能不能真跑":protocol-bot 冒烟 + 阶段断言。

## 触发条件

| 条件 | 说明 |
|---|---|
| `lane` | server 或 both |
| `--selftest` | 默认 true；false 时整段跳过（status=skip） |
| 前置 | server_compile pass 且容器已启动 healthy；server_runtime 之后 |
| 超时 | `--selftest-timeout`，默认 180 秒（bot 冒烟上限） |

## 流程

```mermaid
flowchart TD
    A[protocol-bot 冒烟真实对局] --> B[从当轮源码推导阶段关键词]
    B --> C[对局日志逐阶段断言]
    C --> D[输出覆盖表与遗留项]
```

1. **冒烟**：`docker compose --env-file <local_dev>/.env -p <stack> --profile smoke up --abort-on-container-exit --exit-code-from protocol-bot`
   - 超时先 `docker compose stop protocol-bot`，记 `bot_ok=false` 后继续
2. **推导关键词**：读当轮 `common_game_context.cpp` / `series_<series>.cpp` / `logic-host/src/host_table.cpp` / `series_<series>.cpp`
   现推各阶段日志字面量与 cmd 编号
3. **断言**：读 `runtime/gates/server/verify/` 最新 `docker-logs-*.log`，逐阶段判 hit + evidence
4. **覆盖表**：每阶段给 `{phase, keywords[], hit, evidence}`

## 关键词口径（决策 4）

- **唯一依据是当轮代码**；时序文档（如 `references/progress/42272血战麻将完整时序分析.md`）只作阶段结构参考
- 禁止抄文档或历史清单里的关键词
- 日志为空 / 过旧时先重跑 `collect_docker_logs.py --since 30m` 再断言

## 判定（决策 3）

| 情形 | status | 计入 full gate |
|---|---|---|
| `bot_ok=true` 且必经阶段（开局 / 发牌 / 行牌 / 结算）hit 全中 | pass | 是 |
| 冒烟失败或必经阶段有缺失 | fail | 是（phase 落 `verify_failed`） |
| 流程性未达（如三房才定缺、bot 提前结束未触发胡牌） | fail | 是，但必须在 problems 里与代码缺陷区分 |

> selftest 不是 Hard Block：不额外停止后续步骤，但结果参与 full gate 判定。

## 产物

| 产物 | 路径 |
|---|---|
| 自测结果 | `runtime/gates/server/verify/server-selftest-result.json` |

结构：`{type:"server_selftest", lane, status, bot_ok, coverage, phases[{phase,keywords,hit,evidence}], problems[], started_at, finished_at}`。

## 禁止项

- 只验证：不改代码、不改配置、不动其它 stack 容器
- 冒烟超时必须先停 protocol-bot，禁止悬挂容器
- 无 evidence 不得判 hit=true
