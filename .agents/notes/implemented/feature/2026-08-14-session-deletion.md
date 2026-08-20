# Agent Note: Session Deletion

Status: implemented

English | [中文](2026-08-14-session-deletion.zh.md)

## Problem

The Web sidebar could archive a session (hide the row, keep the log) but had no way to destroy a history the user no longer wanted. Archive and delete were previously collapsed into one visual-only menu row, then archive shipped alone. Users who asked to delete a session still had a durable log, a workspace accounting slot, and a list row that could only be hidden.

Deletion also has to name what happens to a running turn, to `origin: 'subagent'` descendants, to Fork peers, to the current selection, and to another tab watching the same Host — none of which archive answers.

## Decision

Archive and delete coexist. Archive still only hides. Delete permanently removes the session log and the workspace accounting slot, after a confirmation dialog.

`session.delete({ sessionId })` returns `{ deleted: true, deletedSessionIds }`. An unknown id is `session-not-found`. The Host confirms the id exists, collects `origin: 'subagent'` descendants (Fork peers are not descendants), interrupts and disposes live Activations, then calls `SessionPersistence.delete` leaf-first and `WorkspaceRegistry.forgetSession`. A missing stored id is idempotent; a still-live id is refused until dispose finishes. Create, fork, and cold resume (`agentFor` / `onPublished`) all retain the `AgentHandle` in the same map; `ctx.agents.get` cannot tear the identity down.

The Host publishes `host/session-deleted` for every removed id. That frame is not `host/session-removed`: removal means an Activation detached and a durable subagent row stays idle in history; deletion means the log is gone and every origin, including subagent, must leave the list.

The client applies the unary echo and the deleted frame the same way: drop the row, drop jobs/projections/addresses, and clear the selection when it was among the deleted ids. Deleting the current session (or a parent that includes it) then runs the existing New Session flow on the same Workspace. The Host does not mint that replacement.

A running session can be deleted; the confirmation states that in-progress work will be interrupted. Blank New Session rows still have no menu. Archived sessions have no delete entry in this change (there is no archive list). There is no trash, no batch delete, and no Fork cascade.

## Alternatives considered

**Reuse `host/session-removed` for deletion.** Rejected because a detached subagent Activation already uses that frame to mean "idle, history remains". Overloading it would hide or keep the wrong rows depending on origin.

**Have the Host create the replacement blank session.** Rejected because New Session already belongs to the client (`startSession` / `connectWorkspace` reuse-or-create). The Host would have to guess the Workspace and race the client's own blank reuse.

**Cascade Fork children.** Rejected because a Fork is a peer session with its own log. Only `origin: 'subagent'` descendants share the parent's continuation tree.

**Delete-only, drop archive.** Rejected because hiding a session without destroying its log remains a useful, non-destructive action and already shipped.

## Consequences

Users can destroy a session log from the sidebar. They give up an undo path and any later unarchive of a deleted id. Concurrent tabs converge on the deleted frame; a failed delete leaves the confirmation open. Workspace registration deletion is unchanged: it still does not touch session logs.

The gateway plugin does not inject `sessionPersistence`. Delete looks it up with `ctx.get('sessionPersistence')`, matching list/history/export. A `ctx.sessionPersistence` property read throws on the production fiber.
