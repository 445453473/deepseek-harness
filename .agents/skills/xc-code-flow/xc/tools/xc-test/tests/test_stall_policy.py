# -*- coding: utf-8 -*-
"""StallPolicy：停摆语义唯一入口。"""
from __future__ import annotations

from core.pipeline import flow, stall, state as state_mod


class _Ctx:
    def __init__(self, state, cases_by_stage, based_on=None):
        self.state = state
        self._cases_by_stage = cases_by_stage
        self._based_on = based_on or {}

    def stage_exec(self, sid):
        return state_mod.exec_of((self.state.get("stages") or {}).get(sid))

    def case_exec(self, cid):
        return state_mod.exec_of((self.state.get("cases") or {}).get(cid))

    def stage_cases(self, sid):
        return [{"case_id": c} for c in self._cases_by_stage.get(sid, [])]

    def based_on_chain(self, cid):
        chain, cur = [], self._based_on.get(cid)
        while cur and cur not in chain:
            chain.append(cur)
            cur = self._based_on.get(cur)
        return chain

    def stage(self, sid):
        return {"requires": []}


def test_analyze_marks_case_fix_cap():
    limit = state_mod.FIX_LIMIT
    state = {
        "stages": {
            "S-OK": {"exec": "passed"},
            "S-CAP": {
                "exec": "failed",
                "fix_attempt": limit,
                "pending_human": "修复 %d 次仍未通过" % limit,
            },
        },
        "cases": {
            "A": {"exec": "passed"},
            "B": {"exec": "failed"},
        },
    }
    ctx = _Ctx(state, {"S-OK": ["A"], "S-CAP": ["B"]})
    order = {"order": [
        {"stage_id": "S-OK"},
        {"stage_id": "S-CAP"},
    ]}
    out = stall.analyze(ctx, order)
    assert out["case_fix_cap"]["S-CAP"].startswith("修复")
    assert out["human"]["S-CAP"] == out["case_fix_cap"]["S-CAP"]
    assert out["bad"]["B"].startswith("S-CAP")
    assert flow.stalled(ctx, order)["human"] == out["human"]


def test_ref_stall_propagates_via_based_on():
    limit = state_mod.FIX_LIMIT
    state = {
        "stages": {
            "S1": {
                "exec": "failed",
                "fix_attempt": limit,
                "pending_human": "修复 %d 次仍未通过" % limit,
            },
            "S2": {"exec": "failed"},
        },
        "cases": {
            "UP": {"exec": "failed"},
            "DOWN": {"exec": "failed"},
        },
    }
    ctx = _Ctx(
        state,
        {"S1": ["UP"], "S2": ["DOWN"]},
        based_on={"DOWN": "UP"},
    )
    order = {"order": [{"stage_id": "S1"}, {"stage_id": "S2"}]}
    out = stall.analyze(ctx, order)
    assert "S1" in out["case_fix_cap"]
    assert "S2" in out["ref"]
    assert "DOWN" in out["bad"]


def test_pending_requires_skips_case_fix_cap_deps():
    limit = state_mod.FIX_LIMIT
    state = {
        "stages": {
            "S1": {
                "exec": "failed",
                "fix_attempt": limit,
                "pending_human": "修复 %d 次仍未通过" % limit,
            },
            "S2": {"exec": "not_run"},
        },
        "cases": {},
    }
    ctx = _Ctx(state, {"S1": [], "S2": []})
    order = {"order": [
        {"stage_id": "S1", "requires": []},
        {"stage_id": "S2", "requires": ["S1"]},
    ]}
    pending = flow.pending_requires(ctx, order, "S2")
    assert "S1" not in pending
