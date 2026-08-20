# Agent Note: PTY cancel escalation closes the session

Status: implemented

English | [中文](2026-08-19-pty-cancel-escalation-closes-session.zh.md)

## Problem

Send cancellation on `@deepseek-ai/dsh-terminal-bash` is cooperative: aborting the send's `AbortSignal` marks the operation canceled and asks the subprocess terminal handle to deliver a real `SIGINT` to the current foreground process group, then waits for that send to settle ([cooperative tool cancellation](../architecture/2026-07-19-cooperative-tool-cancellation.md), [explicit turn cancellation](../architecture/2026-07-16-explicit-turn-cancellation.md)).
A provider write or foreground signal that never settles retains the send slot; SIGKILL of the shell process group is refused and must go through `terminate()`.
Web Stop is `session.cancel()`, which aborts that signal and then waits on `whenIdle()`.
When the PTY send never settles, the turn never reaches `turn/end`, Stop appears to do nothing, and `session.delete` shares the same wait.

## Decision

On abort of an in-flight `LocalPtySession` send, the existing SIGINT path still runs, and the session arms a timer from the abort instant (`cancelEscalateMs`, default `2000`, a positive safe integer on the `terminal-bash` Config, validated like `timeoutMs` / `disposeGraceMs`).
If the send settles before the timer fires, the timer is cleared and the session is not closed: cooperative interrupt won.
If the send is still active when the timer fires, `close(reason)` runs (idempotent via `closePromise`), sets `closing`, stops readiness polling, awaits `terminal.terminate()` (SIGTERM then SIGKILL after `disposeGraceMs`), and settles the active send as `session_exit` only after that tree exit.
The agent loop still awaits the tool Promise; idle is reported only after the process tree is gone and the tool has returned.
The loop and tool registry do not race or abandon that Promise ([defensive patterns: dispose must reach quiescence](../../../../docs/defensive-patterns.md#dispose-must-reach-quiescence-not-just-request-it)).
Web Stop, RPC, and composer copy are unchanged.
A send with no `signal` does not arm escalation.
The timer is independent of `interruptOnce`, so a hung `signalForeground` or provider write still escalates.
Same-process work that owns no OS process remains out of scope.

Persistent bash still `reset()`s after an aborted or exited command; `closePromise` makes a second close a join.

## Alternatives considered

**Escalate only inside `@deepseek-ai/dsh-tool-bash-persistent`.** Rejected: the hang is the backend send slot; generic `terminal_*` consumers would keep the same stuck send, and the consumer would duplicate `close` / `terminate` policy the session already owns.

**Force-fail the tool or turn Promise in `agent-loop` after a grace period.** Rejected: that reports idle while the PTY tree may still run, which is the trade-off explicit turn cancellation and cooperative tool cancellation already refused, and which this change's product constraint forbids ("do not pretend idle").

**Second Stop click or a Web-only "force stop" control.** Rejected: the first Stop already expressed the user's intent; a second gesture and a UI rebuild are unnecessary once the PTY owner escalates on that same abort.

**SIGKILL the shell from `signalForeground`.** Rejected: the subprocess terminal handle already refuses SIGKILL of the shell process group and requires session `terminate()` so cleanup stays tree-scoped and awaited.

## Consequences

A stuck PTY send after Stop unblocks within `cancelEscalateMs` plus terminate grace, and `whenIdle()` is truthful.
A cooperative SIGINT slower than the default 2 s loses the PTY; the next persistent-bash command opens a new shell.
`terminate()` that never settles still hangs close, as before; the loop does not abandon that Promise.
The [web turn-status](../feature/2026-08-18-web-turn-status-running-tool.md) visibility decision stands; restart is no longer the only escape for a stuck PTY send.

## Testing

`packages/terminal/terminal-bash/tests/session.spec.ts` covers SIGINT settling inside the grace without `terminate()`, abort with a hung `signalForeground` calling `terminate()` after `cancelEscalateMs` and resolving `session_exit`, caller `close` sharing `closePromise`, and a signal-less `cancel()` not escalating.
The real SIGINT process test in `local.spec.ts` sets `cancelEscalateMs` to 30 s so cooperative interrupt still wins on a slow host.
