# -*- coding: utf-8 -*-
"""RepairAttempt：diagnosis → 选招 → 执行（机械或 needs_agent）统一接口。"""
from __future__ import annotations

from core.pipeline import harness, repair, state as state_mod


def test_plan_program_defect_handoff_with_suggestions():
    att = repair.plan_attempt(
        case_id="C1", stage_id="S1", failure_class="server_defect",
        fix_attempt=0, defect_id="BUG-1",
    )
    assert att["action"] == "handoff_program"
    assert att["method"] is None
    assert att["executor"] == "fixcode"
    assert "fixcode" in (att.get("note") or "")
    assert "defect-id" in att["suggested_methods"]
    assert att["defect_id"] == "BUG-1"


def test_plan_implementation_defect_handoff():
    att = repair.plan_attempt(
        case_id="C1b", stage_id="S1", failure_class="implementation_defect",
        fix_attempt=3,
    )
    assert att["action"] == "handoff_program"
    assert "localize-diff" in att["suggested_methods"]
    # 程序类不计 FIX_LIMIT
    assert att["fix_attempt"] == 3


def test_plan_case_defect_picks_method():
    att = repair.plan_attempt(
        case_id="C2", stage_id="S2", failure_class="case_defect",
        fix_attempt=0, prior_hits={},
    )
    assert att["action"] == "retry_with_method"
    assert att["method"] == "limits-align"
    assert att["mechanical"] == repair.method_action("limits-align")


def test_plan_prefers_prior_hits():
    att = repair.plan_attempt(
        case_id="C3", stage_id="S2", failure_class="case_defect",
        fix_attempt=0, prior_hits={"case_defect": ["safe-pad"]},
    )
    assert att["method"] == "safe-pad"


def test_plan_unset_class_defaults_to_case_defect_methods():
    att = repair.plan_attempt(
        case_id="C3b", stage_id="S2", failure_class=None, fix_attempt=0,
    )
    assert att["failure_class"] == "(unset)"
    assert att["method"] == "limits-align"
    assert att["action"] == "retry_with_method"


def test_plan_fix_cap_skips():
    att = repair.plan_attempt(
        case_id="C4", stage_id="S2", failure_class="case_defect",
        fix_attempt=state_mod.FIX_LIMIT,
    )
    assert att["action"] == "skip_continue"
    assert att["reason"] == "case_fix_cap"


def test_plan_inherit_conflict_not_capped_by_fix_limit():
    """inherit_conflict 不计 FIX_LIMIT；attempt 超表长时落末招。"""
    att = repair.plan_attempt(
        case_id="C4b", stage_id="S2", failure_class="inherit_conflict",
        fix_attempt=state_mod.FIX_LIMIT + 2,
    )
    assert att["action"] == "retry_with_method"
    assert att["reason"] != "case_fix_cap"
    assert att["method"] == repair.METHODS["inherit_conflict"][-1]
    assert att["executor"] in ("needs_agent", "queue")


def test_plan_unknown_class_skips():
    att = repair.plan_attempt(
        case_id="C4c", stage_id="S", failure_class="weird_class", fix_attempt=0,
    )
    assert att["action"] == "skip_continue"
    assert att["reason"] == "unknown_class"


def test_method_offset_reaches_later_method():
    att = repair.plan_attempt(
        case_id="C", stage_id="S", failure_class="case_defect",
        fix_attempt=0, method_offset=2,
    )
    assert att["method"] == "encode-budget"
    assert att["executor"] == "mechanical"


def test_execute_needs_agent_does_not_call_cli(monkeypatch):
    calls = []
    monkeypatch.setattr(harness, "apply_method", lambda *a, **k: calls.append(1) or {"ok": False})
    att = repair.plan_attempt(
        case_id="C5", stage_id="S", failure_class="case_defect", fix_attempt=0,
    )
    att["method"] = "narrow-scope"
    att["mechanical"] = "needs_agent"
    out = repair.execute_attempt("99001", att, dry_run=False)
    assert out["executor"] == "needs_agent"
    assert out["ok"] is False
    assert calls == []


def test_execute_mechanical_delegates(monkeypatch):
    monkeypatch.setattr(
        harness, "apply_method",
        lambda m, c, s, method, dry_run=False: {
            "ok": True, "action": "run_stage", "exec": "passed", "method": method,
        },
    )
    att = {
        "case_id": "C6", "stage_id": "S", "failure_class": "case_defect",
        "method": "rerun-same", "mechanical": "run_stage",
        "action": "retry_with_method", "fix_attempt": 1,
    }
    out = repair.execute_attempt("99001", att)
    assert out["ok"] is True and out["exec"] == "passed"
    assert out["executor"] == "mechanical"


def test_execute_handoff_is_noop(monkeypatch):
    calls = []
    monkeypatch.setattr(harness, "apply_method", lambda *a, **k: calls.append(1) or {"ok": True})
    att = repair.plan_attempt(
        case_id="C7", stage_id="S", failure_class="server_defect", defect_id="X",
    )
    out = repair.execute_attempt("99001", att)
    assert out["detail"] == "handoff_only"
    assert calls == []


def test_methods_home_is_repair_not_duplicated():
    """选招表唯一 home = repair；harness 只 re-export。"""
    assert harness.METHODS is repair.METHODS
    assert harness.pick_method is repair.pick_method
    assert repair.METHODS["case_defect"][0] == "limits-align"
