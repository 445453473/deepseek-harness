# -*- coding: utf-8 -*-
"""返工埋点契约测试：默认按 run 计数、--across-runs 跨运行累计，及人工跨阶段回修闭环。

隔离集成用例只在 tmp 目录模拟：上游 blueprint 产物改动 → land-source check-lane 判失效
→ 登记回修链 → blueprint 重交（新 run）→ land-source 仍须重新校验 → 续跑后通过。
不读写真实 run / 游戏产物。
"""
from __future__ import annotations

import importlib.util
import json
import multiprocessing
import sys
from pathlib import Path

import path_guard
from stage_snapshot import snapshot

_HERE = Path(__file__).resolve().parent


def _load(filename: str, name: str):
    spec = importlib.util.spec_from_file_location(name, _HERE / filename)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def _event_process(script_path: str, root: str, argv: list[str], queue) -> None:
    here = str(Path(script_path).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    spec = importlib.util.spec_from_file_location("rework_event_mp", script_path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    module.repo_root = lambda: Path(root)
    sys.argv = ["event"] + argv
    try:
        code = module.main()
    except SystemExit as exc:
        code = exc.code
    queue.put(int(code))


ReworkEvent = _load("tool-common-rework-event.py", "rework_event_contract")
CheckLane = _load("tool-common-check-lane.py", "check_lane_contract")

GATE = ["--module", "1", "--stage", "3", "--kind", "gate", "--name", "a"]


def _run_event(monkeypatch, repo: Path, argv: list[str]) -> int:
    monkeypatch.setattr(ReworkEvent, "repo_root", lambda: repo)
    monkeypatch.setattr(sys, "argv", ["event"] + argv)
    return ReworkEvent.main()


def test_default_limit_still_counts_per_run(tmp_path, monkeypatch):
    args = GATE + ["--owner", "a/root", "--run-id", "r1", "--limit", "2"]
    assert _run_event(monkeypatch, tmp_path, args) == 0
    assert _run_event(monkeypatch, tmp_path, args) == 0
    assert _run_event(monkeypatch, tmp_path, args) == 1
    other = GATE + ["--owner", "a/root", "--run-id", "r2", "--limit", "2"]
    assert _run_event(monkeypatch, tmp_path, other) == 0


def test_across_runs_accumulates_and_rejects_at_limit(tmp_path, monkeypatch):
    base = GATE + ["--owner", "a/root", "--across-runs", "--limit", "2"]
    assert _run_event(monkeypatch, tmp_path, base + ["--run-id", "r1"]) == 0
    assert _run_event(monkeypatch, tmp_path, base + ["--run-id", "r2"]) == 0
    assert _run_event(monkeypatch, tmp_path, base + ["--run-id", "r3"]) == 1


def test_across_runs_does_not_merge_different_owner(tmp_path, monkeypatch):
    base = GATE + ["--across-runs", "--limit", "1"]
    assert _run_event(monkeypatch, tmp_path, base + ["--owner", "A", "--run-id", "r1"]) == 0
    assert _run_event(monkeypatch, tmp_path, base + ["--owner", "A", "--run-id", "r2"]) == 1
    assert _run_event(monkeypatch, tmp_path, base + ["--owner", "B", "--run-id", "r3"]) == 0


def test_concurrent_across_runs_limit_is_atomic(tmp_path):
    script = str(_HERE / "tool-common-rework-event.py")
    queue = multiprocessing.Queue()
    base = ["--module", "m", "--stage", "3", "--kind", "gate", "--name", "复检",
            "--across-runs", "--limit", "2"]
    jobs = [multiprocessing.Process(target=_event_process,
                                    args=(script, str(tmp_path), base + ["--owner", "same", "--run-id", "r%d" % i], queue))
            for i in range(4)]
    for job in jobs: job.start()
    for job in jobs: job.join(); assert job.exitcode == 0
    codes = sorted(queue.get(timeout=10) for _ in jobs)
    assert codes == [0, 0, 1, 1]
    path = tmp_path / "run/m/runtime/rework_events.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    gates = [r for r in rows if r.get("kind") == "gate" and r.get("owner") == "same"]
    assert len(gates) == 2


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _write_lane_done(module: Path, stage: str, lane: str, run_id: str) -> None:
    snap = snapshot(module, stage, lane)
    _write_json(module / "runtime/lane_done" / ("%s.%s.json" % (stage, lane)), {
        "version": 2, "stage": stage, "lane": lane, "status": "pass", "gate_passed": True,
        "run_id": run_id, "clean_event_id": "", "at": 1,
        "inputs_snapshot": snap["inputs"], "artifacts_snapshot": snap["artifacts"]})


def _setup_module(root: Path) -> tuple[Path, Path]:
    run = root / "run"
    module = run / "42324"
    (module / "blueprint/server").mkdir(parents=True)
    (module / "blueprint/server/dd_data.md").write_text("# dd\n", encoding="utf-8")
    (module / "change.yaml").write_text('game_info:\n  game_id: "42324"\n', encoding="utf-8")
    runs = module / "runtime/stage_runs"
    runs.mkdir(parents=True)
    _write_json(runs / "blueprint.start.json", {"run_id": "d1", "lane": "server"})
    _write_json(runs / "land-source.start.json", {"run_id": "c1", "lane": "server"})
    _write_lane_done(module, "land-source", "server", "c1")
    return run, module


def _check_lane(monkeypatch, run: Path, module: Path) -> int:
    monkeypatch.setattr(path_guard, "XTEMP_DIR", run)
    monkeypatch.setattr(CheckLane, "read_change", lambda: ("42324", "", ""))
    return CheckLane.main(["--stage", "land-source", "--lane", "server", "--module", "42324",
                           "--module-dir", str(module)])


def test_cross_stage_rework_invalidates_and_requires_reverify(tmp_path, monkeypatch):
    run, module = _setup_module(tmp_path)
    assert _check_lane(monkeypatch, run, module) == 0

    (module / "blueprint/server/dd_data.md").write_text("# changed\n", encoding="utf-8")
    assert _check_lane(monkeypatch, run, module) != 0

    chain = ["--module", "42324", "--stage", "4", "--kind", "note",
             "--repair-id", "R1", "--owner", "land-source:server"]
    assert _run_event(monkeypatch, tmp_path, chain + ["--phase", "trigger",
                       "--name", "land-source 失效", "--run-id", "c1"]) == 0
    assert _run_event(monkeypatch, tmp_path, chain + ["--phase", "execute",
                       "--name", "改上游 blueprint", "--run-id", "d2",
                       "--file", "blueprint/server/dd_data.md"]) == 0
    assert _run_event(monkeypatch, tmp_path, chain + ["--phase", "recheck",
                       "--name", "land-source 复检", "--run-id", "c2"]) == 0

    runs = module / "runtime/stage_runs"
    _write_json(runs / "blueprint.start.json", {"run_id": "d2", "lane": "server"})
    _write_lane_done(module, "blueprint", "server", "d2")
    assert _check_lane(monkeypatch, run, module) != 0

    _write_json(runs / "land-source.start.json", {"run_id": "c2", "lane": "server"})
    _write_lane_done(module, "land-source", "server", "c2")
    assert _check_lane(monkeypatch, run, module) == 0

    rows = [json.loads(line) for line in
            (module / "runtime/rework_events.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()]
    phases = {row.get("phase") for row in rows if row.get("repair_id") == "R1"}
    assert phases == {"trigger", "execute", "recheck"}

    gate = ["--module", "42324", "--stage", "4", "--kind", "gate", "--name", "复检",
            "--across-runs", "--limit", "2"]
    assert _run_event(monkeypatch, tmp_path, gate + ["--owner", "G", "--run-id", "d1"]) == 0
    assert _run_event(monkeypatch, tmp_path, gate + ["--owner", "G", "--run-id", "c2"]) == 0
    assert _run_event(monkeypatch, tmp_path, gate + ["--owner", "G", "--run-id", "d2"]) == 1
    assert _run_event(monkeypatch, tmp_path, gate + ["--owner", "H", "--run-id", "d3"]) == 0
