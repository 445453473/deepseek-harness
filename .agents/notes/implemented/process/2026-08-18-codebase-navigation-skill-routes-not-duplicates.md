# Agent Note: A codebase-navigation skill routes to doc tiers instead of duplicating them

Status: implemented

English | [中文](2026-08-18-codebase-navigation-skill-routes-not-duplicates.zh.md)

## Problem

An agent investigating an unfamiliar question ("where is X", "how does X work") defaults to a repo-wide grep or a full codebase exploration pass, even though [architecture.md](../../../../docs/architecture.md), [docs/subsystems/](../../../../docs/subsystems/README.md), package READMEs, the generated catalogs, and Agent Notes already assign that fact one home under the [tier taxonomy](../../../../docs/AGENTS.md#the-tier-taxonomy-one-home-per-fact). The repeated traversal costs time and tokens the existing documentation tree already avoids for a reader who knows where to start.

## Decision

[.agents/skills/dsh-codebase-navigation](../../../skills/dsh-codebase-navigation/SKILL.md) carries only a routing table: question type → the doc tier that owns it → the fallback doc. It states no package facts, code excerpts, or "how X currently works" summaries; every row links to the tier that already owns the fact. When the table's tiers do not answer a question, the skill scopes the resulting source search to the package or subsystem the docs already named, instead of a repo-wide traversal.

This mirrors [the doc-tiers-and-budgets decision](2026-07-04-doc-tiers-and-budgets.md), whose `dsh-doc-standards` skill carries a placement/audit workflow while `docs/AGENTS.md` remains the sole source of truth for the standard itself.

## Alternatives considered

**A detailed knowledge-base skill summarizing each package.** Rejected: every summarized fact would duplicate a home the tier taxonomy already assigns, and the summary rots the moment the code changes — exactly the "same rule stated in more than one home" defect the [slop checklist](../../../../docs/AGENTS.md#the-slop-checklist) flags. A routing table over stable doc anchors does not carry this risk because it never restates the fact.

**No skill; rely on `AGENTS.md` and `architecture.md` alone.** Rejected: those files tell an agent to read `architecture.md` before changing `packages/`, but carry no per-question-type index into `docs/subsystems/`, the generated catalogs, Agent Notes, cookbooks, postmortems, or the glossary; an agent still defaults to broad search for questions those files do not cover directly.

## Consequences

A question that matches a table row costs one or two targeted reads instead of a broad search. A question the table cannot route is a real documentation gap, not a fact to accumulate in this skill; it goes through [dsh-doc-standards](../../../skills/dsh-doc-standards/SKILL.md) placement and, if it reflects a genuine trade-off, an Agent Note. Adding a new top-level doc tier (a new generated catalog, a new subsystem page) requires extending this skill's table in the same change or the routing table silently misses it.
