#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stage-run blockers：只有显式 `状态: blocked|open` 才算未关闭。"""

from __future__ import annotations

import importlib.util
import tempfile
import json
import hashlib
import yaml
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SCRIPT = Path(__file__).with_name("tool-common-stage-run.py")
SPEC = importlib.util.spec_from_file_location("common_stage_run", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class BlockersTest(unittest.TestCase):
    def test_client_run_cannot_overwrite_server_run(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            args = SimpleNamespace(stage="blueprint", lane="server", module_dir=str(root), module="", skip_analysis=False, allow_open_blockers=False)
            with patch.object(MODULE, "module_dir", return_value=root), \
                 patch.object(MODULE, "profile_lanes", return_value={"client": True, "server": True}), \
                 patch.object(MODULE, "_record_perf"):
                self.assertEqual(MODULE.start(args), 0)
                server = json.loads((root / "runtime/stage_runs/blueprint.start.json").read_text(encoding="utf-8"))
                args.lane = "client"
                self.assertEqual(MODULE.start(args), 0)
                client = json.loads((root / "runtime/stage_runs/blueprint.client.start.json").read_text(encoding="utf-8"))
                self.assertNotEqual(server["run_id"], client["run_id"])
                self.assertEqual(json.loads((root / "runtime/stage_runs/blueprint.start.json").read_text(encoding="utf-8"))["run_id"], server["run_id"])
                self.assertEqual(MODULE.mark(args), 0)
                marked = json.loads((root / "runtime/stage_runs/blueprint.client.json").read_text(encoding="utf-8"))
                self.assertEqual(marked["run_id"], client["run_id"])
                self.assertFalse((root / "runtime/stage_runs/blueprint.json").exists())

    def test_client_mark_uses_both_start_when_client_start_is_absent(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            runs = root / "runtime/stage_runs"
            runs.mkdir(parents=True)
            (runs / "blueprint.start.json").write_text(
                json.dumps({"run_id": "both-run", "lane": "both", "started_at": 1,
                            "clean_event_id": "", "clean_at": 0}), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", lane="client", module_dir=str(root),
                                   module="", skip_analysis=False, allow_open_blockers=False)
            with patch.object(MODULE, "module_dir", return_value=root), \
                 patch.object(MODULE, "profile_lanes", return_value={"client": True, "server": True}), \
                 patch.object(MODULE, "_record_perf"):
                self.assertEqual(MODULE.mark(args), 0)
            marked = json.loads((runs / "blueprint.client.json").read_text(encoding="utf-8"))
            self.assertEqual(marked["run_id"], "both-run")
            self.assertEqual(marked["lane"], "client")
            self.assertTrue(marked["analysis_skipped"])

    def test_server_skip_analysis_is_a_passed_mark(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            runs = root / "runtime/stage_runs"
            runs.mkdir(parents=True)
            (runs / "blueprint.start.json").write_text(
                json.dumps({"run_id": "server-run", "lane": "server", "started_at": 1,
                            "clean_event_id": "", "clean_at": 0}), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", lane="server", module_dir=str(root),
                                   module="", skip_analysis=True, allow_open_blockers=False)
            with patch.object(MODULE, "module_dir", return_value=root), \
                 patch.object(MODULE, "profile_lanes", return_value={"client": True, "server": True}), \
                 patch.object(MODULE, "cross_step_evidence_issues", return_value=[]), \
                 patch.object(MODULE, "_record_perf"):
                self.assertEqual(MODULE.mark(args), 0)
            marked = json.loads((runs / "blueprint.json").read_text(encoding="utf-8"))
            self.assertNotIn("analysis_passed", marked)
            self.assertNotIn("analysis_skipped", marked)
            self.assertEqual(marked["lane"], "server")

    def test_mark_refuses_mismatched_start_lane(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            runs = root / "runtime/stage_runs"
            runs.mkdir(parents=True)
            (runs / "blueprint.client.start.json").write_text(json.dumps({"run_id": "x", "lane": "server"}), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", lane="client", module_dir=str(root), module="", skip_analysis=False, allow_open_blockers=False)
            with patch.object(MODULE, "module_dir", return_value=root), patch.object(MODULE, "profile_lanes", return_value={"client": True, "server": True}):
                self.assertNotEqual(MODULE.mark(args), 0)
            self.assertFalse((runs / "blueprint.client.json").exists())

    def test_start_invalidates_only_selected_lane(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            folder = root / "runtime/lane_done"
            folder.mkdir(parents=True)
            for side in ("client", "server"):
                (folder / ("blueprint.%s.json" % side)).write_text("{}", encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", lane="client", module_dir=str(root), module="")
            with patch.object(MODULE, "module_dir", return_value=root), patch.object(MODULE, "profile_lanes", return_value={"client": True, "server": True}):
                self.assertEqual(MODULE.start(args), 0)
            self.assertFalse((folder / "blueprint.client.json").exists())
            self.assertTrue((folder / "blueprint.server.json").exists())

    def test_mark_alone_does_not_create_success_marker(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            args = SimpleNamespace(stage="blueprint", lane="client", module_dir=str(root), module="", skip_analysis=False, allow_open_blockers=False)
            with patch.object(MODULE, "module_dir", return_value=root), \
                 patch.object(MODULE, "profile_lanes", return_value={"client": True, "server": True}), \
                 patch.object(MODULE, "_record_perf"):
                self.assertEqual(MODULE.start(args), 0)
                self.assertEqual(MODULE.mark(args), 0)
            self.assertFalse((root / "runtime/lane_done/blueprint.client.json").exists())

    def test_cross_step_evidence_must_match_current_run_and_content(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            runtime = root / "blueprint/runtime"
            runtime.mkdir(parents=True)
            result = runtime / "cross_step_result.md"
            result.write_text("已核对", encoding="utf-8")
            source = runtime / "source.md"
            source.write_text("输入", encoding="utf-8")
            manifest = runtime / "run_manifest.yaml"
            payload = {"meta": {"run_id": "run-1"}, "artifacts": {
                "blueprint/runtime/cross_step_result.md": hashlib.sha256(result.read_bytes()).hexdigest(),
                "blueprint/runtime/source.md": hashlib.sha256(source.read_bytes()).hexdigest()}}
            manifest.write_text(yaml.safe_dump(payload), encoding="utf-8")
            self.assertEqual(MODULE.cross_step_evidence_issues(root, "run-1"), [])
            self.assertTrue(MODULE.cross_step_evidence_issues(root, "run-2"))
            result.write_text("变更", encoding="utf-8")
            self.assertTrue(MODULE.cross_step_evidence_issues(root, "run-1"))

    def _write(self, root: Path, body: str) -> Path:
        path = root / "blueprint" / "runtime"
        path.mkdir(parents=True)
        (path / "blockers.md").write_text(body, encoding="utf-8")
        return root

    def test_none_when_file_missing(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(MODULE.open_blocker_lines(Path(d), "blueprint"), [])

    def test_blocked_marker_detected(self):
        with tempfile.TemporaryDirectory() as d:
            root = self._write(Path(d), "- B1\n  状态: blocked\n- B2\n  状态: resolved\n")
            self.assertEqual(len(MODULE.open_blocker_lines(root, "blueprint")), 1)

    def test_free_text_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            root = self._write(Path(d), "## B-3D-01 某冲突（P0 阻断）\n历史记录\n")
            self.assertEqual(MODULE.open_blocker_lines(root, "blueprint"), [])

    def test_chinese_colon(self):
        with tempfile.TemporaryDirectory() as d:
            root = self._write(Path(d), "状态：open\n")
            self.assertEqual(len(MODULE.open_blocker_lines(root, "blueprint")), 1)

    def test_design_auto_lane_includes_test_when_enabled(self):
        self.assertEqual(MODULE.resolve_lane("blueprint", "auto", {"server": True, "client": True, "test": True}), "three")
        self.assertEqual(MODULE.resolve_lane("blueprint", "auto", {"server": True, "client": True, "test": False}), "both")
        self.assertEqual(MODULE.resolve_lane("blueprint", "both", {"server": True, "client": True, "test": True}), "both")
        self.assertEqual(MODULE.resolve_lane("land-source", "auto", {"server": True, "client": True, "test": True}), "both")
        self.assertEqual(MODULE.resolve_lane("brief", "auto", {}), "server")


if __name__ == "__main__":
    unittest.main()
