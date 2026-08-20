# Agent Note: Session Deletion

Status: implemented

英文 | [English](2026-08-14-session-deletion.md)

## Problem

Web 侧边栏可以归档会话（隐藏行、保留日志），但无法销毁用户不再需要的历史。归档和删除曾经挤在同一条仅视觉菜单里，随后只上线了归档。用户要求删除时，日志、workspace 记账席位和列表行仍然在，最多只能被藏起来。

删除还必须说清：运行中的回合怎么办、`origin: 'subagent'` 后代怎么办、Fork 对等会话怎么办、当前选中项怎么办、另一个标签页怎么收敛——这些归档都回答不了。

## Decision

归档和删除并存。归档仍然只隐藏。删除在确认框之后永久移除会话日志和 workspace 记账席位。

`session.delete({ sessionId })` 返回 `{ deleted: true, deletedSessionIds }`。未知 id 为 `session-not-found`。Host 先确认 id 存在，收集 `origin: 'subagent'` 后代（Fork 对等会话不是后代），打断并 dispose 活动 Activation，再按叶子优先调用 `SessionPersistence.delete` 和 `WorkspaceRegistry.forgetSession`。缺失的已存储 id 幂等；仍处于 live 的 id 在 dispose 完成前会被拒绝。创建、Fork 和冷恢复（`agentFor` / `onPublished`）都把 `AgentHandle` 留在同一张表里；`ctx.agents.get` 拆不掉该身份。

Host 为每个被移除的 id 发布 `host/session-deleted`。该帧不能复用 `host/session-removed`：后者表示 Activation 卸下、持久化子代理行仍以 idle 留在历史中；前者表示日志已不在，每一种 origin（包括子代理）都必须离开列表。

客户端对一元回声和 deleted 帧用同一套处理：丢掉行、丢掉 jobs/projections/addresses，若当前选中项也在已删集合里则清空选中。删除当前会话（或包含它的父会话）后，走现有的「新会话」流程，挂在原 Workspace。Host 不代建这个空白会话。

运行中的会话可以删；确认框写明会打断进行中的工作。空白「新会话」行仍然没有菜单。本次不为已归档会话提供删除入口（没有归档列表）。没有回收站、没有批量删除、也不级联 Fork。

## Alternatives considered

**复用 `host/session-removed` 表示删除。** 不予采纳，因为卸下的子代理 Activation 已经用该帧表示「idle，历史还在」。复用会按 origin 错误地隐藏或保留行。

**由 Host 代建替换用的空白会话。** 不予采纳，因为「新会话」已经属于客户端（`startSession` / `connectWorkspace` 的复用或创建）。Host 必须猜测 Workspace，并与客户端自己的空白复用竞态。

**级联删除 Fork 子会话。** 不予采纳，因为 Fork 是拥有独立日志的对等会话。只有 `origin: 'subagent'` 后代属于父会话的 continuation 树。

**只做删除、去掉归档。** 不予采纳，因为在不销毁日志的前提下隐藏会话仍然有用，而且已经上线。

## Consequences

用户可以从侧边栏销毁一份会话日志。代价是没有撤销路径，被删 id 也无法再取消归档。并发标签页靠 deleted 帧收敛；删除失败时确认框保持打开。Workspace 注册删除的语义不变：它仍然不碰会话日志。

网关插件不 inject `sessionPersistence`。删除路径用 `ctx.get('sessionPersistence')` 查找，与 list/history/export 一致。在生产 fiber 上读 `ctx.sessionPersistence` 会抛错。
