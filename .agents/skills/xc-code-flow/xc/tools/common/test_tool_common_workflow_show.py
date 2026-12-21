import importlib.util
from pathlib import Path


def test_task_details_uses_exact_id_and_reports_missing():
    path = Path(__file__).with_name("tool-common-workflow-show.py")
    spec = importlib.util.spec_from_file_location("workflow_show_details", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    agents = [{"id": "r:1", "label": "data", "status": "error", "durationMs": 1500,
               "sessionId": "s1", "error": "失败"},
              {"id": "r:2", "label": "data", "status": "running"}]
    journal = {"entries": {"r:1": {"result": "返回", "attempt": 2},
                           "r:2": {"result": "另一个"}}}
    rows = mod.task_details(agents, journal, {"s1": {"event": "tool.started"}})
    assert rows[0]["result"] == "返回"
    assert rows[0]["attempt"] == 2
    assert rows[0]["activity"]["event"] == "tool.started"
    assert rows[1]["result"] == "另一个"
    assert rows[1]["duration_ms"] is None
