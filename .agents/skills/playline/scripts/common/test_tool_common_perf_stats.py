import importlib.util
import json
from pathlib import Path


def load_module():
    spec = importlib.util.spec_from_file_location("perf_stats", Path(__file__).with_name("tool-common-perf-stats.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_stage_inputs_and_stage_completion(tmp_path):
    module = load_module()
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    (runtime / "pipeline_timer.json").write_text(json.dumps({"finished": False, "stages": {"2": {"start": 5, "end": 15}}}), encoding="utf-8")
    manifest = tmp_path / "contract/runtime/run_manifest.yaml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("inputs:\n  spec_hash: abc\nartifacts:\n  file: digest\n", encoding="utf-8")
    timing = module._collect_stage_times(tmp_path, "2")
    assert timing["finished"] is True
    assert timing["stages"]["2"] == 10
    inputs = module._collect_inputs(tmp_path, {"phase": "checked"}, "2")
    assert inputs["spec_hash"] == "abc"
    assert inputs["artifact_hashes"] == {"file": "digest"}


def test_nested_token_metrics_and_missing_values(tmp_path):
    module = load_module()
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    data = {"records": [{"run_id": "run1", "tokens": {"status": "actual", "input": 0, "output": 4, "cache_read": 2}},
                        {"run_id": "run1", "tokens": {"status": "actual", "input": 3, "output": 1, "cache_read": 0}}]}
    (runtime / "agent_metrics.json").write_text(json.dumps(data), encoding="utf-8")
    result = module._collect_tokens(tmp_path, "run1", None, None, None)
    assert (result["input"], result["output"], result["cache_read"]) == (3, 5, 2)
    assert result["status"] == "actual"
    data["records"][1]["tokens"]["input"] = None
    (runtime / "agent_metrics.json").write_text(json.dumps(data), encoding="utf-8")
    assert module._collect_tokens(tmp_path, "run1", None, None, None)["status"] == "unavailable"
