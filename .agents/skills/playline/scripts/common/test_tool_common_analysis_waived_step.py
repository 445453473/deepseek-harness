# -*- coding: utf-8 -*-
"""已豁免的 dd_step 不进入分析分片，也不当同级输入。"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "tool-common-analysis.py"
SPEC = importlib.util.spec_from_file_location("tool_common_analysis_waived", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class WaivedStepShardTest(unittest.TestCase):
    def test_waived_step_is_left_out_of_shards_and_peers(self):
        with tempfile.TemporaryDirectory() as tmp:
            module = Path(tmp)
            server = module / "blueprint" / "server"
            server.mkdir(parents=True)
            (server / "dd_data.md").write_text("# data\n", encoding="utf-8")
            (server / "dd_step_wait.md").write_text("# wait\n", encoding="utf-8")
            (server / "dd_step_play.md").write_text("# play\n", encoding="utf-8")
            runtime = module / "blueprint" / "runtime"
            runtime.mkdir()
            (runtime / "unit_overrides.yaml").write_text(
                "step_waivers:\n  wait:\n    reason: 基线承接\n", encoding="utf-8")
            cfg = {
                "shards": {"kind": "files", "source": "blueprint/server", "glob": "dd_*.md"},
                "peer_glob": "blueprint/server/dd_*.md",
            }
            ids = {item["id"] for item in MODULE.build_shards(module, cfg)}
            peers = MODULE.stage_peer_files(module, cfg)
            self.assertEqual(ids, {"dd_data", "dd_step_play"})
            self.assertTrue(any(path.endswith("dd_step_play.md") for path in peers))
            self.assertFalse(any(path.endswith("dd_step_wait.md") for path in peers))
            self.assertTrue(any(path.endswith("dd_data.md") for path in peers))

    def test_stale_wave_plan_does_not_dispatch_waived_action_or_wait(self):
        with tempfile.TemporaryDirectory() as tmp:
            module = Path(tmp)
            runtime = module / "blueprint" / "runtime"
            runtime.mkdir(parents=True)
            (runtime / "unit_overrides.yaml").write_text(
                "step_waivers:\n  action:\n    reason: 基线承接\n  wait:\n    reason: 基线承接\n",
                encoding="utf-8")
            shards = [
                {"id": "dd_step_action", "wave": 1, "layer": "step"},
                {"id": "dd_step_wait", "wave": 1, "layer": "step"},
                {"id": "dd_step_play", "wave": 1, "layer": "step"},
            ]
            visible = MODULE.visible_wave_shards(module, shards)
            self.assertEqual([item["id"] for item in visible], ["dd_step_play"])

    def test_design_layers_follow_filenames(self):
        layers, core = MODULE.design_layers(
            ["dd_algorithm", "dd_data", "dd_step_play", "dd_logic", "dd_ai"])
        self.assertEqual(core, ["dd_algorithm", "dd_data"])
        self.assertEqual([item["id"] for item in layers], ["core", "step", "wiring"])
        self.assertEqual(layers[1]["shards"], ["dd_step_play"])
        self.assertEqual(layers[2]["shards"], ["dd_logic", "dd_ai"])


if __name__ == "__main__":
    unittest.main()
