# Agent Note: Load tool results whose stored call id is empty

Status: implemented

English | [中文](2026-08-14-load-empty-tool-call-id.zh.md)

## Problem

A streaming writer that treated a present empty-string tool-call delta as a value persisted current-wrapper `tool/result` events with `source.kind: tool` and `callId: ""`. Session validation requires a non-empty tool `callId`, so `prepare` refused the entire log as `SessionPersistenceCorruptionError` even when every other event was valid. The streaming overwrite is fixed at the translator and assembler; logs already written still fail to open.

## Decision

`PersistenceCoordinator` imports that one current-wrapper case after the other same-version conversions and before `adoptSessionEvent`. When `source.kind` is `tool` and `callId` is missing or empty, the importer sets `callId` to the result block's non-empty `toolCallId`, or to `legacy-call:<session-id>:<event-seq>` when the block id is also empty, and writes the same id onto the result block. A non-tool source, a mismatched pair of non-empty ids, or any other malformed current wrapper is left for validation to reject.

The same conversion runs for `load`, `inspect`, `readFrom`, ownerless-state claims, and HMR prefix adoption. Storage stays append-only: the stored empty id is not rewritten.

## Alternatives considered

**Delete or refuse the log.** That is the default for unrelated committed corruption, but it strands first-party sessions whose only defect is a known empty-string overwrite on an otherwise intact tool result.

**Accept empty `callId` in `assertMessageEventShape`.** That would let live append persist the same defect and would break tool-result correlation for every consumer of the current invariant.

**Rewrite the stored event in place.** That would canonicalize the artifact but violate the append-only storage contract for a read-only import.

## Consequences

Cold inspect and load of a session that contains only this empty-call-id defect succeed. The minted id is stable across inspect, load, and `readFrom`. Other current-wrapper corruption still fails validation. The shared coordinator contract covers the in-memory reference backend; JSONL and SQLite run the same suite.

## Related

- [Load sessions persisted before message identity](2026-07-28-load-pre-identity-session-messages.md) — owns the general same-version message import; this note is the empty-`callId` exception to its "do not repair current-looking wrappers" rule.
- [Session log versioning](../architecture/2026-08-10-session-log-version-mechanism.md) — owns when a format bump is required; this import does not bump `SESSION_FORMAT_VERSION`.
