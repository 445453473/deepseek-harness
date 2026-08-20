# m06 · 能力缝（Capability Seams）

**阶段 D。** 学会「新能力往哪挂」，避免一上来改 loop。

## 目标

任选一条能力（建议 `shell` 或 `skill` 或 `fs`），画出 Definition / Provider / Consumer，并对照 architecture 的扩展表说出「加 X 走哪条机制」。

## 知识点

### 1. 什么叫一条完整的缝

官方词：**capability seam**。一条可替换能力有三角色：

| 角色 | 干什么 | 典型 |
|---|---|---|
| Service Definition | 声明 `ctx.<key>` 接口 | `dsh-shell`、`dsh-fs`、`dsh-skill` |
| Service Provider | 实现接口 | local bash、local fs、skill-filesystem |
| Consumer | 使用接口；常见是给模型的工具 | `dsh-tool-bash`、`dsh-tool-fs`、`dsh-tool-skill` |

一个包可以兼任三角，但 **只做一角不算缝做完**。加能力 = 把三角一起设计。图：[`docs/capability-seams.md`](../docs/capability-seams.md)（生成图，当地图查）。

```mermaid
flowchart TB
  Def["Service Definition<br/>ctx.shell / ctx.fs / ctx.skills"]
  Prov["Service Provider<br/>local bash / local fs / skill-filesystem"]
  Cons["Consumer<br/>dsh-tool-bash / dsh-tool-fs / dsh-tool-skill"]
  Model["模型看到的工具名"]
  Def --> Prov
  Def --> Cons
  Cons --> Model
```

依赖方向：**扩展插件依赖 Definition，不依赖具体 Provider。** 这样换 local → 远程沙箱时，Bash / PTY / LSP 跟着走，不必分叉工具包。

### 2. 共享执行世界

`fs` 与 `subprocess` 的 Provider 应指向同一执行世界。把它们指到远程 sandbox，终端和 LSP 一起过去。这是 seam 存在的原因：换一处，消费链一起动。

### 3. 新行为挂哪（先查表再写代码）

摘自 architecture「Where new behavior goes」。改 loop 本身必须更新那张地图。

| 你想做 | 挂在 |
|---|---|
| 新模型厂商 | `ctx.llm` 适配器 |
| 新的模型可见能力 | `ctx.tools`（schema 进 prompt） |
| 同一会话不同能力集 | agent preset + `isolate` |
| 跑 shell | `ctx.shell` backend（本地的经 `ctx.subprocess`） |
| 持久终端 | `ctx.terminals` + `dsh-tool-terminal` |
| 给人点的命令（不经模型） | `ctx.commands` |
| 后台任务 | `ctx.jobs` + `job_*` |
| 文件访问/策略 | `ctx.fs` 或听 `fs/*` |
| 限制子进程 | `ctx.sandbox`，消费方 spawn 前包 argv |
| 拦截请求/工具/turn | `agent/*` 或 `tools/*`；停 turn 用 `agent/turn-stopping` |
| 额外模型上下文 | `agent.inject()`，进下一次被接纳的请求 |
| Web 聊天节点 | `ConversationNodeDefinition` + 渲染器 |
| 持久会话事实 | 扩 `SessionEventMap`，从日志渲染 |
| 只对一个 Agent 生效的注册 | 该 Agent 的 `agent.ctx` |

逐步操作：[`docs/cookbook/extension-cookbook.zh.md`](../docs/cookbook/extension-cookbook.zh.md)。

### 4. 仓库里的其它硬约定（读代码时会撞上）

这些不是 seam 定义的一部分，但是「加能力」时会一起生效：

- **显式优于隐式**：默认值是 `resolve(request): Spec`，不要在 `run()` 里藏 `?? default`（模板是 `dsh-shell`）。

```ts
// packages/shell/shell/src/index.ts
abstract resolve(request: ShellExecRequest): ShellExecSpec
abstract run(spec: ShellExecSpec): Promise<ShellRunResult>
abstract start(spec: ShellExecSpec): ShellProcess
```

消费方先 `ctx.shell.resolve(request)` 得到完整 spec，再 `run`/`start`。默认值、超时上限、沙箱策略都在 `resolve` 里显式落地，`run` 不再猜。
- **没有硬编码可调参**：部署会变的数必须是经校验的 `Config` 字段，cordis.yml 能改。协议常量、安全不变量除外。
- **跨包 id 用 branded string**（`dsh-brand`）。
- **信任同进程 TypeScript 边界**；校验放在解析/配置/队列/模型 JSON/落盘/worker/进程/线缆这些面上。

### 5. 建议精读的一条缝（三选一）

| 缝 | 为什么适合学 | 入口 |
|---|---|---|
| skill | 你已经在用 `xc-code-flow` | `packages/skill/` + [m07](m07-skill-vs-plugin.md) |
| shell | Definition / local / tool 分包装得干净 | `packages/shell/` |
| fs | 策略事件多，能看到 `fs/*` | `packages/fs/` + `docs/subsystems/filesystem.zh.md` |

读的时候只开：group README → Definition 包 README → 一个 Provider → 一个 Consumer。不要同时开三条缝。

选完这一条缝之后，[m10](m10-advanced-capabilities.md) 会把 compaction / subagent / workflow / 审批 / 沙箱这五条更复杂的缝也过一遍——同样的三角色分析法，只是词汇更专。

## 必读

- [`docs/architecture.zh.md`](../docs/architecture.zh.md) Capability seams + 扩展表
- [`docs/capability-seams.md`](../docs/capability-seams.md) 当图查你选的那条
- [`docs/cookbook/adding-a-tool.zh.md`](../docs/cookbook/adding-a-tool.zh.md) **或** [`adding-an-llm-adapter.zh.md`](../docs/cookbook/adding-an-llm-adapter.zh.md)（只选一篇走完）
- 所选缝的 package README

## 动手

1. 在纸上画你选的缝：三个包名、`ctx` key、模型是否看见工具名。
2. 在 `--dump-config` 里找到这三行（或兼任时的一行）。
3. 走完一篇 cookbook 的「验证步骤」到能复述，不必真的往仓库加功能（除非你有独立分支计划）。

## 自检

- [ ] 能解释「只写一个 tool Consumer、没有 Definition」为什么不算完成一条缝。
- [ ] 能不看文档说出至少 6 格扩展表。
- [ ] 能指出 `dsh-agent-loop` 为什么不应被 UI 直接依赖。
