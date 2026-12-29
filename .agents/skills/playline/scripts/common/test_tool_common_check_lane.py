# -*- coding: utf-8 -*-
"""契约测试：lane 入口必须复核运行身份、清理事件和当前快照。"""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import path_guard

SCRIPT = Path(__file__).with_name("tool-common-check-lane.py")
SPEC = importlib.util.spec_from_file_location("tool_common_check_lane", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class CheckLaneTest(unittest.TestCase):
    def test_auto_lane_respects_both_profile_switches(self):
        self.assertEqual(MODULE.resolve_lane("blueprint", "auto", {"server": True, "client": True, "test": True}), "three")
        self.assertEqual(MODULE.resolve_lane("blueprint", "auto", {"server": True, "client": True}), "three")
        self.assertEqual(MODULE.resolve_lane("blueprint", "auto", {"server": True, "client": True, "test": False}), "both")
        self.assertEqual(MODULE.resolve_lane("blueprint", "both", {"server": True, "client": True, "test": True}), "both")
        self.assertEqual(MODULE.resolve_lane("land-source", "auto", {"server": True, "client": True, "test": True}), "both")
        self.assertEqual(MODULE.resolve_lane("blueprint", "auto", {"server": False, "client": True}), "client")
        with self.assertRaises(SystemExit):
            MODULE.resolve_lane("blueprint", "auto", {"server": False, "client": False})

    def _module(self, root: Path) -> Path:
        module = root / "42324"
        (module / "blueprint" / "server").mkdir(parents=True)
        (module / "blueprint" / "server" / "dd_data.md").write_text("# dd\n", encoding="utf-8")
        (module / "runtime" / "lane_done").mkdir(parents=True)
        return module

    def _done(self, module: Path) -> None:
        runs = module / "runtime/stage_runs"
        runs.mkdir(parents=True, exist_ok=True)
        (runs / "blueprint.start.json").write_text('{"run_id":"r1","lane":"server"}', encoding="utf-8")
        snap = MODULE.snapshot(module, "blueprint", "server")
        payload = {"version": 2, "stage": "blueprint", "lane": "server", "status": "pass", "gate_passed": True,
                   "run_id": "r1", "clean_event_id": "", "at": 1,
                   "inputs_snapshot": snap["inputs"], "artifacts_snapshot": snap["artifacts"]}
        (module / "runtime" / "lane_done" / "blueprint.server.json").write_text(
            json.dumps(payload), encoding="utf-8")

    def test_valid_lane_passes_and_stale_fails(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            self._done(module)
            args = ["--stage", "blueprint", "--lane", "server", "--module-dir", str(module)]
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                self.assertEqual(MODULE.main(args), 0)
                (module / "blueprint" / "server" / "dd_data.md").write_text("# changed\n", encoding="utf-8")
                self.assertEqual(MODULE.main(args), 1)

    def test_phase_shortcut_still_checks_stale_and_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            (module / "runtime" / "stage_runs").mkdir(parents=True)
            snap = MODULE.snapshot(module, "blueprint", "server")
            run = {"run_id": "r1", "lane": "server", "analysis_passed": True,
                   "analysis_skipped": False, "inputs_snapshot": snap["inputs"],
                   "artifacts_snapshot": snap["artifacts"]}
            (module / "runtime" / "stage_runs" / "blueprint.json").write_text(
                json.dumps(run), encoding="utf-8")
            self.assertEqual(MODULE.phase_evidence(module, "blueprint", "server")[0], True)
            self.assertFalse(MODULE.phase_evidence(module, "blueprint", "client")[0])
            self.assertFalse(MODULE.phase_evidence(module, "blueprint", "both")[0])
            (module / "runtime" / "clean_stale.yaml").write_text(
                "stages:\n  blueprint:\n    event_id: e1\n    at: 1\n", encoding="utf-8")
            self.assertEqual(MODULE.phase_evidence(module, "blueprint", "server")[0], False)
            (module / "runtime" / "clean_stale.yaml").unlink()
            (module / "blueprint" / "server" / "dd_data.md").write_text("# changed\n", encoding="utf-8")
            self.assertEqual(MODULE.phase_evidence(module, "blueprint", "server")[0], False)

    def test_missing_run_identity_fails(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            self._done(module)
            path = module / "runtime" / "lane_done" / "blueprint.server.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["run_id"] = ""
            path.write_text(json.dumps(data), encoding="utf-8")
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--stage", "blueprint", "--lane", "server", "--module-dir", str(module)])
                self.assertEqual(rc, 1)

    def test_old_snapshot_survives_bom_only(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            self._done(module)
            path = module / "blueprint/server/dd_data.md"
            path.write_text("# dd\n", encoding="utf-8-sig")
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                self.assertEqual(MODULE.main(["--stage", "blueprint", "--lane", "server", "--module-dir", str(module)]), 0)
            path.write_text("# changed\n", encoding="utf-8-sig")
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                self.assertEqual(MODULE.main(["--stage", "blueprint", "--lane", "server", "--module-dir", str(module)]), 1)

    def test_new_lane_marker_requires_successful_gate(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            self._done(module)
            path = module / "runtime/lane_done/blueprint.server.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["version"] = 2
            data.pop("gate_passed")
            path.write_text(json.dumps(data), encoding="utf-8")
            self.assertFalse(MODULE.validate_lane_done(module, "blueprint", "server", {})[0])
            data["gate_passed"] = True
            path.write_text(json.dumps(data), encoding="utf-8")
            self.assertTrue(MODULE.validate_lane_done(module, "blueprint", "server", {})[0])

    def test_legacy_ungated_marker_cannot_authorize_new_stage(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            self._done(module)
            path = module / "runtime/lane_done/blueprint.server.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["version"] = 1
            data.pop("gate_passed")
            path.write_text(json.dumps(data), encoding="utf-8")
            self.assertFalse(MODULE.validate_lane_done(module, "blueprint", "server", {})[0])

    def test_valid_marker_is_used_even_when_global_phase_is_blueprint_ready(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            self._done(module)
            with patch.object(path_guard, "XTEMP_DIR", Path(d)), \
                 patch.object(MODULE, "read_change", return_value=("42324", "blueprint_ready", "")):
                self.assertEqual(MODULE.main(["--stage", "blueprint", "--lane", "server", "--module-dir", str(module), "--or-phase", "blueprint_ready"]), 0)

    def test_global_phase_cannot_bypass_invalid_current_lane_marker(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            (module / "runtime/stage_runs").mkdir(parents=True)
            snap = MODULE.snapshot(module, "blueprint", "server")
            run = {"run_id": "r1", "lane": "server", "analysis_passed": True,
                   "analysis_skipped": False, "inputs_snapshot": snap["inputs"],
                   "artifacts_snapshot": snap["artifacts"]}
            (module / "runtime/stage_runs/blueprint.json").write_text(json.dumps(run), encoding="utf-8")
            self._done(module)
            path = module / "runtime/lane_done/blueprint.server.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["gate_passed"] = False
            path.write_text(json.dumps(data), encoding="utf-8")
            with patch.object(path_guard, "XTEMP_DIR", Path(d)), \
                 patch.object(MODULE, "read_change", return_value=("42324", "blueprint_ready", "")):
                self.assertNotEqual(MODULE.main(["--stage", "blueprint", "--lane", "server", "--module-dir", str(module), "--or-phase", "blueprint_ready"]), 0)

    def test_global_phase_cannot_bypass_missing_lane_marker(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            (module / "runtime/stage_runs").mkdir(parents=True)
            snap = MODULE.snapshot(module, "blueprint", "server")
            run = {"run_id": "old", "lane": "server", "analysis_passed": True,
                   "analysis_skipped": False, "inputs_snapshot": snap["inputs"],
                   "artifacts_snapshot": snap["artifacts"]}
            (module / "runtime/stage_runs/blueprint.json").write_text(json.dumps(run), encoding="utf-8")
            with patch.object(path_guard, "XTEMP_DIR", Path(d)), \
                 patch.object(MODULE, "read_change", return_value=("42324", "blueprint_ready", "")):
                self.assertNotEqual(MODULE.main(["--stage", "blueprint", "--lane", "server", "--module-dir", str(module), "--or-phase", "blueprint_ready"]), 0)

    def test_newer_start_invalidates_previous_gate_marker(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            self._done(module)
            runs = module / "runtime/stage_runs"
            runs.mkdir(parents=True, exist_ok=True)
            (runs / "blueprint.start.json").write_text('{"run_id":"new","lane":"server"}', encoding="utf-8")
            self.assertFalse(MODULE.validate_lane_done(module, "blueprint", "server", {})[0])

    def test_both_run_client_marker_uses_both_start(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            (module / "blueprint/client").mkdir(parents=True)
            (module / "blueprint/client/M-client-cmd.md").write_text("client", encoding="utf-8")
            runs = module / "runtime/stage_runs"
            runs.mkdir(parents=True)
            (runs / "blueprint.start.json").write_text('{"run_id":"both","lane":"both"}', encoding="utf-8")
            snap = MODULE.snapshot(module, "blueprint", "client")
            marker = {"version": 2, "stage": "blueprint", "lane": "client", "status": "pass", "gate_passed": True,
                      "run_id": "both", "inputs_snapshot": snap["inputs"], "artifacts_snapshot": snap["artifacts"]}
            (module / "runtime/lane_done/blueprint.client.json").write_text(json.dumps(marker), encoding="utf-8")
            self.assertTrue(MODULE.validate_lane_done(module, "blueprint", "client", {})[0])


if __name__ == "__main__":
    unittest.main()
