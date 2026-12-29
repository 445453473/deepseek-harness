#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pipeline-timer 的跨阶段保留契约：后阶段 --reset 不得抹掉前阶段步骤明细。"""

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
import json
import subprocess
import sys

_HERE = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location("pipeline_timer", _HERE / "tool-common-pipeline-timer.py")
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)

MODULE = "__timer_contract_test__"


def _cleanup() -> None:
    root = workspace_root() / "run" / MODULE
    shutil.rmtree(root, ignore_errors=True)
    shutil.rmtree(root.parent / "logs" / MODULE, ignore_errors=True)


def test_reset_keeps_other_stage_steps() -> None:
    _cleanup()
    try:
        assert _MOD.main(["start", "--module", MODULE, "--stage", "1", "--reset"]) == 0
        assert _MOD.main(["start", "--module", MODULE, "--stage", "1", "--step", "a"]) == 0
        assert _MOD.main(["end", "--module", MODULE, "--stage", "1", "--step", "a"]) == 0
        assert _MOD.main(["end", "--module", MODULE, "--stage", "1"]) == 0

        assert _MOD.main(["start", "--module", MODULE, "--stage", "3", "--reset"]) == 0
        data = _MOD.load(_MOD.timer_path(MODULE))
        steps = data.get("steps") or {}
        assert "1/a" in steps, steps
        assert steps["1/a"].get("end"), steps["1/a"]
        assert "stages" in data and "1" in data["stages"], data.get("stages")
    finally:
        _cleanup()


def test_reset_clears_same_stage_steps() -> None:
    _cleanup()
    try:
        _MOD.main(["start", "--module", MODULE, "--stage", "1", "--reset"])
        _MOD.main(["start", "--module", MODULE, "--stage", "1", "--step", "a"])
        _MOD.main(["end", "--module", MODULE, "--stage", "1", "--step", "a"])
        _MOD.main(["start", "--module", MODULE, "--stage", "1", "--reset"])
        data = _MOD.load(_MOD.timer_path(MODULE))
        assert "1/a" not in (data.get("steps") or {})
    finally:
        _cleanup()


def test_stage_start_keeps_origin_when_steps_exist(monkeypatch, tmp_path):
    monkeypatch.setattr(_MOD, "timer_path", lambda module: tmp_path / "runtime/timer.json")
    monkeypatch.setattr(_MOD, "steps_md_path", lambda module: tmp_path / "runtime/step_timings.md")
    now = {"t": 100.0}
    monkeypatch.setattr(_MOD.time, "time", lambda: now["t"])
    assert _MOD.main(["start", "--module", MODULE, "--stage", "4"]) == 0
    assert _MOD.main(["start", "--module", MODULE, "--stage", "4", "--step", "server-0"]) == 0
    now["t"] = 200.0
    assert _MOD.main(["start", "--module", MODULE, "--stage", "4"]) == 0
    data = _MOD.load(tmp_path / "runtime/timer.json")
    assert data["stages"]["4"]["start"] == 100.0
    assert "4/server-0" in data["steps"]


def test_cancelled_step_renders_interrupted(monkeypatch, tmp_path):
    monkeypatch.setattr(_MOD, "timer_path", lambda module: tmp_path / "runtime/timer.json")
    monkeypatch.setattr(_MOD, "steps_md_path", lambda module: tmp_path / "runtime/step_timings.md")
    now = {"t": 100.0}
    monkeypatch.setattr(_MOD.time, "time", lambda: now["t"])
    assert _MOD.main(["start", "--module", MODULE, "--stage", "4"]) == 0
    assert _MOD.main(["start", "--module", MODULE, "--stage", "4", "--step", "client-5"]) == 0
    now["t"] = 130.0
    assert _MOD.main(["cancel", "--module", MODULE, "--stage", "4", "--step", "client-5"]) == 0
    text = (tmp_path / "runtime/step_timings.md").read_text(encoding="utf-8")
    assert "已中断" in text
    assert "| 4 | client-5 | 完成 |" not in text


def test_restart_stage_uses_new_start_without_reset(monkeypatch, tmp_path):
    monkeypatch.setattr(_MOD, "timer_path", lambda module: tmp_path / "runtime/timer.json")
    monkeypatch.setattr(_MOD.time, "time", lambda: 100.0)
    _MOD.main(["start", "--module", MODULE, "--stage", "2"])
    monkeypatch.setattr(_MOD.time, "time", lambda: 200.0)
    _MOD.main(["start", "--module", MODULE, "--stage", "2"])
    assert _MOD.load(tmp_path / "runtime/timer.json")["stages"]["2"]["start"] == 200.0


def test_new_stage_run_does_not_keep_old_steps(monkeypatch, tmp_path):
    monkeypatch.setattr(_MOD, "repo_root", lambda: tmp_path)
    context = {"stage_run_id": "run1"}
    monkeypatch.setattr(_MOD.flow_log, "stage_context", lambda *args: context)
    _MOD.main(["start", "--module", "m", "--stage", "3"])
    _MOD.main(["start", "--module", "m", "--stage", "3", "--step", "old"])
    context["stage_run_id"] = "run2"
    _MOD.main(["start", "--module", "m", "--stage", "3"])
    assert "3/old" not in _MOD.load(_MOD.timer_path("m"))["steps"]


def test_valid_projection_does_not_scan_events(monkeypatch, tmp_path):
    monkeypatch.setattr(_MOD, "repo_root", lambda: tmp_path)
    _MOD.main(["start", "--module", "m", "--stage", "3", "--step", "first"])
    monkeypatch.setattr(_MOD.flow_log, "read_events", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("不应扫描日志")))
    assert "3/first" in _MOD.load(_MOD.timer_path("m"))["steps"]


def test_timer_completes_when_event_log_is_locked(monkeypatch, tmp_path):
    import threading
    import time
    monkeypatch.setattr(_MOD, "repo_root", lambda: tmp_path)
    _MOD.main(["start", "--module", "m", "--stage", "3"])
    module_dir = _MOD.timer_path("m").parent.parent
    pipeline = _MOD.flow_log.registered_pipeline(module_dir)
    ready = threading.Event()
    def hold():
        with _MOD.flow_log.locked(_MOD.flow_log._internal_dir(_MOD.flow_log.log_dir(module_dir, pipeline)) / ".events.lock"):
            ready.set()
            time.sleep(3)
    thread = threading.Thread(target=hold)
    thread.start()
    assert ready.wait(1)
    start = time.monotonic()
    assert _MOD.main(["start", "--module", "m", "--stage", "3", "--step", "next"]) == 0
    assert time.monotonic() - start < 2.5
    thread.join()
    assert "3/next" in _MOD.load(_MOD.timer_path("m"))["steps"]


def test_parallel_steps_do_not_lose_updates(tmp_path):
    root = tmp_path / "repo"
    common = root / "scripts/common"
    common.mkdir(parents=True)
    script = common / "tool-common-pipeline-timer.py"
    script.write_bytes((_HERE / "tool-common-pipeline-timer.py").read_bytes())
    (common / "flow_log.py").write_bytes((_HERE / "flow_log.py").read_bytes())
    jobs = [subprocess.Popen([sys.executable, str(script), "start", "--module", "m", "--stage", "3", "--step", "task-%s" % i], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) for i in range(12)]
    assert all(job.wait(timeout=30) == 0 for job in jobs)
    data = json.loads((root / "run/m/runtime/pipeline_timer.json").read_text(encoding="utf-8"))
    assert {"3/task-%s" % i for i in range(12)} <= set(data["steps"])


def test_timer_projection_recovers_from_event_snapshot(monkeypatch, tmp_path):
    monkeypatch.setattr(_MOD, "repo_root", lambda: tmp_path)
    args = ["start", "--module", "m", "--stage", "3", "--step", "client-a"]
    assert _MOD.main(args) == 0
    path = _MOD.timer_path("m")
    expected = json.loads(path.read_text(encoding="utf-8"))
    path.unlink()
    assert _MOD.load(path) == expected


def test_logging_failure_does_not_change_timer_behavior(monkeypatch, tmp_path):
    monkeypatch.setattr(_MOD, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(_MOD.flow_log, "emit", lambda *args, **kwargs: (_ for _ in ()).throw(OSError("日志不可写")))
    assert _MOD.main(["start", "--module", "m", "--stage", "3", "--step", "a"]) == 0
    assert _MOD.timer_path("m").is_file()


def test_timer_failure_then_recovery_preserves_latest_state(monkeypatch, tmp_path):
    monkeypatch.setattr(_MOD, "repo_root", lambda: tmp_path)
    assert _MOD.main(["start", "--module", "m", "--stage", "3", "--step", "first"]) == 0
    original = _MOD.flow_log.emit
    monkeypatch.setattr(_MOD.flow_log, "emit", lambda *args, **kwargs: (_ for _ in ()).throw(OSError("日志不可写")))
    assert _MOD.main(["start", "--module", "m", "--stage", "3", "--step", "second"]) == 0
    monkeypatch.setattr(_MOD.flow_log, "emit", original)
    assert _MOD.main(["end", "--module", "m", "--stage", "3", "--step", "second"]) == 0
    data = _MOD.load(_MOD.timer_path("m"))
    assert "3/first" in data["steps"]
    assert data["steps"]["3/second"].get("end")


def test_lane_gate_ignores_other_lane_running(monkeypatch, tmp_path):
    monkeypatch.setattr(_MOD, "timer_path", lambda module: tmp_path / "runtime/timer.json")
    monkeypatch.setattr(_MOD, "steps_md_path", lambda module: tmp_path / "steps.md")
    _MOD.main(["start", "--module", "m", "--stage", "3", "--step", "client-a"])
    _MOD.main(["end", "--module", "m", "--stage", "3", "--step", "client-a"])
    _MOD.main(["start", "--module", "m", "--stage", "3", "--step", "server-b"])
    assert _MOD.main(["gate", "--module", "m", "--stage", "3", "--lane", "client"]) == 0
    assert _MOD.main(["gate", "--module", "m", "--stage", "3", "--lane", "server"]) == 1


def test_gate_ignores_old_steps_before_current_stage_run(monkeypatch, tmp_path):
    monkeypatch.setattr(_MOD, "repo_root", lambda: tmp_path)
    context = {"stage_run_id": "new-run"}
    monkeypatch.setattr(_MOD.flow_log, "stage_context", lambda *args: context)
    monkeypatch.setattr(_MOD.time, "time", lambda: 100.0)
    _MOD.main(["start", "--module", "m", "--stage", "3"])
    _MOD.main(["start", "--module", "m", "--stage", "3", "--step", "old"])
    monkeypatch.setattr(_MOD.time, "time", lambda: 200.0)
    context["stage_run_id"] = "newer-run"
    _MOD.main(["start", "--module", "m", "--stage", "3", "--step", "current"])
    path = _MOD.timer_path("m")
    data = _MOD.load(path)
    data["stages"]["3"]["start"] = 150.0
    _MOD.save(path, data)
    _MOD.main(["end", "--module", "m", "--stage", "3", "--step", "current"])
    assert _MOD.main(["gate", "--module", "m", "--stage", "3"]) == 0


def test_gate_passes_when_stage_has_no_step_rows(monkeypatch, tmp_path):
    monkeypatch.setattr(_MOD, "timer_path", lambda module: tmp_path / "runtime/timer.json")
    monkeypatch.setattr(_MOD, "steps_md_path", lambda module: tmp_path / "steps.md")
    assert _MOD.main(["gate", "--module", "m", "--stage", "3"]) == 0


def test_failed_step_cannot_pass_timer_gate(monkeypatch, tmp_path):
    monkeypatch.setattr(_MOD, "timer_path", lambda module: tmp_path / "runtime/timer.json")
    monkeypatch.setattr(_MOD, "steps_md_path", lambda module: tmp_path / "steps.md")
    _MOD.main(["start", "--module", "m", "--stage", "3", "--step", "client-a"])
    _MOD.main(["cancel", "--module", "m", "--stage", "3", "--step", "client-a"])
    assert _MOD.main(["gate", "--module", "m", "--stage", "3", "--lane", "client"]) == 1


def test_missing_start_does_not_record_zero_and_next_start_closes_previous(monkeypatch, tmp_path):
    monkeypatch.setattr(_MOD, "repo_root", lambda: tmp_path)
    clock = {"now": 1000.0}
    monkeypatch.setattr(_MOD.time, "time", lambda: clock["now"])
    assert _MOD.main(["start", "--module", "m", "--stage", "2", "--step", "scaffold"]) == 0
    clock["now"] = 1600.0
    assert _MOD.main(["end", "--module", "m", "--stage", "2", "--step", "other"]) == 1
    steps = _MOD.load(_MOD.timer_path("m"))["steps"]
    assert "2/other" not in steps
    assert steps["2/scaffold"]["end"] == 1600.0
    clock["now"] = 1601.0
    assert _MOD.main(["start", "--module", "m", "--stage", "2", "--step", "proto"]) == 0
    steps = _MOD.load(_MOD.timer_path("m"))["steps"]
    assert steps["2/proto"]["start"] == 1601.0
    assert "end" not in steps["2/proto"]
    clock["now"] = 1900.0
    assert _MOD.main(["start", "--module", "m", "--stage", "2", "--step", "gate"]) == 0
    steps = _MOD.load(_MOD.timer_path("m"))["steps"]
    assert steps["2/proto"]["end"] == 1900.0
    assert steps["2/gate"]["start"] == 1900.0


def test_provisional_check_only_allows_own_running_step(monkeypatch, tmp_path):
    monkeypatch.setattr(_MOD, "timer_path", lambda module: tmp_path / "runtime/timer.json")
    monkeypatch.setattr(_MOD, "steps_md_path", lambda module: tmp_path / "steps.md")
    step = "client-7-blueprint-client-check-skill"
    _MOD.main(["start", "--module", "m", "--stage", "3", "--step", step])
    gate = ["gate", "--module", "m", "--stage", "3", "--lane", "client"]
    assert _MOD.main(gate) == 1
    assert _MOD.main(gate + ["--provisional-step", step]) == 0
    _MOD.main(["start", "--module", "m", "--stage", "3", "--step", "client-other"])
    assert _MOD.main(gate + ["--provisional-step", step]) == 1


if __name__ == "__main__":
    test_reset_keeps_other_stage_steps()
    print("PASS reset keeps other stages")
    test_reset_clears_same_stage_steps()
    print("PASS reset clears same stage")
