# Agent Note: 加载已存储 call id 为空的工具结果

Status: implemented

[English](2026-08-14-load-empty-tool-call-id.md) | 中文

## Problem

流式写入方若把后续空字符串 tool-call delta 当成有效值，会把当前包装的 `tool/result` 持久化为 `source.kind: tool` 且 `callId: ""`。会话校验要求工具 `callId` 非空，于是 `prepare` 将整份日志拒绝为 `SessionPersistenceCorruptionError`，即使其余事件均有效。翻译器与组装器上的空字符串覆盖已修复；已经写出的日志仍无法打开。

## Decision

`PersistenceCoordinator` 在其余同版本转换之后、`adoptSessionEvent` 之前导入这一种当前包装情形。当 `source.kind` 为 `tool` 且 `callId` 缺失或为空时，导入器用结果块上已有的非空 `toolCallId`，若块 id 也为空则使用 `legacy-call:<session-id>:<event-seq>`，并把同一 id 写回结果块。非 tool 来源、一对均非空但不一致的 id、以及其他畸形的当前包装，仍留给校验拒绝。

同一转换用于 `load`、`inspect`、`readFrom`、无所有者状态认领和 HMR 前缀接管。存储仍仅追加：已存储的空 id 不会被重写。

## Alternatives considered

**删除或拒绝该日志。** 这是无关已提交损坏的默认处理，但会困住第一方会话——其唯一缺陷是已知的空字符串覆盖，工具结果其余部分完好。

**在 `assertMessageEventShape` 中接受空 `callId`。** 这会让活动追加继续持久化同一缺陷，并破坏当前不变量下所有消费方的工具结果关联。

**就地重写已存储事件。** 这会使制品规范化，但为只读导入违反仅追加存储约定。

## Consequences

仅含这一空 call-id 缺陷的会话可以冷检查和加载。铸出的 id 在 inspect、load 与 `readFrom` 之间稳定。其他当前包装损坏仍会校验失败。共享协调器契约覆盖内存参考后端；JSONL 与 SQLite 运行同一套用例。

## Related

- [加载消息标识机制引入前持久化的会话](2026-07-28-load-pre-identity-session-messages.md) — 拥有一般的同版本消息导入；本笔记是其「不修复看起来像当前包装的记录」规则的空 `callId` 例外。
- [会话日志版本机制](../architecture/2026-08-10-session-log-version-mechanism.md) — 拥有何时必须提升格式版本；此次导入不提升 `SESSION_FORMAT_VERSION`。
