import importlib.util
import json
import sys
from pathlib import Path


def load_module():
    path = Path(__file__).with_name("tool-common-rework-report.py")
    spec = importlib.util.spec_from_file_location("rework_report", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_collect_events_filters_stage_and_time(tmp_path):
    module = load_module()
    events = [
        {"ts": 10, "stage": "2", "kind": "gate", "name": "本阶段"},
        {"ts": 10, "stage": "1", "kind": "patch", "name": "其他阶段"},
        {"ts": 20, "stage": "2", "kind": "patch", "name": "窗口外"},
        {"ts": 10, "kind": "patch", "name": "无阶段"},
    ]
    (tmp_path / "rework_events.jsonl").write_text(
        "\n".join(json.dumps(event, ensure_ascii=False) for event in events), encoding="utf-8"
    )
    result = module.collect_events(tmp_path, (5, 15), "2")
    assert result["total"] == 1
    assert [event["name"] for event in result["gate"]] == ["本阶段"]
    (tmp_path / "pipeline_timer.json").write_text('{"pipeline_start": 12}', encoding="utf-8")
    result = module.collect_events(tmp_path, (5, 15), "2")
    assert result["total"] == 0


def test_collect_gaps_ignores_empty_redispatch(tmp_path):
    module = load_module()
    stage = tmp_path / "3-design"
    gap = stage / "runtime" / "client_check_gaps.md"
    gap.parent.mkdir(parents=True)
    gap.write_text("# 报告\n\n- 结论：无缺口\n\nREDISPATCH: 空\n", encoding="utf-8")
    assert module.collect_gaps(stage, "client")["redispatch"] == 0
    gap.write_text("# 报告\n\n- 缺口一行\n\nREDISPATCH: client-cmd\n", encoding="utf-8")
    assert module.collect_gaps(stage, "client")["redispatch"] == 1


def test_repair_chains_report_missing_phases_and_identity_without_inference():
    module = load_module()
    chains = module.repair_chains([
        {"repair_id": "a", "owner": "data", "phase": "trigger", "run_id": ""},
        {"repair_id": "b", "owner": "step", "phase": "trigger", "run_id": "r"},
        {"repair_id": "b", "phase": "execute", "run_id": "r", "round": 1},
        {"repair_id": "b", "phase": "recheck", "run_id": "r", "round": 1},
    ])
    assert chains[0]["missing"] == ["execute", "recheck", "run_id"]
    assert chains[0]["rounds"] == []
    assert chains[1]["missing"] == []
    assert chains[1]["rounds"] == [1]


def test_round_counts_only_identified_gate_events_per_run_and_owner():
    module = load_module()
    events = [
        {"kind": "note", "owner": "same", "run_id": "r1", "phase": "trigger"},
        {"kind": "note", "owner": "same", "run_id": "r1", "phase": "trigger"},
        {"kind": "gate", "owner": "same", "run_id": "r1", "phase": "execute"},
        {"kind": "gate", "owner": "same", "run_id": "r2", "phase": "execute"},
        {"kind": "gate", "owner": "same", "run_id": "", "phase": "execute"},
    ]
    assert module.round_counts(events) == {"r1:same": 1, "r2:same": 1}


def test_repair_chains_report_missing_phase_for_each_recorded_round():
    module = load_module()
    chains = module.repair_chains([
        {"repair_id": "a", "owner": "data", "phase": "trigger", "run_id": "r"},
        {"repair_id": "a", "phase": "execute", "run_id": "r", "round": 1},
        {"repair_id": "a", "phase": "recheck", "run_id": "r", "round": 1},
        {"repair_id": "a", "phase": "execute", "run_id": "r", "round": 2},
    ])
    assert chains[0]["rounds"] == [1, 2]
    assert chains[0]["missing"] == ["第2轮:recheck"]


def test_stdout_discloses_unrecorded_rework(tmp_path, monkeypatch, capsys):
    module = load_module()
    monkeypatch.setattr(module, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(sys, "argv", ["report", "--module", "test", "--stage", "2"])
    assert module.main() == 0
    output = capsys.readouterr().out
    assert "已记录返修 0" in output
    assert "未记录的派发与返修无法统计" in output


def test_gate_event_requires_identity(tmp_path, monkeypatch):
    path = Path(__file__).with_name("tool-common-rework-event.py")
    spec = importlib.util.spec_from_file_location("rework_event", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(sys, "argv", ["event", "--module", "1", "--stage", "3", "--kind", "gate", "--name", "a"])
    assert module.main() == 2
    assert not (tmp_path / "xtemp/1/runtime/rework_events.jsonl").exists()


def test_gate_event_limit_does_not_count_other_runs(tmp_path, monkeypatch):
    path = Path(__file__).with_name("tool-common-rework-event.py")
    spec = importlib.util.spec_from_file_location("rework_event_limit", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "repo_root", lambda: tmp_path)
    args = ["event", "--module", "1", "--stage", "3", "--kind", "gate", "--name", "a",
            "--owner", "a/root", "--run-id", "r1", "--limit", "1"]
    monkeypatch.setattr(sys, "argv", args)
    assert module.main() == 0
    assert module.main() == 1
    monkeypatch.setattr(sys, "argv", args[:-4] + ["--run-id", "r2", "--limit", "1"])
    assert module.main() == 0
