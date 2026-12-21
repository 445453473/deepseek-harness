# bundle_loader

**唯一实现**（`bundle-orchestrator-skill/scripts/bundle_loader.py` 仅 re-export）。

Shared `bundle.yaml` loading and orchestration helpers for bundle-driven skills.

## Goals
- Parse `bundle.yaml` in one place
- Normalize `selection_aliases`
- Expand `depends_on`
- Compute phase order from `execution_plan`（`phases` 必须是 **对象数组**，不是 dict）

## API
- `load_bundle_file(...)`
- `resolve_selected_items(...)`
- `build_phase_execution_order(...)`

## Dual Template Support
- `docs[]` may declare both `extract_template` and `publish_template`
- Legacy `template` is still supported
- Loader now returns `extract_templates` and `publish_templates`
- Loader keeps returning `templates` for backward compatibility

## Scope
- This module only contains generic bundle parsing logic
- Profile-specific behavior stays in skill-level wrappers
