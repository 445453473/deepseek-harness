# m05 · 核心循环：Session、Prompt、LLM、Tools、Loop

**阶段 C。** 原速览几乎没写。这是「深入理解框架」的主课。

## 目标

对着一场真实对话的 session 日志，指出每一段模型上下文从哪条事件投影出来，以及一次 tool 调用经过哪些瀑布。

## 知识点

### 1. 五根脊柱（先记 ctx key）

| 包 | `ctx` | 职责 |
|---|---|---|
| `core/session` | `ctx.sessions` | 只追加的 `SessionEvent` 日志 + 内存 store |
| `core/system-prompt` | `ctx.systemPrompt` | 拼 prompt section 与 tool schema |
| `core/tools` | `ctx.tools` | 带作用域的工具表 + 受保护的执行管线 |
| `llm/llm` | `ctx.llm` | 消息/流式词汇 + 适配器缝 |
| `core/agent` + `core/agent-loop` | `ctx.agents` / `ctx.agentLoop` | Agent 接口与默认驱动 |

UI、hook、工具插件依赖 **`dsh-agent`（`ctx.agents`）**，不要依赖具体的 `dsh-agent-loop`。Loop 可换。

`core/scope` 提供按 Agent 限定注册的原语，本身没有 `ctx` key。

### 2. 模型可见 ⟺ 已入日志

这是本仓库最硬的产品不变式。

- 任何进入模型请求的内容，必须能从 session 日志重建。
- 新的模型可见输入 ⇒ 新的 session 事件（扩 `SessionEventMap`），再从日志渲染。
- `deriveMessages()` 从日志投影历史；`assistant/chunk` 保留回放和 UI 保真。

fork / resume / transcript / telemetry / 持久化都从这条流派生。见 [`docs/subsystems/session.zh.md`](../docs/subsystems/session.zh.md)。

### 3. Turn 与 Step

- **step** = 一次模型请求 + 它发起的工具调用。
- **turn** = 零个或多个 step：在认领第一段输入前打开，在不再欠下一次请求时关闭。

简化序（完整图在 [`docs/agent-lifecycle.zh.md`](../docs/agent-lifecycle.zh.md)）：

```text
turn/start
  认领 next-step 输入 + 一条排队消息
  组装 prompt sections + tool schemas
  -> agent/pre-step          拒绝 | enter(messages)
     拒绝或第一次 enter 被改空 -> 关掉 turn，不产生 step
     step/start
     把 enter 的消息追加为 user/message
     从日志派生模型历史
     agent/request -> llm/stream -> assistant/chunk* -> assistant/message
     tool/call* -> tools/pre-execute -> tools/execute -> tools/post-execute -> tool/result*
     step/end
     工具还欠一次请求，或又来了 next-step 输入 -> 下一 step
  -> agent/turn-stopping
turn/end
```

`turn/*`、`step/*`、`user/message`、`assistant/*`、`tool/*` 是**持久 session 事件**。`agent/pre-step`、`agent/request`、`llm/stream`、三条 `tools/*` 是 **waterfall**（必须 `next()`）。`agent/turn-stopping` 是 serial，无 `next()`。

词汇在 `SessionEventMap` 上声明合并；新的模型可见输入必须加成员，否则读日志的构建会拒收：

```ts
// packages/core/session/src/types.ts
export interface SessionEventMap {
  'turn/start': { turn: number }
  'turn/end': { turn: number; reason: TurnEndReason }
  'step/start': { turn: number; step: number }
  'step/end': { turn: number; step: number }
  'user/message': UserMessage
  'assistant/chunk': { turn: number; step: number; chunk: StreamChunk }
  'assistant/message': { turn: number; step: number; message: AssistantMessage; usage?: TokenUsage }
  'tool/call': { turn: number; step: number; callId: CallId; name: string; arguments: string }
  'tool/result': { turn: number; step: number; callId: CallId; /* … */ }
}
```

输入只有一个 inbox。有的消息立刻叫醒 loop；注入的上下文会等下一条「会叫醒」的消息。

### 4. `agent/pre-step` 决定模型看见什么

监听器可以改写已认领的消息，或直接拒绝。拒绝或第一次认领被改空：仍然会关掉一个**持久 turn**，只是没花 step，日志留下这次尝试。

每个 step 读到的是**当时**各插件登记的 section 和 schema，不是一份写死的系统提示词文件。

### 5. 工具管线

模型产出 tool call 之后：

1. 登记在 `ctx.tools` 的定义（含 schema，已进 prompt）
2. `tools/pre-execute`：策略、审批、改写
3. `tools/execute`：真正执行
4. `tools/post-execute`：截断、spill、计量
5. 结果作为 `tool/result` 入日志，再投影回下一轮模型历史

细节：[`docs/tool-execution-pipeline.zh.md`](../docs/tool-execution-pipeline.zh.md)、[`docs/subsystems/tools.zh.md`](../docs/subsystems/tools.zh.md)。

三条瀑布的签名（`@mode waterfall`，必须 `next()`）：

```ts
// packages/core/tools/src/index.ts
interface Events {
  'tools/pre-execute'(exec: ToolExecution, next: () => Promise<PreToolDecision>): Promise<PreToolDecision>
  'tools/execute'(exec: ToolDispatchExecution, next: () => Promise<ToolExecutionResult>): Promise<ToolExecutionResult>
  'tools/post-execute'(
    exec: ToolExecution,
    result: Readonly<ToolExecutionResult>,
    next: () => Promise<PostToolDecision>,
  ): Promise<PostToolDecision>
}
```

```mermaid
sequenceDiagram
  participant M as 模型
  participant L as session 日志
  participant P as tools/pre-execute
  participant E as tools/execute
  participant O as tools/post-execute
  M->>L: tool/call
  L->>P: 策略 / 审批 / 改写
  P->>E: next() 才到真正执行
  E->>O: 截断 / spill / 计量
  O->>L: tool/result
  L->>M: 下一 step 的历史
```

工具的 UI 意图（`generic` / `terminal` / `diff`、`locations`）是设计的一部分，展示函数必须是 `args` 的纯函数。见 cookbook。

### 6. 你还不需要一次吃完的

先知道存在，阶段 D 用 [m10](m10-advanced-capabilities.md) 系统过一遍：

- compaction（上下文压缩：pre-step 压力 / overflow 恢复 / `/compact`；算法在 [m10 §1](m10-advanced-capabilities.md)）
- subagent / jobs / workflow
- permission / approval / ask-user
- session persistence（JSONL / SQLite）与 projection
- token meter

## 必读（按序，不要并行开）

1. [`docs/architecture.zh.md`](../docs/architecture.zh.md) Turn flow + Session log
2. [`docs/agent-lifecycle.zh.md`](../docs/agent-lifecycle.zh.md) 时序图
3. [`docs/tool-execution-pipeline.zh.md`](../docs/tool-execution-pipeline.zh.md)
4. [`docs/subsystems/core.zh.md`](../docs/subsystems/core.zh.md) Agent handle / 取消与错误
5. [`docs/subsystems/session.zh.md`](../docs/subsystems/session.zh.md) 事件与投影（查表，不必一次背完）

## 动手

1. Web 里开新会话，做一件会调工具的小事（例如「列出当前目录前 20 个文件」）。
2. 在 `$DSH_HOME/sessions/`（或本机 `.dshhome/sessions`）找到该 session 日志。
3. 按时间标出：`turn/start`、`user/message`、`assistant/message`、`tool/call`、`tool/result`、`turn/end`。
4. 对照 `deriveMessages` 的直觉：删掉某条 `tool/result` 会发生什么（不要真删生产日志；想清楚即可）。

## 自检

- [ ] 能区分 turn 和 step。
- [ ] 能说出「模型可见 ⟺ 已入日志」以及它对加功能的含义。
- [ ] 能列出一次 tool 调用经过的三个 `tools/*` 瀑布。
- [ ] 能解释为什么改 loop 必须同步改 `architecture.md`。
