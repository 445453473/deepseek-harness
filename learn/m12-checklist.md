# m12 · 动手验收清单

**阶段 F。** 勾完再决定下一刀读哪个官方页。不要为了勾而勾：说不出来就回到对应 `m0x`。

```mermaid
flowchart LR
  A["A 上手<br/>m00–m02"] --> B["B 组合<br/>m03–m04"]
  B --> C["C 循环<br/>m05"]
  C --> D["D 能力<br/>m06 + m10"]
  D --> E["E 外围<br/>m07–m09 + m11"]
  E --> F["F 验收"]
```

## A 上手（m00–m02）

- [ ] 用三句话说明：Harness 是运行时；一切皆 Cordis 插件；Skill 是另一层。
- [ ] `pnpm run typecheck` 通过。
- [ ] `pnpm dsh web` 能聊一轮（workspace = 本仓库根）。
- [ ] 能指出本机 Home 路径，以及 key 在 file 层还是环境变量。
- [ ] 能说明 `tsc` 与 `tsdown`、何时必须 `pnpm run build`。

## B 组合（m03–m04）

- [ ] 默写 Cordis 五观念 + waterfall 必须 `next()`。
- [ ] 默写叠层：bundle 序 → profile patch → home → `--patch`。
- [ ] 一份 `--dump-config` 上标出：`dsh-base` 行、`dsh-web-app` 行、至少一行用户社区插件。
- [ ] 能解释 `dsh plugin add` 不装 Skill。

## C 循环（m05）

- [ ] 区分 turn / step。
- [ ] 复述「模型可见 ⟺ 已入日志」。
- [ ] 在一场真实会话日志里标出 `user/message`、`tool/call`、`tool/result`。
- [ ] 列出 `tools/pre-execute` → `execute` → `post-execute`。
- [ ] 能说明为什么新的模型可见输入要加 session 事件。

## D 能力（m06、m10）

- [ ] 画出一条缝的三角色与 `ctx` key。
- [ ] 不看文档说出扩展表里至少 6 格。
- [ ] 读完一篇 cookbook（工具或 LLM 适配器）的验证步骤。
- [ ] 说清压缩为什么不在 `agent-loop` 定义词汇，以及它三条会话事件各干什么。
- [ ] 画出压力压缩顺序（计量 → 可选剪枝 → 选头部 → 摘要 → replace），并说出默认阈值 0.8 / 保留尾 0.16。
- [ ] 区分 one-shot 子 agent 和 continuable 子 agent，谁能被 `interrupt()`。
- [ ] 说明 workflow 引擎「替换」和 subagent Provider「注册表共存」的差别。
- [ ] 说出审批结果里唯一的放行值，以及沙箱 `partial`/`full` 强制执行的差别。

## E 外围（m07–m09、m11）

- [ ] `/xc-code-flow` 在本仓库 workspace 下可见。
- [ ] 能说明 `workspace.root` 与技能目录的分工。
- [ ] dump-config 里能找到 skill 三角色。
- [ ] 能指出 better-sidebar / vision-toolkit / dsh-tui 各是 Web 插件还是独立客户端。
- [ ] 能画出 Python SDK 不共享当前 `dsh web` 进程。
- [ ] 能说出五层测试各自证明什么，覆盖率闸门为什么不是「补测试」的信号。
- [ ] 能判断一次改动够不够格必须补 snapshot。
- [ ] 能背出至少 3 条防御性模式。
- [ ] 能说明什么时候一次改动必须带 Agent Note。

## 过关之后读什么（按兴趣选一条，不要并行）

| 你想去的方向 | 下一份官方页 |
|---|---|
| 自己加一个工具 | [`docs/cookbook/adding-a-tool.zh.md`](../docs/cookbook/adding-a-tool.zh.md) |
| 自己加一个包 | [`docs/cookbook/adding-a-package.zh.md`](../docs/cookbook/adding-a-package.zh.md) |
| 换 / 加模型 | [`docs/cookbook/adding-an-llm-adapter.zh.md`](../docs/cookbook/adding-an-llm-adapter.zh.md) |
| Web 聊天气泡 | [`docs/cookbook/adding-a-conversation-node.zh.md`](../docs/cookbook/adding-a-conversation-node.zh.md) |
| 会话持久化 | [`docs/subsystems/persistence.zh.md`](../docs/subsystems/persistence.zh.md) |
| 沙箱 | [`docs/subsystems/sandbox.zh.md`](../docs/subsystems/sandbox.zh.md) |
| 子 Agent | [`docs/subsystems/subagent.zh.md`](../docs/subsystems/subagent.zh.md) |
| 防御性并发/拆卸 | [`docs/defensive-patterns.zh.md`](../docs/defensive-patterns.zh.md) |
| 测试策略 | [`docs/testing.zh.md`](../docs/testing.zh.md) |
| 包总表 | [`packages/README.zh.md`](../packages/README.zh.md) |

查事件谁产谁消费：[`docs/event-producer-consumer.zh.md`](../docs/event-producer-consumer.zh.md)。查 config 字段：[`docs/config-catalog.zh.md`](../docs/config-catalog.zh.md)。查工具名：[`docs/tool-catalog.zh.md`](../docs/tool-catalog.zh.md)。

## 建议不要做的

- 通读 `packages/` 或把 `docs/subsystems/` 当小说。
- 把学习笔记补进官方 `docs/`（会触发中英配对和字数闸门）。
- 在没 dump-config、没看过一条 session 日志之前就改 `agent-loop`。
