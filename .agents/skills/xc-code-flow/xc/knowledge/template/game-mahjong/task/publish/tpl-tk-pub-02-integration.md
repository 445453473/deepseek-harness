<!--
@xc.asset id: tpl-tk-pub-02-integration
@layer: tpl
@stage: tk
@profile: game-mahjong
@purpose: tpl-tk-pub-02-integration
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# {module} 跨端协调

## 1. 模块任务索引

| 端 | 任务文件 |
| --- | --- |
| 服务端 | [task_server.md](./task_server.md) |
| 客户端 | [task_client.md](./task_client.md) |
| 索引壳（兼容） | [task.md](./task.md) |

## 2. 推荐执行顺序

```mermaid
graph TD
  S[server_P0] --> I[integration_I]
  C[client_P0] --> I
```

> 写码：`6-code-implement --lane both` 可并行跑 server/client Agent；**I\*** 串行收口。

## 3. 跨端集成任务

- [ ] I001 P0 双端协议联调：lml 骨架 + 玩法增量 XYID 打通
  depends: T001@server, T001@client
  完成标准: 骨架行牌与增量消息双端可回包；禁止裸写「9 cmd 打通」
  约束: 不改已冻结 hld 字段名；proto 源仅 server 侧已落地

## 4. 依赖对齐结果

| 引用 | 目标是否存在 | 备注 |
| --- | --- | --- |
| T001@server | ✅/❌ | task_server.md |
| T001@client | ✅/❌ | task_client.md |

## 5. 共享契约约定

- proto / XYID：server lane 为唯一写者；client 只读生成物与 hld。
- 一端写码失败不自动回滚另一端；可单 lane `--rewrite` 重跑。

> 若本次仅单端 lane：本节写「联调延后（单端 lane）」，并保留本文件。
