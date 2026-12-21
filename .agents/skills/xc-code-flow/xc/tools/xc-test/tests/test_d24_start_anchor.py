# -*- coding: utf-8 -*-
"""D24：超基座起点阶锚点 `new`（无基于阶 / 基于阶本模块不做）；其余 based_on 规则不变。"""
from __future__ import annotations

from core.pipeline import gates

BASE_CASE = {"case_id": "OP-NJ-PENG-POS-01", "stage_id": "OP-NJ-PENG", "source": "derived", "based_on": ""}


class _Ctx:
    def __init__(self, stages, *, waived=(), baseline=None):
        self.by_id = stages
        self._waived = set(waived)
        self._baseline = baseline
        self.cases_by_id = {BASE_CASE["case_id"]: BASE_CASE}

    def stage(self, sid):
        return self.by_id.get(sid) or {}

    def waived(self, sid):
        return sid in self._waived

    def baseline(self, sid):
        return self._baseline


START = {"S-NEW": {"id": "S-NEW", "base_stage": None, "requires": []}}
ON_BASE = {"S-X": {"id": "S-X", "base_stage": "OP-NJ-LOU-JIN", "requires": ["OP-NJ-LOU-JIN"]},
           "OP-NJ-LOU-JIN": {"id": "OP-NJ-LOU-JIN", "base_stage": None, "requires": []}}


def _case(sid, *, anchor=True, based=BASE_CASE["case_id"], match="new", basis="D24：基座无此特殊胡起点"):
    return {"case_id": "%s-POS-01" % sid, "stage_id": sid, "anchor": anchor, "based_on": based,
            "kb_match": match, "kb_ref": "", "basis": basis}


def _rules(ctx, case):
    items: list = []
    gates._based_on_items(ctx, case, items)
    return {(i["rule"], i["status"]) for i in items}


def test_new_start_anchor_with_module_case_and_reason_passes():
    assert _rules(_Ctx(START), _case("S-NEW")) == set()


def test_new_start_anchor_empty_based_on_with_basis_passes():
    """无可用卡：允许空 based_on，Agent 自设计（req-coverage）。"""
    assert _rules(_Ctx(START), _case("S-NEW", based="", basis="无可用知识库卡，按阶自设计")) == set()


def test_new_start_anchor_requires_basis():
    got = _rules(_Ctx(START), _case("S-NEW", based="", basis=""))
    assert got == {("basis", "fail")}


def test_new_start_anchor_based_on_must_exist():
    assert _rules(_Ctx(START), _case("S-NEW", based="NOPE-01")) == {("based_on", "fail")}


def test_new_rejected_when_base_has_baseline():
    got = _rules(_Ctx(START, baseline={"case_id": "GD-X-001"}), _case("S-NEW"))
    assert got == {("kb_match", "fail")}


def test_waived_base_stage_allows_new_start():
    assert _rules(_Ctx(ON_BASE, waived={"OP-NJ-LOU-JIN"}), _case("S-X")) == set()


def test_active_base_stage_keeps_anchor_rule():
    assert _rules(_Ctx(ON_BASE), _case("S-X")) == {("based_on", "fail")}


def test_exact_start_anchor_rule_unchanged():
    got = _rules(_Ctx(START, baseline={"case_id": "GD-X-001"}), _case("S-NEW", match="exact"))
    assert ("based_on", "fail") in got


def test_non_anchor_rule_unchanged():
    assert _rules(_Ctx(START), _case("S-NEW", anchor=False, based="")) == {("based_on", "fail")}


def test_ctx_waived_reads_requirements_and_cases():
    ctx = object.__new__(gates.Ctx)
    ctx.by_id = {"A": {"status": "enabled"}, "B": {"status": "deferred"}}
    ctx.reqs = [{"status": "waived", "stage_ids": ["A"]}]
    ctx.cases = []
    assert ctx.waived("A") and ctx.waived("B")
    ctx.cases = [{"stage_id": "A"}]
    assert not ctx.waived("A")
