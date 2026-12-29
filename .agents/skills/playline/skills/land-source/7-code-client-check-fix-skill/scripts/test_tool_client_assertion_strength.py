# -*- coding: utf-8 -*-
"""断言覆盖口径与强度画像回归：默认只报告、严格模式阻断、直方图正确。"""
from __future__ import annotations

import importlib.util
from pathlib import Path

PATH = Path(__file__).resolve().with_name("tool-client-assertion-check.py")
_SPEC = importlib.util.spec_from_file_location("tool_client_assertion_check", PATH)
A = importlib.util.module_from_spec(_SPEC)
assert _SPEC and _SPEC.loader
_SPEC.loader.exec_module(A)

PLAN = {
    "s.add": {"change": "add", "stages": ["ST-001"]},
    "s.mod": {"change": "modify", "stages": ["ST-001"]},
    "s.old": {"change": "override-baseline", "stages": ["ST-002"]},
    "s.none": {"change": "no-change-baseline", "stages": ["ST-002"]},
    "s.silent": {"change": "delete", "stages": ["ST-003"]},
}


def test_substring_and_existence_do_not_block():
    assert A._blocks("token_contains", "missing=name") is False
    assert A._blocks("not_contains", "hit=zhuangSeat、1") is False
    assert A._blocks("preserve_baseline", "missing=fans") is False
    assert A._blocks("symbol_exists", "target_missing") is False
    assert A._blocks("member_exists", "target_missing") is False
    assert A._blocks("value_equals", "actual=清七对") is True
    assert A._blocks("call_edge", "missing=Foo.apply") is True
    assert A._blocks("field_write", "assignment-missing") is True
    assert A._blocks("token_contains", "unstructured") is False


def test_default_is_report_only_for_new_rules():
    by_target = {"s.add": ["symbol_exists"], "s.mod": ["symbol_exists"]}
    findings, _strength = A._coverage_findings(by_target, PLAN, contract_version=1)
    weak = {f["target"]: f["blocking"] for f in findings if f["kind"] == "assertion_too_weak"}
    assert weak["s.add"] is False
    assert weak["s.mod"] is False
    missing = [f for f in findings if f["kind"] == "assertion_missing_for_symbol"]
    assert {f["target"] for f in missing} == {"s.old", "s.silent"}
    assert all(f["blocking"] is False for f in missing)


def test_strict_coverage_turns_blocking_on():
    by_target = {"s.add": ["symbol_exists"]}
    findings, _strength = A._coverage_findings(by_target, PLAN, contract_version=1,
                                              strict_coverage=True)
    blocking = {f["target"] for f in findings if f["blocking"]}
    assert "s.add" in blocking
    assert {"s.old", "s.silent"} <= {f["target"] for f in findings if f["blocking"]}


def test_member_exists_counts_as_existence_only():
    _findings, strength = A._coverage_findings({"s.add": ["member_exists"]}, PLAN, 1)
    assert strength["existence_only"] == ["s.add"]


def test_no_change_symbols_are_not_required():
    _findings, strength = A._coverage_findings({}, PLAN, 1)
    assert strength["required_targets"] == 4          # add/modify/override/delete
    assert "s.none" not in strength["no_assertion"]


def test_strength_histogram_and_ratios():
    by_target = {
        "s.add": ["symbol_exists", "value_equals"],
        "s.mod": ["symbol_exists"],
        "s.old": ["field_write"],
    }
    _findings, strength = A._coverage_findings(by_target, PLAN, 1)
    assert strength["required_targets"] == 4
    assert strength["covered_targets"] == 3
    assert strength["no_assertion"] == ["s.silent"]
    assert strength["existence_only"] == ["s.mod"]
    assert strength["coverage_ratio"] == 0.75
    assert strength["strict_ratio"] == 0.5
    assert strength["by_kind"] == {"field_write": 1, "symbol_exists": 2, "value_equals": 1}
    assert strength["existence_ratio"] == 0.5
    assert strength["by_stage"]["ST-001"] == {"targets": 2, "assertions": 3, "existence_only": 1}
    assert strength["by_stage"]["ST-002"]["targets"] == 1


def test_unknown_stage_falls_back():
    plan = {"x": {"change": "add"}}
    _findings, strength = A._coverage_findings({"x": ["token_contains"]}, plan, 1)
    assert "unknown" in strength["by_stage"]


def test_strength_report_written(tmp_path):
    target = tmp_path / "client_assertion_strength.json"
    A._write_strength(target, A._coverage_findings({}, PLAN, 1)[1])
    import json
    data = json.loads(target.read_text(encoding="utf-8"))
    assert data["version"] == 1
    assert data["required_targets"] == 4
    md = target.with_suffix(".md")
    assert md.is_file()
    assert "断言强度报告" in md.read_text(encoding="utf-8")
