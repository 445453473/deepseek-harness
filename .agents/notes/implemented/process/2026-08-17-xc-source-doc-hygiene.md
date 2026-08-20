# Agent Note: xc-flow source demand-doc hygiene

Status: implemented

English | [中文](2026-08-17-xc-source-doc-hygiene.zh.md)

## Problem

xc-flow source demand documents had started carrying pipeline product IDs (`CFG-018`, `FAN-`, `SRC-06.4-R03`) and online JSON/proto field names (backticked snake_case such as `cha_jiao_type`, and the phrase 对齐线上 `field`). Those names belong to later stages: IDs are assigned in `1-spec-clarify`, and JSON keys freeze in `3-design-arch`. Leaving them in `--input` / `source_doc.md` / `doc/<play>/` made product copy a dump of extractor output and let later gates hardcode play-specific IDs.

## Decision

Source demand docs write business rules only. The hard gate `xc/tools/spec-clarify/check_source_hygiene.py` rejects pipeline IDs (`CFG-` / `FAN-` / `BASE-` / `FLOW-` / `OP-` / `HU-` / `SETTLE-` / `REQ-` / `ENTER-` / `RULE-` / `STATE-` / `REWARD-` / `UI-` / `TRACK-` plus three digits, and `SRC-…-Rnn`) and online field names; original numbering such as `X01` / `T03` remains allowed. `extract_l0_slices.py` runs the scan after `layout_path` and exits 2 before slicing. `0-init-env` runs the same CLI on `xc/xtemp/source_doc.md`. Spec-check scans change-level `source_doc.md` as the soft finding `SC-MECH-SOURCE-HYGIENE` and must not write those forms back into demand docs. Spec, HLD, design, and task files stay out of the ban. Principle-check Art06 flags a stale「未进 HLD」claim when any SPEC ID in a ±240-character window already appears in `hld.md`, without naming a play-specific ID. Design-detail blocked-inherit matching no longer keys off `BASE-031` or `CFG-002`.

## Alternatives considered

**Ban the same forms in spec, HLD, design, and task files.** Those artifacts are where pipeline IDs and frozen field names live; a corpus-wide ban would fail the pipeline's own outputs.

**Soft-check only at spec-check.** L0 slices would already be cut from dirty source, so the contamination would already sit in the extract trail.

**Keep play-specific IDs as principle-check and design-detail triggers.** A condition that names `CFG-019`, `FAN-038`, `BASE-031`, or `CFG-002` does not travel across plays and misses the same class of stale or incomplete inherit.

**Leave backticked snake_case in demand docs as alignment hints.** That copies protocol field names into product source and makes HLD freeze a copy rather than a naming decision.

## Consequences

Demand authors write business names (查叫类型, 默认开) and may say they align with 线上血战 scmj without naming a field. Extract assigns `CFG-` / `FAN-`; HLD freezes JSON keys. A dirty source fails before L0. Spec-check still reports leftover `source_doc.md` without blocking the node. Gates that used to name one play's IDs now match the pattern instead.

## Testing

`xc/tools/spec-clarify/test_check_source_hygiene.py` covers artifact-id and online-field hits and `extract_l0_slices` refusing dirty input. Spec-check `test_tpl_sc_check_refs.py` reports `SC-MECH-SOURCE-HYGIENE` from change-level `source_doc.md`. Principle-check `test_tpl_pc_probes.py` covers Art06 window IDs without hardcoded play-specific numbers.
