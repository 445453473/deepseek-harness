<!--
@xc.asset id: tpl-tk-pub-01-client
@layer: tpl
@stage: tk
@profile: game-mahjong
@purpose: tpl-tk-pub-01-client
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# {module} 客户端任务清单（lane=client）

> 产出：`task_client.md`。供 `6-code-implement --lane client` 消费。
> 主行格式：`- [ ] T001 P0 … \`path\``；路径相对客户端 `code_root`。
> **禁止**：depends `@server`；改服务端源码 / `.proto`；联调 `I*`（写 `integration.md`）。
> 细则：`rules/client/tpl-tk-rule-03-client-constraints.md` + `rules/tpl-tk-rule-02-weak-model-split.md`（双端共用）。

## 阶段 0：协议消费 / 消息绑定

- [ ] T001 P0 绑定 hld 协议消息与 XYID 分发 `{path}`
  完成标准: 骨架 lml + 玩法增量消息可解码到客户端 handler；字段名与 hld 一致
  约束: 不改服务端 proto 源文件

## 阶段 1：数据模型 / Store

- [ ] T010 P0 落地对局 Store/模型 `{path}`
  depends: T001
  完成标准: 座位/手牌/权限等状态可按通知更新；Reset 语义明确

## 阶段 2：主界面

- [ ] T020 P0 主界面打开与基础展示 `{path}`
  depends: T010
  完成标准: 按 design 打开主界面；展示基础对局信息

## 阶段 3：行牌交互

- [ ] T030 P0 出牌/操作按钮主路径 `{path}`
  depends: T020
  覆盖: OP-001
  完成标准: 权限高亮与操作请求发出；回包刷新手牌

## 阶段 4：结算 / 弹层

- [ ] T040 P0 胡牌/结算弹层 `{path}`
  depends: T030
  完成标准: 按结算通知展示得失分；关闭后状态一致

## 阶段 5：重连表现

- [ ] T050 P0 重连场景恢复 `{path}`
  depends: T010
  完成标准: 按 Relink 类通知恢复桌面；与 hld 阶段一致

## 阶段 6：客户端收尾

- [ ] T060 P0 客户端冒烟主路径 `{path}`
  完成标准: 进桌→行牌操作→结算展示无阻塞；无跨端联调断言（联调见 I*）

---

## 统计

| 优先级 | 数量 |
| --- | --- |
| P0 | {n} |
| P1 | {n} |
| P2 | {n} |
| **合计** | **必须等于上方可解析任务行数** |

## 自检

- [ ] 路径均在客户端 code_root
- [ ] 无 `@server` depends；无服务端源码路径
- [ ] 统计合计 = 实际任务行数
- [ ] `check_task_md.py --lane client` 退出码 0
