#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pipeline-timer 的重置作用域契约：阶段 1 reset = 新一轮；其它阶段只清本阶段。"""

from __future__ import annotations

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

import importlib.util
import shutil
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location("pipeline_timer_scope", _HERE / "tool-common-pipeline-timer.py")
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)

MODULE = "__timer_scope_test__"


def _cleanup() -> None:
    shutil.rmtree(workspace_root() / "run" / MODULE, ignore_errors=True)


def test_stage1_reset_starts_new_run() -> None:
    _cleanup()
    try:
        _MOD.main(["start", "--module", MODULE, "--stage", "1", "--reset"])
        _MOD.main(["start", "--module", MODULE, "--stage", "1", "--step", "a"])
        _MOD.main(["end", "--module", MODULE, "--stage", "1", "--step", "a"])
        _MOD.main(["start", "--module", MODULE, "--stage", "3", "--reset"])
        _MOD.main(["start", "--module", MODULE, "--stage", "3", "--step", "b"])
        _MOD.main(["end", "--module", MODULE, "--stage", "3", "--step", "b"])

        # 新一轮：阶段 1 reset 必须清掉上一轮所有阶段
        _MOD.main(["start", "--module", MODULE, "--stage", "1", "--reset"])
        data = _MOD.load(_MOD.timer_path(MODULE))
        assert not (data.get("steps") or {}), data.get("steps")
        assert set((data.get("stages") or {})) <= {"1"}, data.get("stages")
    finally:
        _cleanup()


def test_later_stage_reset_keeps_stage1() -> None:
    _cleanup()
    try:
        _MOD.main(["start", "--module", MODULE, "--stage", "1", "--reset"])
        _MOD.main(["start", "--module", MODULE, "--stage", "1", "--step", "a"])
        _MOD.main(["end", "--module", MODULE, "--stage", "1", "--step", "a"])
        _MOD.main(["start", "--module", MODULE, "--stage", "3", "--reset"])
        data = _MOD.load(_MOD.timer_path(MODULE))
        assert "1/a" in (data.get("steps") or {}), data.get("steps")
    finally:
        _cleanup()


def test_restart_open_step_keeps_first_start(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(_MOD, "timer_path", lambda module: tmp_path / "runtime" / "pipeline_timer.json")
    monkeypatch.setattr(_MOD, "write_steps_md", lambda module, data: tmp_path / "runtime" / "step_timings.md")
    monkeypatch.setattr(_MOD.time, "time", lambda: 100.0)
    assert _MOD.main(["start", "--module", MODULE, "--stage", "2", "--step", "5-contract-gate-skill"]) == 0
    monkeypatch.setattr(_MOD.time, "time", lambda: 400.0)
    assert _MOD.main(["start", "--module", MODULE, "--stage", "2", "--step", "5-contract-gate-skill"]) == 0
    rec = _MOD.load(tmp_path / "runtime" / "pipeline_timer.json")["steps"]["2/5-contract-gate-skill"]
    assert rec["start"] == 100.0
    assert not rec.get("end")


def test_parallel_lane_start_keeps_other_lane_steps(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(_MOD, "timer_path", lambda module: tmp_path / "runtime" / "pipeline_timer.json")
    monkeypatch.setattr(_MOD, "write_steps_md", lambda module, data: tmp_path / "runtime" / "step_timings.md")
    monkeypatch.setattr(_MOD.flow_log, "stage_context", lambda *_a, **_k: {"stage_run_id": "server-run"})
    monkeypatch.setattr(_MOD.time, "time", lambda: 100.0)
    assert _MOD.main(["start", "--module", MODULE, "--stage", "4", "--lane", "server"]) == 0
    assert _MOD.main(["start", "--module", MODULE, "--stage", "4", "--step", "server-0-code-input-check-skill", "--lane", "server"]) == 0
    monkeypatch.setattr(_MOD.time, "time", lambda: 130.0)
    assert _MOD.main(["end", "--module", MODULE, "--stage", "4", "--step", "server-0-code-input-check-skill", "--lane", "server"]) == 0
    monkeypatch.setattr(_MOD.flow_log, "stage_context", lambda *_a, **_k: {"stage_run_id": "client-run"})
    monkeypatch.setattr(_MOD.time, "time", lambda: 200.0)
    assert _MOD.main(["start", "--module", MODULE, "--stage", "4", "--lane", "client"]) == 0
    data = _MOD.load(tmp_path / "runtime" / "pipeline_timer.json")
    assert "4/server-0-code-input-check-skill" in data["steps"]
    assert data["stages"]["4"]["start"] == 100.0
    assert data["stages"]["4"]["stage_run_ids"] == ["server-run", "client-run"]


def test_stage1_end_marks_pipeline_finished(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(_MOD, "timer_path", lambda module: tmp_path / "runtime" / "pipeline_timer.json")
    monkeypatch.setattr(_MOD, "write_steps_md", lambda module, data: tmp_path / "runtime" / "step_timings.md")
    monkeypatch.setattr(_MOD.time, "time", lambda: 100.0)
    assert _MOD.main(["start", "--module", MODULE, "--stage", "1", "--reset"]) == 0
    monkeypatch.setattr(_MOD.time, "time", lambda: 160.0)
    assert _MOD.main(["end", "--module", MODULE, "--stage", "1"]) == 0
    data = _MOD.load(tmp_path / "runtime" / "pipeline_timer.json")
    assert data["finished"] is True
    assert data["stages"]["1"]["end"] == 160.0
    monkeypatch.setattr(_MOD.time, "time", lambda: 200.0)
    assert _MOD.main(["end", "--module", MODULE, "--stage", "1"]) == 0
    again = _MOD.load(tmp_path / "runtime" / "pipeline_timer.json")
    assert again["stages"]["1"]["end"] == 160.0


def test_restart_finished_step_uses_new_start(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(_MOD, "timer_path", lambda module: tmp_path / "runtime" / "pipeline_timer.json")
    monkeypatch.setattr(_MOD, "write_steps_md", lambda module, data: tmp_path / "runtime" / "step_timings.md")
    monkeypatch.setattr(_MOD.time, "time", lambda: 100.0)
    assert _MOD.main(["start", "--module", MODULE, "--stage", "2", "--step", "4-contract-proto-skill"]) == 0
    monkeypatch.setattr(_MOD.time, "time", lambda: 160.0)
    assert _MOD.main(["end", "--module", MODULE, "--stage", "2", "--step", "4-contract-proto-skill"]) == 0
    monkeypatch.setattr(_MOD.time, "time", lambda: 200.0)
    assert _MOD.main(["start", "--module", MODULE, "--stage", "2", "--step", "4-contract-proto-skill"]) == 0
    rec = _MOD.load(tmp_path / "runtime" / "pipeline_timer.json")["steps"]["2/4-contract-proto-skill"]
    assert rec["start"] == 200.0
    assert not rec.get("end")


def test_arch_gate_step_stays_open_until_phase_gate_passes() -> None:
    _cleanup()
    try:
        _MOD.main(["start", "--module", MODULE, "--stage", "2", "--reset"])
        _MOD.main(["start", "--module", MODULE, "--stage", "2", "--step", "5-contract-gate-skill"])
        assert _MOD.main(["end", "--module", MODULE, "--stage", "2", "--step", "5-contract-gate-skill"]) == 1
        data = _MOD.load(_MOD.timer_path(MODULE))
        assert not (data["steps"]["2/5-contract-gate-skill"].get("end"))
        gate = workspace_root() / "run" / MODULE / "runtime" / "phase_gate"
        gate.mkdir(parents=True)
        (gate / "contract.json").write_text(
            '{"status":"fail","checks":[{"id":"proto-stage-gate","status":"fail"},{"id":"define-gate","status":"fail"}]}',
            encoding="utf-8")
        assert _MOD.main(["end", "--module", MODULE, "--stage", "2", "--step", "5-contract-gate-skill"]) == 1
        (gate / "contract.json").write_text('{"status":"pass","checks":[]}', encoding="utf-8")
        assert _MOD.main(["end", "--module", MODULE, "--stage", "2", "--step", "5-contract-gate-skill"]) == 0
        data = _MOD.load(_MOD.timer_path(MODULE))
        assert data["steps"]["2/5-contract-gate-skill"].get("end")
    finally:
        _cleanup()


if __name__ == "__main__":
    test_stage1_reset_starts_new_run()
    print("PASS stage1 reset = new run")
    test_later_stage_reset_keeps_stage1()
    print("PASS later reset keeps stage1")
    test_arch_gate_step_stays_open_until_phase_gate_passes()
    print("PASS arch gate step waits for phase gate")
