# -*- coding: utf-8 -*-
"""契约测试：preflight 的 lane 选择。"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

COMMON = Path(__file__).resolve().parent
SCRIPT = COMMON / "tool-common-preflight.py"
SPEC = importlib.util.spec_from_file_location("tool_common_preflight", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class PreflightLaneTest(unittest.TestCase):
    def test_preflight_outputs_are_scoped_to_lane(self):
        root = Path("runtime")
        self.assertEqual(MODULE.report_paths(root, "client")[0], root / "preflight.client.json")
        self.assertEqual(MODULE.report_paths(root, "server")[0], root / "preflight.server.json")
        self.assertEqual(MODULE.report_paths(root, "both")[0], root / "preflight.json")
    def test_selected_lanes(self):
        self.assertEqual(MODULE.selected_lanes("both"), {"server", "client"})
        self.assertEqual(MODULE.selected_lanes("server"), {"server"})
        self.assertEqual(MODULE.selected_lanes("client"), {"client"})

    def test_auto_lane_is_stage_and_profile_aware(self):
        server_only = {"design_detail_server": [], "code_server": []}
        self.assertEqual(MODULE.required_lanes("brief", server_only), {"server"})
        self.assertEqual(MODULE.required_lanes("contract", server_only), {"server", "client"})
        self.assertEqual(MODULE.resolve_lane("brief", "auto", {}), "server")
        self.assertEqual(MODULE.resolve_lane("blueprint", "auto", server_only), "three")
        self.assertEqual(MODULE.resolve_lane("blueprint", "auto", {}), "three")
        self.assertEqual(MODULE.resolve_lane("blueprint", "auto", {}, {"server": True, "client": True, "test": False}), "both")
        self.assertEqual(MODULE.resolve_lane("land-source", "auto", {}), "both")
        self.assertEqual(MODULE.resolve_lane("land-source", "client", server_only), "client")

    def test_explicit_lane_cannot_exceed_profile(self):
        lanes = {"server": True, "client": False}
        self.assertEqual(MODULE.resolve_lane("land-source", "server", {}, lanes), "server")
        with self.assertRaises(SystemExit):
            MODULE.resolve_lane("land-source", "client", {}, lanes)
        with self.assertRaises(SystemExit):
            MODULE.resolve_lane("land-source", "both", {}, lanes)
        self.assertEqual(MODULE.resolve_lane("blueprint", "auto", {}, {"server": False, "client": True}), "client")
        with self.assertRaises(SystemExit):
            MODULE.resolve_lane("blueprint", "auto", {}, {"server": False, "client": False})

    def test_numeric_stage_6_maps_to_verify(self):
        self.assertEqual(MODULE.STAGE_ORDER.get("6"), 6)
        self.assertEqual(MODULE.STAGE_ORDER.get("accept-build"), 6)
        self.assertEqual(MODULE.STAGE_ORDER.get("5"), 5)
        self.assertEqual(MODULE.STAGE_ORDER.get("replay-table"), 5)

    def test_stage_catalog_requires_python_source(self):
        spec = importlib.util.spec_from_file_location("gate_catalog", COMMON / "tool-common-check-gate-catalog.py")
        catalog = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(catalog)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gates = root / "scripts/common/phase_gates"
            gates.mkdir(parents=True)
            (gates / "contract.yaml").write_text("checks:\n- id: x\n  cmd: [python, scripts/tool-missing.py]\n", encoding="utf-8")
            assert any("tool-missing.py" in x for x in catalog.stage_errors(root, "contract"))
            source = root / "scripts/tool-missing.py"
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_text("pass\n", encoding="utf-8")
            assert catalog.stage_errors(root, "contract") == []
            skill = root / "skills/freeze-contract/SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text("py -3 skills/freeze-contract/scripts/tool-x.py", encoding="utf-8")
            assert any("tool-x.py" in x for x in catalog.stage_errors(root, "contract"))


if __name__ == "__main__":
    unittest.main()
