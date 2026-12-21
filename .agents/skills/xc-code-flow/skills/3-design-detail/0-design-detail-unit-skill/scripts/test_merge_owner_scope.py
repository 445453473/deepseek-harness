# -*- coding: utf-8 -*-
"""契约测试：owner_scope 按 unit 落域；Step 与 core 域区分；may_not 不含自身域。"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("merge_unit_routes.py")
SPEC = importlib.util.spec_from_file_location("merge_unit_routes", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)

DOMAINS = ["define", "config", "data", "context", "algorithm", "fantype", "init", "logic", "ai"]


class OwnerScopeTest(unittest.TestCase):
    def test_domain_resolution(self):
        self.assertEqual(MODULE.unit_domain("UNIT-S-CHIP", DOMAINS), ("chip", "step"))
        self.assertEqual(MODULE.unit_domain("UNIT-S-DATA", DOMAINS), ("data", "data"))
        self.assertEqual(MODULE.unit_domain("UNIT-S-ALGO", DOMAINS), ("algo", "algorithm"))
        self.assertEqual(MODULE.unit_domain("UNIT-S-INIT", DOMAINS), ("init", "init"))

    def test_scope_doc_shape(self):
        units = {
            "UNIT-S-CHIP": {"atom_refs": ["AT-ST-1"]},
            "UNIT-S-DATA": {"atom_refs": []},
        }
        doc = MODULE.owner_scope_doc(units, DOMAINS)
        self.assertEqual(doc["units"]["UNIT-S-CHIP"]["domain"], "step")
        self.assertNotIn("step", doc["units"]["UNIT-S-CHIP"]["may_not"])
        self.assertIn("data", doc["units"]["UNIT-S-CHIP"]["may_not"])
        self.assertNotIn("data", doc["units"]["UNIT-S-DATA"]["may_not"])
        self.assertIn("AT-ST-1", doc["units"]["UNIT-S-CHIP"]["atoms"])

    def test_domains_follow_supplied_modules_without_fixed_fallback(self):
        units = {"UNIT-S-CUSTOM": {"atom_refs": ["AT-ST-1"]}, "UNIT-S-OTHER": {}}
        doc = MODULE.owner_scope_doc(units, ["custom", "data"])
        self.assertEqual(doc["domains"], ["custom", "data", "step"])
        self.assertEqual(doc["units"]["UNIT-S-CUSTOM"]["domain"], "custom")
        self.assertEqual(doc["units"]["UNIT-S-CUSTOM"]["may_not"], ["data", "step"])
        self.assertEqual(doc["units"]["UNIT-S-OTHER"]["domain"], "step")
        self.assertNotIn("algorithm", doc["domains"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
