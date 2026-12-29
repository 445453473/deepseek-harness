#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stage-gate 契约测试：按清单跑、汇总、失败传播。"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml
import flow_log

SCRIPT = Path(__file__).with_name("tool-common-stage-gate.py")


def _fake(dir_: Path, name: str, code: int) -> Path:
    p = dir_ / name
    p.write_text("import sys\nsys.exit(%d)\n" % code, encoding="utf-8")
    return p


def _manifest(dir_: Path, rows: list[dict]) -> Path:
    p = dir_ / "gate.yaml"
    p.write_text(yaml.safe_dump({"groups": {"g1": rows}}), encoding="utf-8")
    return p


def _run(manifest: Path, module: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--manifest", str(manifest), "--group", "g1",
         "--module-dir", str(module)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def test_all_pass() -> None:
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        m = _manifest(root, [{"name": "a", "script": str(_fake(root, "a.py", 0))},
                             {"name": "b", "script": str(_fake(root, "b.py", 0))}])
        r = _run(m, root / "mod")
        assert r.returncode == 0, r.stdout + r.stderr
        report = root / "mod" / "runtime" / "gate_g1.md"
        assert report.is_file()
        print("PASS all pass")


def test_failure_propagates() -> None:
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        m = _manifest(root, [{"name": "a", "script": str(_fake(root, "a.py", 0))},
                             {"name": "b", "script": str(_fake(root, "b.py", 1))}])
        r = _run(m, root / "mod")
        assert r.returncode == 1
        assert "失败 b" in r.stdout
        print("PASS failure propagates")


def test_missing_script_reported() -> None:
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        m = _manifest(root, [{"name": "x", "script": str(root / "nope.py")}])
        r = _run(m, root / "mod")
        assert r.returncode == 1
        assert "MISS" in r.stdout or "失败 x" in r.stdout
        print("PASS missing script")


def test_script_execution_and_known_access_are_logged() -> None:
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        module = root / "mod"
        pipeline = flow_log.start_pipeline(module)
        stage = flow_log.start_stage(module, pipeline, "blueprint", "server")
        parent = flow_log.start_task(module, pipeline, stage, "server", "main", "父任务")
        script = root / "child.py"
        script.write_text("print('child-output')\n", encoding="utf-8")
        manifest = _manifest(root, [{"name": "a", "script": str(script)}])
        env = {**os.environ, "XC_FLOW_MODULE_DIR": str(module), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "blueprint", "XC_FLOW_LANE": "server", "XC_FLOW_TASK_ID": parent}
        proc = subprocess.run([sys.executable, str(SCRIPT), "--manifest", str(manifest), "--group", "g1", "--module-dir", str(module)],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
        assert proc.returncode == 0, proc.stderr
        rows, errors = flow_log.read_events(module, pipeline)
        assert not errors
        child = next(row for row in rows if row.get("event") == "task.started" and row.get("runner") == "script")
        assert child["parent_task_id"] == parent
        assert any(row.get("event") == "script.finished" and row.get("task_id") == child["task_id"] and row.get("exit_code") == 0 for row in rows)
        assert any(row.get("event") == "access.finished" and row.get("path") == str(manifest) and row.get("operation") == "read" for row in rows)
        assert any(row.get("event") == "access.finished" and row.get("operation") == "write" and str(row.get("path")).endswith("gate_g1.md") for row in rows)
        assert "child-output" in flow_log.read_task_output(module, pipeline, child["task_id"], "stdout")


def test_logging_errors_do_not_change_gate_result(monkeypatch, tmp_path) -> None:
    import importlib.util
    spec = importlib.util.spec_from_file_location("stage_gate_logging_failure", SCRIPT)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    manifest = _manifest(tmp_path, [{"name": "a", "script": str(_fake(tmp_path, "a.py", 0))}])
    monkeypatch.setattr(flow_log, "environment_context", lambda _: {"XC_FLOW_MODULE_DIR": str(tmp_path / "mod"),
                        "XC_FLOW_PIPELINE_ID": "p", "XC_FLOW_STAGE_RUN_ID": "s", "XC_FLOW_STAGE": "blueprint", "XC_FLOW_LANE": "server"})
    monkeypatch.setattr(flow_log, "emit", lambda *args, **kwargs: (_ for _ in ()).throw(OSError("日志不可写")))
    assert gate.main(["--manifest", str(manifest), "--group", "g1", "--module-dir", str(tmp_path / "mod")]) == 0


def test_phase_gate_subprocess_records_result_without_changing_return(monkeypatch, tmp_path) -> None:
    import importlib.util
    spec = importlib.util.spec_from_file_location("phase_gate_script_log", SCRIPT.with_name("tool-common-phase-gate.py"))
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    module = tmp_path / "mod"
    pipeline = flow_log.start_pipeline(module)
    stage = flow_log.start_stage(module, pipeline, "blueprint", "server")
    parent = flow_log.start_task(module, pipeline, stage, "server", "main", "父任务")
    for key, value in {"XC_FLOW_MODULE_DIR": str(module), "XC_FLOW_PIPELINE_ID": pipeline,
                       "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "blueprint", "XC_FLOW_LANE": "server", "XC_FLOW_TASK_ID": parent}.items():
        monkeypatch.setenv(key, value)
    script = _fake(tmp_path, "phase-child.py", 7)
    rc, out, err = gate.run_cmd([sys.executable, str(script)], tmp_path, 30)
    assert (rc, out, err) == (7, "", "")
    rows, errors = flow_log.read_events(module, pipeline)
    assert not errors
    assert any(row.get("event") == "script.finished" and row.get("exit_code") == 7 for row in rows)


def test_phase_gate_subprocess_uses_utf8_even_with_gbk_environment(monkeypatch, tmp_path) -> None:
    import importlib.util
    spec = importlib.util.spec_from_file_location("phase_gate_encoding", SCRIPT.with_name("tool-common-phase-gate.py"))
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    monkeypatch.setenv("PYTHONIOENCODING", "gbk")
    monkeypatch.setenv("PYTHONUTF8", "0")
    script = tmp_path / "check.py"
    script.write_text("print('缺详设')\n", encoding="utf-8")
    rc, out, err = gate.run_cmd([sys.executable, str(script)], tmp_path, 30)
    assert rc == 0
    assert out.strip() == "缺详设"
    assert err == ""


def test_phase_gate_glob_records_actual_pattern_and_count(monkeypatch, tmp_path) -> None:
    import importlib.util
    spec = importlib.util.spec_from_file_location("phase_gate_glob_log", SCRIPT.with_name("tool-common-phase-gate.py"))
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    module = tmp_path / "mod"
    pipeline = flow_log.start_pipeline(module)
    stage = flow_log.start_stage(module, pipeline, "blueprint", "server")
    for key, value in {"XC_FLOW_MODULE_DIR": str(module), "XC_FLOW_PIPELINE_ID": pipeline,
                       "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "blueprint", "XC_FLOW_LANE": "server"}.items():
        monkeypatch.setenv(key, value)
    (tmp_path / "x.md").write_text("内容", encoding="utf-8")
    assert gate.newest_mtime(["{repo}/*.md"], tmp_path) is not None
    rows, errors = flow_log.read_events(module, pipeline)
    assert not errors
    event = next(row for row in rows if row.get("event") == "access.finished" and row.get("operation") == "glob")
    assert event["result_count"] == 1
    assert event["pattern"].endswith("*.md")


if __name__ == "__main__":
    test_all_pass()
    test_failure_propagates()
    test_missing_script_reported()
