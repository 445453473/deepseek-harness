# -*- coding: utf-8 -*-
"""契约测试：从 evidence 反推归属 type，并按 skill 聚合 REDISPATCH。"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "tool-common-analysis.py"
SPEC = importlib.util.spec_from_file_location("tool_common_analysis", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class OwnerDeriveTest(unittest.TestCase):
    def test_finding_owner(self):
        f = MODULE.finding_owner
        self.assertEqual(f("blueprint/server/dd_step_chip.md:32"), "chip")
        self.assertEqual(f("run/42332/blueprint/server/dd_data.md:42"), "data")
        self.assertEqual(f("contract/hld_proto.md:88"), "")
        self.assertEqual(f(""), "")

    def test_stage_skill_root_follows_stage(self):
        spec = MODULE.stage_skill_root("brief")
        arch = MODULE.stage_skill_root("contract")
        design = MODULE.stage_skill_root("blueprint")
        code = MODULE.stage_skill_root("land-source")
        roots = [spec, arch, design, code]
        self.assertTrue(all(path is not None and path.is_dir() for path in roots))
        norm = [str(path).replace("\\", "/") for path in roots]
        self.assertTrue(norm[0].endswith("skills"))
        self.assertTrue(norm[1].endswith("skills"))
        self.assertTrue(norm[2].endswith("skills"))
        self.assertTrue(norm[3].endswith("skills"))
        self.assertEqual(len(set(norm)), 4)
        sdd = spec.parent
        self.assertIsNone(MODULE.stage_skill_root("missing-stage"))
        self.assertNotEqual(spec.resolve(), sdd.resolve())

    def test_owner_skill(self):
        o = MODULE.owner_skill
        self.assertEqual(o("data"), "1-blueprint-data-skill")
        self.assertEqual(o("fantype"), "2-blueprint-core-skill")
        self.assertEqual(o("chip", "blueprint", True), "write-blueprint-step-skill")
        self.assertEqual(o("logic"), "4-blueprint-logic-skill")
        self.assertEqual(o("ai"), "5-blueprint-ai-skill")
        self.assertEqual(o("", "blueprint"), "")
        self.assertEqual(o("chip", "blueprint"), "")


class RedispatchTest(unittest.TestCase):
    def test_grouping_and_lines(self):
        findings = [
            {"id": "F-1", "fixable": True, "evidence": "blueprint/server/dd_step_chip.md:1"},
            {"id": "F-2", "fixable": True, "evidence": "blueprint/server/dd_step_zhuang.md:2"},
            {"id": "F-3", "fixable": True, "evidence": "blueprint/server/dd_data.md:3"},
            {"id": "F-4", "fixable": True, "evidence": "contract/hld_proto.md:4"},
        ]
        lines = MODULE.redispatch_lines(findings, "blueprint")
        joined = "\n".join(lines)
        self.assertIn("REDISPATCH: write-blueprint-step-skill:chip,zhuang", joined)
        self.assertIn("REDISPATCH: 1-blueprint-data-skill:data", joined)
        self.assertIn("不可修（回上游）：F-4", joined)

    def test_non_design_stage_skips(self):
        self.assertEqual(MODULE.redispatch_lines([{"id": "F-1", "fixable": True,
                                                  "evidence": "contract/hld_proto.md:1"}], "contract"), [])

    def test_nonfixable_findings_never_dispatch(self):
        findings = [
            {"id": "F-1", "fixable": False, "evidence": "blueprint/server/dd_step_play.md:3"},
            {"id": "F-2", "fixable": False, "evidence": "contract/hld_flow.md:4"},
            {"id": "F-3", "fixable": True, "evidence": "blueprint/server/dd_data.md:5"},
        ]
        result = "\n".join(MODULE.redispatch_lines(findings, "blueprint"))
        self.assertIn("不可修（回上游）：F-1, F-2", result)
        self.assertNotIn("write-blueprint-step-skill:play", result)
        self.assertIn("REDISPATCH: 1-blueprint-data-skill:data", result)


if __name__ == "__main__":
    unittest.main(verbosity=2)
