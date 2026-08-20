# Agent Note: 代码库导航 skill 只做路由，不复制文档

Status: implemented

[English](2026-08-18-codebase-navigation-skill-routes-not-duplicates.md) | 中文

## Problem

Agent 遇到陌生问题（「X 在哪」「X 是怎么工作的」）时,默认会做一次全仓库 grep 或整体探索,即便 [architecture.md](../../../../docs/architecture.md)、[docs/subsystems/](../../../../docs/subsystems/README.md)、各 package README、生成的目录以及 Agent Notes 已经按[层级分类](../../../../docs/AGENTS.md#the-tier-taxonomy-one-home-per-fact)把这条事实分配到唯一的家。对于知道从哪里入手的读者,现有文档树本可以避免的重复遍历,却仍在消耗时间和 token。

## Decision

[.agents/skills/dsh-codebase-navigation](../../../skills/dsh-codebase-navigation/SKILL.md) 只携带一张路由表：问题类型 → 拥有该事实的文档层级 → 兜底文档。它不陈述任何 package 事实、代码片段或「X 现在怎么实现」的摘要；每一行都链接到已经拥有该事实的层级。当表里的层级答不上问题时，该 skill 会把随后的源码搜索限定在文档已经点名的 package 或子系统内，而不是全仓库遍历。

这与[文档层级与预算的决策](2026-07-04-doc-tiers-and-budgets.md)是同一思路：其 `dsh-doc-standards` skill 只携带放置/审计工作流，`docs/AGENTS.md` 仍是标准本身的唯一真源。

## Alternatives considered

**做一个详细摘要各 package 的知识库 skill。** 已拒绝：每条摘要的事实都会在层级分类已经分配的家之外再开一个家，代码一变摘要就会腐化——正是[赘余检查清单](../../../../docs/AGENTS.md#the-slop-checklist)标记的「同一条规则在多处出现」缺陷。而路由表只链接到稳定的文档锚点，从不复述事实，不带这个风险。

**不建 skill，只靠 `AGENTS.md` 和 `architecture.md`。** 已拒绝：这两个文件只告诉 agent 在改 `packages/` 前先读 `architecture.md`，但没有按问题类型索引到 `docs/subsystems/`、生成目录、Agent Notes、cookbook、postmortem 或术语表；对于这些文件没有直接覆盖的问题，agent 仍会默认走大范围搜索。

## Consequences

命中表格某一行的问题，只需一到两次针对性阅读，而不是大范围搜索。表格路由不到的问题才是真正的文档缺口，不该被当作事实攒进这个 skill；应走 [dsh-doc-standards](../../../skills/dsh-doc-standards/SKILL.md) 的放置流程，若确实涉及权衡取舍，还需要一条 Agent Note。新增顶层文档层级（新的生成目录、新的子系统页面）时，必须在同一改动里扩展这张路由表，否则路由表会悄悄漏掉它。
