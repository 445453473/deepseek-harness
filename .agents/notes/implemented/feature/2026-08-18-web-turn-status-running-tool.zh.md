# Agent Note: Web 轮次状态行标注正在运行的工具

Status: implemented

[English](2026-08-18-web-turn-status-running-tool.md) | 中文

## Problem

正在运行的轮次的取消是协作式的：`session.cancel` 只是让一个 signal 进入 abort 状态，但如果某个工具调用或 LLM 流从不检查这个 signal，它就永远不会收敛，轮次也永远到不了 `turn/end`（参见[显式轮次取消](../architecture/2026-07-16-explicit-turn-cancellation.md)、[协作式工具取消](../architecture/2026-07-19-cooperative-tool-cancellation.md)）。此前，Web 的轮次状态行只显示字面文案 `Deep diving...`，15 秒后再附加一个计时器——无论轮次是在正常推进还是永久卡在某个不响应的工具上，显示都完全一样。用户看着一个卡住的轮次，无法判断到底是哪个工具卡住了，唯一的出路是重启整个 `dsh web` 进程，因为「删除会话」和「停止」走的是同一条协作式 `whenIdle()` 等待路径。

## Decision

`ChatView` 的 `TurnStatus` 读取会话已有的 `runningCalls` 快照字段（`ConversationSnapshot.runningCalls`，`ui-tool` 和 `ui-trajectory` 已经在用），只要还有调用在跑，就通过 `chat.turnStatus.tool` 这个 locale key，把这些调用去重后的原始工具名（按首次派发顺序）附加到轮次状态行上。标签展示的是原始 wire 工具名（`bash`、`web_search`……），这与 `approval.escalation` 里 `工具 {toolName} 请求越权执行` 已经在用的措辞完全一致，而不是 `ui-tool` 那套经过分类的行标题（`Bash`、`Search`……）：那套分类表（`tool-call-model.ts` 里的 `TOOL_VARIANTS`/`VARIANT_TITLES`）是另一个插件包的私有模块，客户端分层规则禁止跨插件读取内部实现——slot 系统和 `ctx` 服务是唯一被允许的跨插件通路，而这两者都不适合一个单行标签的场景。这个标签会在 `runningCalls` 清空的那一刻立即消失，不管是正常结算、真正收敛的协作式取消，还是永远不收敛的卡住调用（后一种情况下，标签——以及"运行中"状态——会一直留着，这正是想要的诊断信号）。

这项改动完全不改变任何地方的取消语义：`Agent.cancel()`、工具派发、Stop/Delete 的 RPC 都没有变化。它只是把一个本来就已经记录在案的事实（轮次当前在派发哪个工具）在唯一会保持沉默的地方（卡住的轮次）显示出来。

## Alternatives considered

**加一个整轮硬性 watchdog，超时后强制判定轮次失败。** 本次改动不采用：`agent-loop` 的 README 已经把"没有内建的整轮预算"记录为一项明确立场，而强制放弃仍在进行的工作正是[显式轮次取消](../architecture/2026-07-16-explicit-turn-cancellation.md)明确拒绝过的取舍（grace-period 后强制退出，会让一个无视 signal 的 disposer 伪装成已经收敛）。一个纯可见性的修复不需要承担这个风险，也不妨碍未来通过正规的 `agent/turn-stopping` 扩展点建一个真正的 watchdog。

**复用 `ui-tool` 的 `toolRowModel`/`classifyTool` 做一个更友好、本地化的标题。** 不采用：这些函数是 `ui-tool` 的 `src/client` 私有实现，不在其公开的 `/client` 导出面上；从 `ui-conversation` 导入它们，属于禁止的跨包读取另一个插件的内部实现。在 `ui-conversation` 里重新造一份分类表，会为同一个工具的展示名制造两个事实源——而这个标签唯一的作用是让用户认出卡住的是哪个集成点，不是呈现一张精致的卡片。

**展示每个正在运行调用的完整摘要（参数/命令），而不只是工具名。** 不采用，比诊断需要的信息更嘈杂：判断"卡住的是哪个工具"才是让用户决定继续等还是重启的关键；对于已经开始产出 chrome 的调用，完整参数细节本来就在 transcript 的工具行里点一下就能看到，而对于仍处于纯 args 阶段的运行中调用，多数 variant 下其摘要和工具名基本是重复信息。

## Consequences

用户在主会话轮次卡住时，现在能看到卡在哪个工具上，而不是一个无差别的"运行中"状态。AbortSignal 已 abort 但仍卡住的 PTY 发送会在 `cancelEscalateMs` 之后由终端后端关闭，并且只有进程树退出后才变为空闲（[PTY 取消升级后关闭会话](../bug-fix/2026-08-19-pty-cancel-escalation-closes-session.md)）。同进程里无视 signal 的工作仍然没有强制退出。当一个 step 并发派发多个工具调用时，标签可以显示多个名字；除了首次派发顺序之外不做任何排序或归因，因为底层的 `runningCalls` 列表本身不携带优先级信号。

## Testing

`chat-view.client.spec.tsx` 覆盖了：单个运行中工具在状态行 `textContent` 里报出自己的名字；多个并发调用按派发顺序去重折叠成各自不同的工具名；以及 `runningCalls` 清空后标签消失。
