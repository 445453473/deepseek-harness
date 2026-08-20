# Agent Note: Persistent Bash keeps the PTY backend PS1

Status: implemented

English | [中文](2026-08-18-persistent-bash-keeps-backend-ps1.zh.md)

## Problem

`@deepseek-ai/dsh-tool-bash-persistent` created each owner shell, then sent `stty -echo; PS1=...` with a private printable prompt. `@deepseek-ai/dsh-terminal-bash` already owned readiness: an OSC `133;D` marker is ready only when the printable tail after that marker exactly equals its controlled `PS1` (`dsh> `). After the tool rebound `PS1`, the marker still arrived and the tail did not match, so every later send missed the prompt path. On providers that cannot prove a foreground stdin wait — macOS, Windows, and E2B — the send then waited `idleSilenceMs` plus `handoffGraceMs` (3500 ms by default) and settled as `inferred_idle`. Linux can still settle through the 150 ms stdin-wait probe, so the same mismatch was easy to miss there.

## Decision

The persistent Bash tool disables echo and leaves `PS1` to the mounted PTY backend. It strips that backend's printable prompt (`dsh> ` for the local bash backend) from model-facing results and still uses private start/end markers as the command-completion authority. The local bash backend keeps `dsh> ` as the controlled prompt so generic terminal consumers keep a short visible PS1.

## Alternatives considered

**Change the backend controlled prompt to the tool's private token.** That would restore the fast path for persistent Bash, but every generic `terminal_*` consumer would print the internal token, and the PTY backend would be coupled to one Consumer.

**Keep a private `PS1` and teach the backend to accept any tail after its OSC marker.** That would treat an inherited child prompt as shell readiness and undo the anti-spoofing rule that rejects `child> ` after an inherited marker.

**Export one shared prompt constant and have the tool rebind `PS1` to it.** Rebinding is unnecessary once the values match, and a runtime import would make the Consumer depend on one Provider package.

## Consequences

Persistent Bash on backends without stdin-wait proof can settle through prompt readiness instead of the 3.5 s silence fallback. Command output that ends with `dsh> ` is stripped with the prompt. A future non-bash PTY backend must emit the same printable prompt or accept that the tool cannot strip or detect its prompt fallback.

## Related

- [Persistent PTY sessions](../feature/2026-07-16-persistent-pty-sessions.md) — owns the backend's exact-prompt readiness rule and the silence/`handoffGraceMs` fallback.
- [Persistent Bash and string-replacement editor tools](../feature/2026-07-29-persistent-bash-str-replace-editor.md) — owns the model-facing `bash(command)` tool and its private completion markers.
