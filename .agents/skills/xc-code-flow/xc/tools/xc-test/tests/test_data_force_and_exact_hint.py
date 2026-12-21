# -*- coding: utf-8 -*-
"""data --draft --force 已取消；scaffold 库存行只 exact；schema tip 须改 new。"""
from __future__ import annotations

import hashlib

import pytest

from core import artifacts, paths
from core.pipeline import case_scaffold, data as data_mod
from core.pipeline import docs, flow, gates
from tests.test_case_scaffold import _patch_assets_tail
from tests.test_pipeline_flow import (
    BASE,
    BASELINE_DRAW,
    CASES,
    KB,
    M,
    REQS,
    base_rows,
    finalize,
    write_cases,
    write_reqs,
)
from tests.test_pipeline_flow import module  # noqa: F401


def test_allow_force_redraft_helper():
    assert not data_mod._allow_force_redraft({"kb_match": "new", "case_id": "NJ-X-001-M02"})
    assert not data_mod._allow_force_redraft({"kb_match": "exact", "case_id": "NJ-DRAW-001"})
    assert not data_mod._allow_force_redraft({"kb_match": "new", "case_id": "OP-NJ-X-POS-01"})


def _spec_kb():
    flow.check(M)
    flow.draft(M)
    finalize()
    flow.check(M)


def test_force_always_rejected(module):
    write_reqs(REQS)
    write_cases(CASES)
    flow.check(M)
    flow.data_draft(M, BASELINE_DRAW)
    sc = paths.case_scenario(M, KB, BASELINE_DRAW)
    assert sc.is_file()
    with pytest.raises(data_mod.DataError, match="--force 已取消"):
        flow.data_draft(M, BASELINE_DRAW, force=True)


def test_scaffold_keeps_gang_exact_when_tail(module):
    write_reqs(REQS)
    _patch_assets_tail()
    cat = artifacts.read_json(paths.sources(M, "kb-catalog.json"))
    cat["cases"].append({
        "case_id": "NJ-GANG-ZZ-099", "base": BASE, "feature": "operation",
        "kb_path": "x", "summary": "单杠选择（无补牌二字）",
    })
    artifacts.write_json(paths.sources(M, "kb-catalog.json"), cat)
    for p in (paths.base_cases_md(M), paths.derived_cases_md(M)):
        if p.is_file():
            p.unlink()
    case_scaffold.write(M, force=True)
    cases, _ = docs.read_cases(M)
    hit = next(c for c in cases if c["kb_ref"] == "NJ-GANG-ZZ-099")
    assert hit["kb_match"] == "exact"
    assert hit["case_id"] == "NJ-GANG-ZZ-099"
    assert "派生 new" in (hit.get("basis") or "")


def test_capability_switch_requires_chi_test_value(module, monkeypatch):
    """chi 默认关 + 阶梯有 CHI → 测试取值未开则 req_ready 红。"""
    from core.pipeline import gates
    ctx = gates.Ctx(M)
    monkeypatch.setattr("core.pipeline.docs.test_values", lambda common, typ=None: {})
    monkeypatch.setattr(type(ctx), "module_rule", property(lambda self: {"chi_pai": 0}), raising=False)
    items = gates.capability_switch_test_value_items(ctx, gates._item)
    if ((ctx.assets.get("game_def") or {}).get("capabilities") or {}).get("action", {}).get("switches", {}).get("chi"):
        chi = [s for s in (ctx.by_id or {}) if "CHI" in s and ctx.enabled(s)]
        if chi:
            assert items and items[0]["status"] == "fail" and "chi_pai" in items[0]["detail"]


def test_exact_draft_schema_hint_when_tail(module):
    """exact 直杠卡在 kong.draw=tail 下出稿应提示须改 new。"""
    write_reqs(REQS)
    _patch_assets_tail()
    kb = paths.KB_ROOT / "10001/operation/data/NJ-GANG-005.md"
    if not kb.is_file():
        pytest.skip("KB NJ-GANG-005 不存在")
    exact = (
        "| NJ-GANG-005 | 基座 | in | — | 操作 | — | — | 直杠 | — | POS | — | "
        "exact | NJ-GANG-005 | — | — | — |"
    )
    write_cases([], base=[exact] + base_rows({"NJ-GANG-005"}))
    ctx = gates.Ctx(M)
    c = ctx.cases_by_id["NJ-GANG-005"]
    notes = data_mod.draft(M, ctx.base, c, ctx.cases_by_id, None, ctx.players)
    assert any("须改 new" in n for n in notes), notes


def test_exact_draft_preserves_kb_body_hash(module):
    """exact 出稿只复制 KB 卡（允许 CASE_ID 替换），正文 hash 与卡一致，不改牌面排版。"""
    write_reqs(REQS)
    write_cases(CASES)
    flow.check(M)
    flow.data_draft(M, BASELINE_DRAW)
    case = gates.Ctx(M).cases_by_id[BASELINE_DRAW]
    card = data_mod.kb_card(case)
    assert card is not None and card.is_file()
    raw = artifacts.read_text(card)
    ref = str(case.get("kb_ref") or "")
    cid = case["case_id"]
    expect = raw if (not ref or ref == cid) else data_mod.replace_case_id(raw, ref, cid)
    expect_scen, _ = data_mod.split_scenario_settlement(expect, cid)
    got = artifacts.read_text(paths.case_scenario(M, KB, cid)).strip()
    want = expect_scen.strip()
    assert got == want
    assert hashlib.sha256(got.encode()).hexdigest() == hashlib.sha256(want.encode()).hexdigest()
    assert not any("须与知识库卡" in p for p in data_mod.check_data(M, BASE, case, [4]))


def test_exact_render_does_not_rewrite_kb_body(module, monkeypatch):
    """exact 重渲染只校验，不按生成器重排牌面（否则与 KB 原文不一致）。"""
    write_reqs(REQS)
    write_cases(CASES)
    flow.check(M)
    flow.data_draft(M, BASELINE_DRAW)
    case = gates.Ctx(M).cases_by_id[BASELINE_DRAW]
    seen = []
    real = data_mod.cardgen_apply
    monkeypatch.setattr(data_mod, "cardgen_apply",
                        lambda *a, **k: seen.append(k["check_only"]) or real(*a, **k))
    data_mod.render(M, BASE, case)
    assert seen == [True]
