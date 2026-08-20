---
name: dsh-codebase-navigation
description: Use before grepping or reading broadly across the deepseek-harness repo to answer "where is X", "how does X work", or "why was X decided". Routes each question type to the documentation tier that already owns the fact — architecture.md, docs/subsystems/, package READMEs, generated catalogs, Agent Notes, cookbooks, postmortems, glossary — before falling back to a source search scoped to the named package. Use when a task would otherwise start with a repo-wide grep or an "explore the codebase" pass.
---

# Navigating the DeepSeek Harness Codebase

This repo already implements one-home-per-fact documentation ([tier taxonomy](../../../docs/AGENTS.md#the-tier-taxonomy-one-home-per-fact)). This skill holds no facts about the code, only where those facts live, so it cannot drift when code changes. Do not add package summaries, code excerpts, or "how X works" prose here — extend the owning tier instead ([dsh-doc-standards](../dsh-doc-standards/SKILL.md), [dsh-prose-standard](../dsh-prose-standard/SKILL.md)).

## Classify the question, then open one doc

### Product and code

| Question | Read first | Then |
| --- | --- | --- |
| What layers boot a running `dsh`? Profiles, bundles, patch order? | [architecture.md § Profiles and bundles](../../../docs/architecture.md#profiles-and-bundles) | [app-boot README](../../../packages/boot/app-boot/README.md#profiles) |
| What core packages exist, and which `ctx` key does each own? | [architecture.md § Core packages](../../../docs/architecture.md#core-packages) | [packages/README.md § Hierarchy](../../../packages/README.md#hierarchy) (full group table) |
| What extension point should new behavior attach to (event, service, tool)? | [architecture.md § Where new behavior goes](../../../docs/architecture.md#where-new-behavior-goes) | [extension-cookbook.md](../../../docs/cookbook/extension-cookbook.md) |
| Unfamiliar with Cordis itself — plugin, service, effect, fiber vocabulary | [cordis-primer.md](../../../docs/cordis-primer.md) | [cordis-tutorial/index.md](../../../docs/cordis-tutorial/index.md) for a hands-on walkthrough |
| Cordis core API's exact method signatures (`ctx.effect`, `ctx.on`, `Service`, plugin registry) | [docs/cordis-api/context.md](../../../docs/cordis-api/context.md) | sibling generated pages: [events](../../../docs/cordis-api/events.md), [fiber](../../../docs/cordis-api/fiber.md), [service](../../../docs/cordis-api/service.md), [registry](../../../docs/cordis-api/registry.md), [inherited](../../../docs/cordis-api/inherited.md) |
| A subsystem's exact types, service, and events (session, tools, terminal, sandbox, subprocess, llm, …) | [docs/subsystems/README.md](../../../docs/subsystems/README.md) index | the matching `docs/subsystems/<name>.md` (generated Cordis API section) |
| What a package does — config, limitations, model-visible effect | [packages/README.md § Hierarchy](../../../packages/README.md#hierarchy) to find its group | `packages/<group>/<pkg>/README.md` |
| A package/seam/event relationship diagram the catalogs don't draw | [docs/graph-atlas.md](../../../docs/graph-atlas.md) index | [capability-seams.md](../../../docs/capability-seams.md) or [module-graph.md](../../../docs/module-graph.md) |
| Every tool schema, config key, persisted event, or package dependency, product-wide | Generated catalogs: [tool-catalog.md](../../../docs/tool-catalog.md), [config-catalog.md](../../../docs/config-catalog.md), [persistence-catalog.md](../../../docs/persistence-catalog.md), [module-graph.md](../../../docs/module-graph.md), [event-producer-consumer.md](../../../docs/event-producer-consumer.md) | never hand-edit these; regenerate from source if a fact is missing |
| One request/turn/step's exact sequencing, waterfalls, cancellation | [agent-lifecycle.md](../../../docs/agent-lifecycle.md), [tool-execution-pipeline.md](../../../docs/tool-execution-pipeline.md) | [architecture.md § Turn flow](../../../docs/architecture.md#turn-flow) |
| How Remote methods/Typert Client contracts reach `/api` | [api-gateway.md](../../../docs/api-gateway.md) | the business service package's own README |
| Web UI styling ownership, tokens, dark/light rules | [web-styling.md](../../../docs/web-styling.md) | [`ui-theme`](../../../packages/client/ui-theme/README.md) source for current values |
| Why something was decided, what it replaced, what it gave up | [.agents/notes/README.md § Classification](../../notes/README.md#classification) to pick the class, then search `implemented/<class>/` for the topic | [dsh-archive-agent-notes](../dsh-archive-agent-notes/SKILL.md) if you also need to judge whether an old note is superseded |
| What incident caused a bug and what guardrail now prevents it | [docs/postmortem/README.md](../../../docs/postmortem/README.md) index | the linked tests/`AGENTS.md` rules it motivated |
| A domain term's exact meaning (seam, scope, lineage, …) | [docs/glossary.md](../../../docs/glossary.md) | — |
| How to add a package, tool, LLM adapter, vendored dependency, or Chat node, step by step | `docs/cookbook/adding-a-*.md` | the Agent Note each cookbook links for rationale |

### Contributor process and conventions

| Question | Read first | Then |
| --- | --- | --- |
| Which rule set applies — repo-wide vs. this subtree | root [AGENTS.md](../../../AGENTS.md) always applies | the nearest subtree `AGENTS.md` (`packages/`, `examples/`, `docs/`, `.agents/notes/`) for orders local to that area |
| Setting up a dev environment, daily workflow, CI organization | [development.md](../../../docs/development.md) | — |
| Which test tier a change needs, or what the coverage gate expects | [testing.md](../../../docs/testing.md) | root `AGENTS.md` Commands section for the exact command |
| Writing lifecycle, concurrency, subprocess, or teardown code | [defensive-patterns.md](../../../docs/defensive-patterns.md) | its test-tier counterparts in [testing.md](../../../docs/testing.md) |
| Adding/editing a bilingual doc pair (`foo.md` / `foo.zh.md` / `foo.i18n.yaml`) | [docs/i18n/README.md § The pairing contract](../../../docs/i18n/README.md#the-pairing-contract) | `docs/i18n/translation-rules.md`, `docs/i18n/terminology.md` |
| Vendored Cordis package name mapping or upstream sync procedure | [vendor/README.md](../../../vendor/README.md) | [docs/rescope.md](../../../docs/rescope.md) for the `@deepseek-ai` name-mapping table |
| Whether an existing skill already covers a recurring workflow (review, notes, docs, translation, i18n) | the `available_skills` list surfaced to you at session start | the matching `.agents/skills/<name>/SKILL.md` |

## When the docs don't answer it

Read source only after the table above names a package or subsystem, and scope the search to that package (Glob/Grep under `packages/<group>/<pkg>/`) instead of a repo-wide traversal. A question the docs genuinely cannot answer is a documentation gap, not a fact to memorize here: place it with [dsh-doc-standards](../dsh-doc-standards/SKILL.md), and if it reflects a real trade-off, it needs an Agent Note in the same PR ([when to write one](../../notes/README.md#when-to-write-one)).
