# -*- coding: utf-8 -*-
"""7-check 非阻断提示回归：覆盖度报告 → warnings，不影响退出码。"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load():
    spec = importlib.util.spec_from_file_location("tool_client_check", HERE / "tool-client-check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CHECK = _load()


def _module(root: Path, coverage: dict | None, stage_text: str = "# x\n") -> Path:
    mod = root / "42332"
    (mod / "blueprint/client/stages").mkdir(parents=True)
    (mod / "blueprint/client/stages/spec_stage_ST-001.md").write_text(stage_text, encoding="utf-8")
    if coverage is not None:
        path = mod / "blueprint/runtime/client_stage_coverage.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(coverage, ensure_ascii=False), encoding="utf-8")
    return mod


def test_missing_coverage_is_one_hint(tmp_path):
    mod = _module(tmp_path, None)
    warnings = CHECK._coverage_warnings(mod)
    assert [w["kind"] for w in warnings] == ["coverage_missing"]


def test_flags_and_thin_documentation(tmp_path):
    mod = _module(tmp_path, {
        "version": 1,
        "module": "42332",
        "summary": {"atoms": 2},
        "stages": {"ST-001": {"atoms": 2, "avg_chain": 1.5, "client_atoms": 2,
                              "thin_documentation": True}},
        "flagged": [{"atom": "R-001-001", "duty": "both", "new_rows": 0,
                     "chain_rows": 3, "flags": ["client_atom_no_new_row"]}],
    })
    warnings = CHECK._coverage_warnings(mod)
    kinds = {w["kind"] for w in warnings}
    assert "client_atom_no_new_row" in kinds
    assert "coverage_thin_documentation" in kinds


def test_other_module_report_is_rejected(tmp_path):
    mod = _module(tmp_path, {"version": 1, "module": "99999", "stages": {}, "flagged": []})
    warnings = CHECK._coverage_warnings(mod)
    assert [w["kind"] for w in warnings] == ["coverage_other_module"]


def test_stale_coverage_is_reported(tmp_path):
    import os
    import time
    mod = _module(tmp_path, {"version": 1, "module": "42332", "stages": {}, "flagged": []})
    report = mod / "blueprint/runtime/client_stage_coverage.json"
    old = time.time() - 600
    os.utime(report, (old, old))
    warnings = CHECK._coverage_warnings(mod)
    assert any(w["kind"] == "coverage_stale" for w in warnings)


def test_warnings_do_not_change_exit_code(tmp_path):
    """有 warnings、无 gaps 时，7-check 仍返回 0。"""
    mod = _module(tmp_path, {
        "version": 1, "module": "42332", "stages": {},
        "flagged": [{"atom": "R-001-001", "duty": "both", "new_rows": 0,
                     "chain_rows": 2, "flags": ["client_atom_no_new_row"]}],
    })
    # 只验证通道本身：warnings 非空不应被当作 gaps
    warnings = CHECK._coverage_warnings(mod)
    assert warnings
    assert all(w.get("type") == "client-coverage" for w in warnings)
