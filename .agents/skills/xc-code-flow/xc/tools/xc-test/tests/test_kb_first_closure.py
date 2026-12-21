# -*- coding: utf-8 -*-
"""KB 优先闭环：覆盖↔匹配、exact≡卡、禁静默升档、wave 缺口优先。"""
from __future__ import annotations

from core import artifacts, paths
from core.pipeline import data as data_mod
from core.pipeline import flow, gates, wave
from tests.test_pipeline_flow import (
    BASE, CASES, M, REQS, module, write_cases, write_reqs,  # noqa: F401
)


def test_coverage_match_fails_when_exact_but_derived(module):
    """FAN：组合匹配=exact 且覆盖显式派生 → req_ready 红。"""
    # 17 列：故意写覆盖=派生，绕过 write_reqs 自动复用
    write_reqs([
        "| REQ-FAN-NJ-PINGHU-01 | 番型 | FAN-NJ-PINGHU | main-chain | — | 平胡 | FB | shape=3n2; shun>=1 | — | exact | — | 平胡 | — | POS | hld_fan#平胡 | 派生 | in |",
    ])
    write_cases([])
    out = flow.check(M)
    assert out["gates"]["req_ready"] == "fail"
    check = artifacts.read_json(paths.layer_check(M, "3-req"))
    assert any(i.get("rule") == "coverage_match" and i.get("status") == "fail"
               for i in check.get("items") or [])


def test_derived_exact_fails_case_ready(module):
    """派生表挂 exact → case_ready 硬红（禁止双轨）。"""
    from tests.test_pipeline_flow import DERIVED_EXACT_CASES
    write_reqs([
        "| REQ-OP-NJ-DRAW-01 | 操作 | OP-NJ-DRAW | main-chain | — | 摸牌出牌过 | — | — | — | — | — | 摸打 | — | FLOW | 1-spec R-DRAW-01 | 派生 | in |",
        "| REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | main-chain | — | 单吃与不可吃 | — | — | — | — | — | 吃 | 仅上家 | POS,BND | 1-spec R-CHI-01 | 派生 | in |",
    ])
    write_cases(DERIVED_EXACT_CASES)
    out = flow.check(M)
    assert out["gates"]["case_ready"] == "fail"
    check = artifacts.read_json(paths.layer_check(M, "4-case"))
    rules = {i.get("rule") for i in check.get("items") or [] if i.get("status") == "fail"}
    assert "derived_exact" in rules or "kb_cover" in rules


def test_use_binding_no_silent_upgrade(module):
    """用途对上卡时 check_data 硬红，不改 kb_match。"""
    write_reqs(REQS)
    write_cases([
        CASES[0],
        "| OP-NJ-CHI-POS-01 | REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | 是 | 单吃 | 仅上家 | POS | — | new | — | 自设计 |",
    ])
    cat = artifacts.read_json(paths.sources(M, "kb-catalog.json"))
    for r in cat["cases"]:
        if r.get("case_id") == "NJ-CHI-001":
            r.update({"stage_id": "OP-NJ-CHI", "boundary": "POS", "map_status": "active",
                      "use": "单吃选择-吃过", "kb_path": r.get("kb_path") or "x"})
    artifacts.write_json(paths.sources(M, "kb-catalog.json"), cat)
    case = gates.Ctx(M).cases_by_id["OP-NJ-CHI-POS-01"]
    # 若用途对不上则跳过（live KB 用途句可能不同）
    if not data_mod.bound_card(M, case):
        # 仍验证 apply 不改写
        bound = data_mod.apply_use_binding(M, case)
        assert bound.get("kb_match") == "new"
        return
    probs = data_mod.use_binding_problems(M, case)
    assert probs and "禁止静默升档" in probs[0]
    assert data_mod.apply_use_binding(M, case).get("kb_match") == "new"


def test_wave_prefers_gap_stages():
    """截断池时缺口阶优先于纯 exact。"""
    lanes = [
        {"lane_id": "L-exact", "stages": ["S-EXACT"]},
        {"lane_id": "L-gap", "stages": ["S-GAP"]},
    ]
    by_id = {
        "S-EXACT": {"id": "S-EXACT", "requires": []},
        "S-GAP": {"id": "S-GAP", "requires": []},
    }
    out = wave.build_pool(
        lanes=lanes, by_id=by_id,
        stages_status={"S-EXACT": {"exec": "not_run"}, "S-GAP": {"exec": "not_run"}},
        state_stages={}, waived=set(),
        runnable=[], need_fx=[], need_data=["S-EXACT", "S-GAP"],
        need_draft=["S-EXACT", "S-GAP"], need_limits=[],
        max_pool=1, gap_stages={"S-GAP"},
    )
    assert out["wave_pool"][0]["stage_id"] == "S-GAP"


def test_sync_coverage_tips_after_promote_shape(module):
    tips = flow.sync_coverage_after_promote(M, [])
    assert tips == []


def test_registry_kb_first_defaults_and_new_requires_kb():
    from core import registry
    assert registry.kb_first("FAN") is True
    assert registry.kb_first("OP") is True
    # FAN/OP：new 自写 → 全绿 promote；均不要求指定前先落卡
    assert registry.new_requires_kb("FAN") is False
    assert registry.new_requires_kb("OP") is False
    fan = registry.plugin("FAN")
    assert fan.get("inherits_kb_index") is True


def test_kb_id_standard_forms():
    from core.pipeline import ids
    assert ids.kb_id_problem("NJ-CHI-001", "OP") == ""
    assert ids.kb_id_problem("YN-OP-AN-GANG", "操作") == ""
    assert ids.kb_id_problem("YN-FAN-MENQING", "FAN") == ""
    assert ids.kb_id_problem("YN-FAN-GANG_WUMEIHUA", "FAN") == ""
    assert ids.kb_id_problem("YN-FAN-GANGKAI_MING_2", "番型") == ""
    assert ids.kb_id_problem("NJ-FAN-PINGHU-SELF", "番型") == ""
    assert ids.kb_id_problem("NJ-CHI-001-M01", "OP")
    assert ids.kb_id_problem("YN-FAN-GANG-WUMEIHUA", "FAN")  # 语义段禁用连字符
    assert ids.kb_id_problem("BAD", "OP")
    assert ids.kb_id_problem("YN-OP-AN-GANG", "FAN")  # 形态不对类型


def test_inherits_kb_index_driven_by_flag():
    from core.pipeline import docs
    # FAN：inherits_kb_index=true；有 kb_ref 才继承
    assert docs.inherits_kb_index({"type": "番型", "kb_ref": "NJ-FAN-PINGHU"})
    assert not docs.inherits_kb_index({"type": "操作", "kb_ref": "NJ-CHI-001"})
    assert not docs.inherits_kb_index({"type": "番型", "kb_ref": "—"})
