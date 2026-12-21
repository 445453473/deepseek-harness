# -*- coding: utf-8 -*-
"""非 10001 基座吸入根基座 10001：库存链、铺行顺序、确认分段。"""
from __future__ import annotations

import pytest

from adapters import kb
from core import artifacts, baseline_kb, paths
from core.pipeline import case_scaffold, docs, flow, gates, state as state_mod
from tests.kb_env import skip_unless_base
from tests.test_pipeline_flow import BASELINE_DRAW, CASE_HEAD, M, REQS, write_reqs
from tests.test_pipeline_flow import module  # noqa: F401


def _set_base(base: str, features: list[str]) -> None:
    doc = artifacts.read_yaml(paths.sources(M, "module.yaml")) or {}
    doc["base"] = base
    doc["features"] = features
    artifacts.write_yaml(paths.sources(M, "module.yaml"), doc)
    cat = artifacts.read_json(paths.sources(M, "kb-catalog.json"))
    artifacts.write_json(paths.sources(M, "kb-catalog.json"), cat)


def _homes(cases: list[dict], ctx: gates.Ctx) -> list[str]:
    out = []
    for c in cases:
        if c["source"] != "base":
            continue
        row = ctx.kb_row(c["kb_ref"]) or {}
        out.append(str(row.get("base") or ""))
    return out


@skip_unless_base("10001", "42332", "42355")
def test_parse_derived_base_includes_root_and_keeps_sibling_as_candidate():
    doc, cases, problems = kb.parse("42332", ["operation", "fan"], modes=["fixed", "none"], players=[4])
    assert doc["extends_chain"] == ["10001", "42332"]
    ids = {c.case_id for c in cases}
    assert BASELINE_DRAW in ids
    assert any(c.base == "42332" for c in cases)
    assert all(c.base in ("10001", "42332") for c in cases)
    assert all(row["base"] != "42332" for row in doc["candidates"])
    assert not any(p.endswith(": 无用例") and p.startswith("42332/") for p in problems)

    doc55, cases55, _ = kb.parse("42355", ["operation", "fan"], modes=["fixed", "none"], players=[4])
    assert doc55["extends_chain"] == ["10001", "42355"]
    assert any(c.case_id == BASELINE_DRAW for c in cases55)
    assert any(c.base == "42355" for c in cases55)
    assert all(c.base in ("10001", "42355") for c in cases55)
    assert all(row["base"] != "42355" for row in doc55["candidates"])


@skip_unless_base("10001")
def test_10001_inventory_stays_on_itself(module):
    ctx = gates.Ctx(M)
    assert ctx.inventory_bases() == ["10001"]
    assert {str(r.get("base")) for r in ctx.base_cards()} == {"10001"}
    phases = gates.confirm_phases(ctx, "KB-OP")
    assert len(phases) <= 1


def test_parse_10001_still_leaves_other_bases_as_candidates():
    doc, cases, problems = kb.parse("10001", ["operation", "fan"], modes=["fixed", "none"], players=[4])
    assert problems == []
    assert doc["extends_chain"] == ["10001"]
    assert cases and all(c.base == "10001" for c in cases)
    if {"42332", "42355"} <= set(__import__("tests.kb_env", fromlist=["LIVE_BASES"]).LIVE_BASES):
        assert {row["base"] for row in doc["candidates"]} >= {"42332", "42355"}


@skip_unless_base("42355")
def test_empty_leaf_library_is_not_a_parse_problem(monkeypatch):
    monkeypatch.setattr(baseline_kb, "game_id", lambda: "42355")
    _doc, cases, problems = kb.parse("42355", ["operation"], modes=["fixed", "none"], players=[4])
    assert any(c.base == "10001" for c in cases)
    assert not any("无用例" in p for p in problems)


@skip_unless_base("10001", "42332", "42355")
def test_scaffold_lists_root_cards_before_current_base(module):
    write_reqs(REQS)
    _set_base("42332", ["operation", "fan"])
    for p in (paths.base_cases_md(M), paths.derived_cases_md(M), paths.cases_md(M)):
        if p.is_file():
            p.unlink()
    case_scaffold.write(M, force=True)
    cases, probs = docs.read_cases(M)
    assert not probs
    ctx = gates.Ctx(M)
    bases = {str(r.get("base")) for r in ctx.base_cards()}
    assert bases == {"10001", "42332"}
    refs = {c["kb_ref"] for c in cases if c["source"] == "base"}
    assert BASELINE_DRAW in refs
    assert any(str((ctx.kb_row(ref) or {}).get("base")) == "42332" for ref in refs)
    assert not any(str((ctx.kb_row(ref) or {}).get("base")) == "42355" for ref in refs)
    homes = _homes(cases, ctx)
    assert homes == sorted(homes, key=lambda b: 0 if b == "10001" else 1)
    assert homes[0] == "10001" and "42332" in homes


@skip_unless_base("10001", "42355")
def test_scaffold_42355_excludes_42332(module):
    write_reqs(REQS)
    _set_base("42355", ["operation", "fan"])
    for p in (paths.base_cases_md(M), paths.derived_cases_md(M), paths.cases_md(M)):
        if p.is_file():
            p.unlink()
    case_scaffold.write(M, force=True)
    ctx = gates.Ctx(M)
    bases = {str(r.get("base")) for r in ctx.base_cards()}
    assert bases == {"10001", "42355"}
    cases, _ = docs.read_cases(M)
    homes = _homes(cases, ctx)
    assert homes[0] == "10001" and homes[-1] == "42355"


@skip_unless_base("10001", "42355")
def test_missing_root_card_fails_base_cover(module):
    _set_base("42355", ["operation", "fan"])
    paths.base_cases_md(M).write_text("# 基座用例\n\n" + CASE_HEAD, encoding="utf-8")
    paths.derived_cases_md(M).write_text("# 派生用例\n\n" + CASE_HEAD, encoding="utf-8")
    check = gates.gate_case(gates.Ctx(M))
    bad = {(i["id"], i["rule"]) for i in check["items"] if i["status"] == "fail"}
    assert (BASELINE_DRAW, "base_cover") in bad
    assert any(i["rule"] == "base_cover" and str(i["id"]).startswith("YN-FAN-")
               for i in check["items"] if i["status"] == "fail")


@skip_unless_base("10001", "42355")
def test_root_card_cannot_be_reuse_on_42355(module):
    _set_base("42355", ["operation", "fan"])
    paths.base_cases_md(M).write_text(
        "# 基座用例\n\n" + CASE_HEAD
        + "| %s | 复用 | in | REQ-OP-NJ-DRAW-01 | 操作 | — | — | 摸打 | — | FLOW | — | exact | %s | — | — | — |\n"
        % (BASELINE_DRAW, BASELINE_DRAW),
        encoding="utf-8")
    paths.derived_cases_md(M).write_text("# 派生用例\n\n" + CASE_HEAD, encoding="utf-8")
    check = gates.gate_case(gates.Ctx(M))
    bad = {(i["id"], i["rule"]) for i in check["items"] if i["status"] == "fail"}
    assert (BASELINE_DRAW, "kb_ref") in bad


@skip_unless_base("10001", "42332")
def test_root_card_is_base_and_sibling_is_not(module):
    _set_base("42332", ["operation", "fan"])
    ctx = gates.Ctx(M)
    sibling = next(r["case_id"] for r in ctx.kb_cases()
                   if str(r.get("base")) == "42355" and r.get("kb_path"))
    leaf = next(r["case_id"] for r in ctx.kb_cases()
                if str(r.get("base")) == "42332" and r.get("kb_path"))
    paths.base_cases_md(M).write_text(
        "# 基座用例\n\n" + CASE_HEAD
        + "| %s | 基座 | in | — | 操作 | — | — | 摸打 | — | FLOW | — | exact | %s | — | — | — |\n"
        % (BASELINE_DRAW, BASELINE_DRAW)
        + "| %s | 基座 | in | — | 番型 | — | — | 番 | — | WIN | — | exact | %s | — | — | — |\n"
        % (leaf, leaf)
        + "| %s | 基座 | in | — | 番型 | — | — | 番 | — | WIN | — | exact | %s | — | — | — |\n"
        % (sibling, sibling),
        encoding="utf-8")
    if not paths.derived_cases_md(M).is_file():
        paths.derived_cases_md(M).write_text("# 派生用例\n\n" + CASE_HEAD, encoding="utf-8")
    check = gates.gate_case(gates.Ctx(M))
    bad = {(i["id"], i["rule"]) for i in check["items"] if i["status"] == "fail"}
    assert (sibling, "kb_ref") in bad
    assert (BASELINE_DRAW, "kb_ref") not in bad
    assert (leaf, "kb_ref") not in bad


@skip_unless_base("10001", "42332")
def test_confirm_waits_for_root_cases(module):
    _set_base("42332", ["operation", "fan"])
    leaf = next(r["case_id"] for r in gates.Ctx(M).kb_cases()
                if str(r.get("base")) == "42332" and r.get("feature") == "fan" and r.get("kb_path"))
    root_fan = "NJ-FAN-PINGHU"
    paths.base_cases_md(M).write_text(
        "# 基座用例\n\n" + CASE_HEAD
        + "| %s | 基座 | in | — | 操作 | — | — | 摸打 | — | FLOW | — | exact | %s | — | — | — |\n"
        % (BASELINE_DRAW, BASELINE_DRAW)
        + "| %s | 基座 | in | — | 番型 | — | — | 平胡 | — | WIN | — | exact | %s | — | — | — |\n"
        % (root_fan, root_fan)
        + "| %s | 基座 | in | — | 番型 | — | — | 番 | — | WIN | — | exact | %s | — | — | — |\n"
        % (leaf, leaf),
        encoding="utf-8")
    paths.derived_cases_md(M).write_text("# 派生用例\n\n" + CASE_HEAD, encoding="utf-8")
    ctx = gates.Ctx(M)
    assert BASELINE_DRAW in gates.open_confirm_ids(ctx, "KB-OP")
    assert leaf not in gates.open_confirm_ids(ctx, "KB-FAN")
    assert all(str((ctx.kb_row(cid) or {}).get("base")) == "10001"
               for cid in gates.open_confirm_ids(ctx, "KB-FAN"))
    assert "前序" in gates.confirm_block(ctx, ctx.cases_by_id[leaf])

    doc = state_mod.load(M)
    for cid in gates.open_confirm_ids(ctx, "KB-FAN"):
        state_mod.record_case(doc, case_id=cid, stage_id="KB-FAN", ok=True,
                              so="s.so", formal=True, live_run=True, players=4)
    state_mod.save(M, doc)
    ctx = gates.Ctx(M)
    assert leaf in gates.open_confirm_ids(ctx, "KB-FAN")
    assert gates.confirm_block(ctx, ctx.cases_by_id[leaf]) == ""

    artifacts.write_json(paths.status_path(M), {
        "stages": {"KB-FAN": {"fixture_ready": "pass", "data_ready": "pass"}},
    })
    artifacts.write_yaml(paths.design_runtime(M, "5-plan", "order.yaml"), {
        "order": [{"stage_id": "KB-FAN", "requires": []}],
    })
    from core.pipeline import run as run_mod
    doc = state_mod.load(M)
    for cid in list((doc.get("cases") or {})):
        doc["cases"][cid] = {"stage_id": "KB-FAN", "exec": "not_run"}
    state_mod.save(M, doc)
    with pytest.raises(flow.FlowError, match="fixture 缺失"):
        run_mod.run(M, "KB-FAN", only=[leaf], backend=object())


@skip_unless_base("10001", "42332")
def test_promote_refuses_leaf_before_root_passed(module):
    _set_base("42332", ["operation", "fan"])
    leaf = next(r["case_id"] for r in gates.Ctx(M).kb_cases()
                if str(r.get("base")) == "42332" and r.get("feature") == "fan" and r.get("kb_path"))
    root_fan = "NJ-FAN-PINGHU"
    paths.base_cases_md(M).write_text(
        "# 基座用例\n\n" + CASE_HEAD
        + "| %s | 基座 | in | — | 番型 | — | — | 平胡 | — | WIN | — | exact | %s | — | — | — |\n"
        % (root_fan, root_fan)
        + "| %s | 基座 | in | — | 番型 | — | — | 番 | — | WIN | — | exact | %s | — | — | — |\n"
        % (leaf, leaf),
        encoding="utf-8")
    paths.derived_cases_md(M).write_text("# 派生用例\n\n" + CASE_HEAD, encoding="utf-8")
    doc = state_mod.load(M)
    state_mod.record_case(doc, case_id=leaf, stage_id="KB-FAN", ok=True,
                          so="s.so", formal=True, live_run=True, players=4)
    state_mod.save(M, doc)
    with pytest.raises(flow.FlowError, match="前序"):
        flow.promote_plan(M, {leaf: "confirm"})
