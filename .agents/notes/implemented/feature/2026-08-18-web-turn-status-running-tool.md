# Agent Note: Web turn status names the running tool

Status: implemented

English | [中文](2026-08-18-web-turn-status-running-tool.zh.md)

## Problem

Cancellation of a running turn is cooperative: `session.cancel` aborts a signal, but a tool call or LLM stream that never observes it never settles, and the turn never reaches `turn/end` ([explicit turn cancellation](../architecture/2026-07-16-explicit-turn-cancellation.md), [cooperative tool cancellation](../architecture/2026-07-19-cooperative-tool-cancellation.md)). Until now the Web turn-status line showed only the literal `Deep diving...` plus, after 15 seconds, an elapsed clock — identical whether the turn was making ordinary progress or permanently stuck on an unresponsive tool. A user watching a hung turn had no way to tell which tool was stuck, and the only escape was restarting the whole `dsh web` process, because `session.delete` shares the same cooperative `whenIdle()` wait as Stop.

## Decision

`ChatView`'s `TurnStatus` reads the session's existing `runningCalls` snapshot field (`ConversationSnapshot.runningCalls`, already consumed by `ui-tool` and `ui-trajectory`) and, whenever any call is still in flight, appends the deduplicated wire tool names of those calls — in first-dispatch order — to the turn-status line via the `chat.turnStatus.tool` locale key. The label shows the raw wire name (`bash`, `web_search`, …), the same vocabulary already used verbatim in `approval.escalation`'s `工具 {toolName} 请求越权执行`, rather than `ui-tool`'s classified row title (`Bash`, `Search`, …): that classification table (`TOOL_VARIANTS`/`VARIANT_TITLES` in `tool-call-model.ts`) is a private module of a different plugin package, and the client layering rule forbids importing another plugin's internals — the slot system and `ctx` services are the only sanctioned cross-plugin routes, and neither fits a one-line label. The label clears the instant `runningCalls` empties, whether that is ordinary settlement, a cooperative cancel that actually converges, or a stuck call that never does (in which case the label — and the "running" state — simply persists, which is the intended diagnostic signal).

This does not change cancellation semantics anywhere: `Agent.cancel()`, tool dispatch, and the Stop/Delete RPCs are unchanged. It only makes an existing, already-logged fact (which tool the turn is dispatching) visible in the one place a stuck turn is otherwise silent.

## Alternatives considered

**Add a hard per-turn watchdog that force-fails a turn after a grace period.** Rejected for this change: `agent-loop`'s README already documents "no built-in turn budget" as a deliberate position, and forcing abandonment of in-flight work is the exact trade-off [explicit turn cancellation](../architecture/2026-07-16-explicit-turn-cancellation.md) rejected (a grace-period force-exit lets a signal-ignoring disposer masquerade as settled). A visibility-only fix needs none of that risk and does not foreclose a future watchdog built as a proper `agent/turn-stopping` extension.

**Reuse `ui-tool`'s `toolRowModel`/`classifyTool` for a friendlier, localized title.** Rejected: those functions are private to `ui-tool`'s `src/client` and not part of its public `/client` export surface; importing them from `ui-conversation` would be a forbidden cross-package reach into another plugin's internals. Duplicating the classification table inside `ui-conversation` would create two sources of truth for one tool's display name for a label whose only job is letting a user identify the stuck integration point, not present a polished card.

**Show each running call's full summary (args/command), not just the tool name.** Rejected as noisier than the diagnostic need: identifying *which tool* is stuck is what unblocks a user deciding whether to keep waiting or restart; the full argument detail is already one click away in the transcript's tool row for calls that have started producing chrome, and a still-args-only running call's summary is redundant with the tool name for most variants.

## Consequences

A user watching a hung main-session turn can now see which tool(s) it is stuck on instead of an undifferentiated "running" state. A stuck PTY send whose AbortSignal has aborted is closed by the terminal backend after `cancelEscalateMs` and becomes idle only after that process tree exits ([PTY cancel escalation](../bug-fix/2026-08-19-pty-cancel-escalation-closes-session.md)). Same-process work that ignores the signal still has no forced exit. The label can show more than one name when a step dispatches several tool calls concurrently; it never orders or attributes them beyond first-dispatch order, since the underlying `runningCalls` list carries no priority signal.

## Testing

`chat-view.client.spec.tsx` covers a single running tool naming itself in the status line's `textContent`, several concurrent calls collapsing to their distinct tool names in dispatch order, and the label disappearing once `runningCalls` empties.
