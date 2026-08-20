# Agent Note: PTY 取消升级后关闭会话

Status: implemented

[English](2026-08-19-pty-cancel-escalation-closes-session.md) | 中文

## Problem

`@deepseek-ai/dsh-terminal-bash` 上的发送取消是协作式的：abort 该次发送的 `AbortSignal` 会把操作标为已取消，并让子进程终端句柄向当前前台进程组投递真正的 `SIGINT`，然后等待这次发送结束（[协作式工具取消](../architecture/2026-07-19-cooperative-tool-cancellation.md)、[显式轮次取消](../architecture/2026-07-16-explicit-turn-cancellation.md)）。
若提供方 write 或前台信号一直不结束，发送槽位会一直占着；对 shell 进程组做 SIGKILL 会被拒绝，必须走 `terminate()`。
网页 Stop 就是 `session.cancel()`，它 abort 该 signal，再等待 `whenIdle()`。
PTY 发送永不结束时，轮次到不了 `turn/end`，Stop 看起来没有作用，`session.delete` 走同一条等待。

## Decision

对正在进行的 `LocalPtySession` 发送，abort 时仍走现有 SIGINT 路径，并从 abort 当下启动定时器（`cancelEscalateMs`，默认 `2000`，`terminal-bash` Config 上的正安全整数，校验方式与 `timeoutMs` / `disposeGraceMs` 相同）。
若发送在定时器触发前结束，清掉定时器且不 close：协作中断已经成功。
若定时器触发时发送仍处于 active，调用 `close(reason)`（经 `closePromise` 可重入），置 `closing`，停止就绪轮询，等待 `terminal.terminate()`（SIGTERM，经过 `disposeGraceMs` 后再 SIGKILL），并且只在进程树退出后把这次发送结算为 `session_exit`。
agent loop 继续等待工具 Promise；只有进程树消失且工具返回之后才报告空闲。
loop 和工具 registry 不会对该 Promise 做 race 或放弃（[防御模式：dispose 必须达到停稳，而不能只发出请求](../../../../docs/defensive-patterns.md#dispose-must-reach-quiescence-not-just-request-it)）。
网页 Stop、RPC 和输入框文案不变。
没有 `signal` 的发送不启动升级。
定时器与 `interruptOnce` 独立，因此 `signalForeground` 或提供方 write 卡住时仍能升级。
没有操作系统进程可杀的同进程工作仍不在范围内。

persistent bash 在命令 aborted 或 exited 后仍会 `reset()`；`closePromise` 让第二次 close 变成 join。

## Alternatives considered

**只在 `@deepseek-ai/dsh-tool-bash-persistent` 里升级。** 不采用：卡住的是后端发送槽；通用 `terminal_*` Consumer 会继续卡在同一次发送上，而且 Consumer 会重复实现会话已经拥有的 `close` / `terminate` 策略。

**在 `agent-loop` 里宽限过后强制让工具或轮次 Promise 失败。** 不采用：那会在 PTY 进程树可能仍在跑时报告空闲，正是显式轮次取消和协作式工具取消已经拒绝的取舍，也违反本次产品约束（「不能假装空闲」）。

**第二次点 Stop，或只在网页加「强制停止」。** 不采用：第一次 Stop 已经表达了用户意图；PTY 所有者在同一次 abort 上升级之后，不需要第二次手势，也不需要为这个行为重建网页。

**从 `signalForeground` 对 shell 发 SIGKILL。** 不采用：子进程终端句柄已经拒绝 SIGKILL shell 进程组，要求走会话 `terminate()`，以便清理保持整棵树范围并被等待。

## Consequences

Stop 之后卡住的 PTY 发送会在 `cancelEscalateMs` 加上 terminate 宽限内解开，且 `whenIdle()` 是如实的。
慢于默认 2 秒的协作式 SIGINT 会丢掉这只 PTY；下次 persistent-bash 命令会开新 shell。
`terminate()` 自己永不结束时，close 仍会像以前一样挂起；loop 不会放弃该 Promise。
[网页 turn-status](../feature/2026-08-18-web-turn-status-running-tool.md) 的可见性决策保留；卡住的 PTY 发送不再只能靠重启脱身。

## Testing

`packages/terminal/terminal-bash/tests/session.spec.ts` 覆盖：SIGINT 在宽限内结束发送且不调用 `terminate()`；abort 后 `signalForeground` 卡住时在 `cancelEscalateMs` 之后调用 `terminate()` 并以 `session_exit` 解决；调用方 `close` 共用 `closePromise`；没有 signal 的 `cancel()` 不升级。
`local.spec.ts` 里的真进程 SIGINT 测例把 `cancelEscalateMs` 设为 30 秒，让慢主机上协作中断仍然能赢。
