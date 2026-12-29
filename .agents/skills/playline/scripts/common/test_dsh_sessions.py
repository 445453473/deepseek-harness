# -*- coding: utf-8 -*-
"""DSH 会话缓存采集：token 汇总和阶段索引补任务。"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import dsh_sessions  # noqa: E402
import flow_log  # noqa: E402


def _session(path: Path, session_id: str, cwd: str, created: int, last: int, *,
             label: str = "", title: str = "", children=None, tokens=(10, 4, 6)) -> None:
    payload = {
        "record": {
            "identity": {"createdAt": created, "cwd": cwd},
            "rows": {
                "title": {"val": title},
                "timeContext": {"val": {"lastMessageTime": last}},
                "sessionStats": {"val": {"llmMs": 100, "toolMs": 20, "openStep": None}},
                "tokenUsage": {"val": {"totals": {
                    "uncachedInputTokens": tokens[0],
                    "outputTokens": tokens[1],
                    "cacheReadTokens": tokens[2],
                }}},
                "subagent": {"val": {"identity": {"label": label}} if label else {}},
                "subagentCatalog": {"val": {"head": {"values": children or []}}},
                "workingDirectory": {"val": cwd},
            },
        }
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    del session_id


class DshSessionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.workspace = self.root / "work"
        self.workspace.mkdir()
        self.module = self.workspace / "run" / "42355"
        self.module.mkdir(parents=True)
        self.home = self.root / "dshhome"
        self.cache = self.home / "storages" / "session_projcache" / "sessions"
        self.cache.mkdir(parents=True)

    def test_list_sessions_filters_workspace_and_time(self):
        cwd = str(self.workspace)
        _session(self.cache / "lead-session.json", "lead-session", cwd, 1000, 5000,
                 title="lead", children=[{"childId": "child-a", "name": "duty-st001", "label": "补端侧分责"}])
        _session(self.cache / "child-a.json", "child-a", cwd, 2000, 4000, label="补端侧分责", tokens=(3, 2, 1))
        _session(self.cache / "other.json", "other", str(self.root / "elsewhere"), 2000, 4000, title="other")
        _session(self.cache / "old.json", "old", cwd, 100, 200, title="old")
        rows = dsh_sessions.list_workspace_sessions(self.workspace, start_ms=1500, end_ms=6000, home=self.home)
        ids = {row["session_id"] for row in rows}
        self.assertEqual(ids, {"lead-session", "child-a"})
        child = next(row for row in rows if row["session_id"] == "child-a")
        self.assertEqual(child["agent_name"], "duty-st001")
        totals = dsh_sessions.token_totals(rows)
        self.assertEqual((totals["input"], totals["output"], totals["cache_read"]), (13, 6, 7))

    def test_sync_dsh_tasks_fills_stage_index(self):
        cwd = str(self.workspace)
        _session(self.cache / "lead-session.json", "lead-session", cwd, 1000, 5000,
                 title="lead", children=[{"childId": "child-a", "name": "check-st001"}])
        _session(self.cache / "child-a.json", "child-a", cwd, 2500, 4000, label="复核 ST-001")
        (self.module / "runtime" / "stage_runs").mkdir(parents=True)
        (self.module / "runtime" / "stage_runs" / "brief.start.json").write_text(
            json.dumps({"run_id": "run_1", "started_at": 2.0}), encoding="utf-8")
        pipeline = flow_log.start_pipeline(self.module, "pipe_1")
        stage = flow_log.start_stage(self.module, pipeline, "brief", "server", stage_run_id="run_1")
        with unittest.mock.patch.dict("os.environ", {"DSH_HOME": str(self.home), "XC_WORKSPACE": str(self.workspace)}):
            written = flow_log.sync_dsh_tasks(self.module, pipeline, stage)
            flow_log.project_stage(self.module, pipeline, stage)
        self.assertEqual(written, 2)
        index = (flow_log.log_dir(self.module, pipeline) / "brief" / stage / "index.md").read_text(encoding="utf-8")
        self.assertIn("check-st001", index)
        self.assertIn("lead-session", index)
        self.assertIn("child-a", index)
        again = flow_log.sync_dsh_tasks(self.module, pipeline, stage)
        self.assertEqual(again, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
