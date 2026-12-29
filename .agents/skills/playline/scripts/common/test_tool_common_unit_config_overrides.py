# -*- coding: utf-8 -*-
"""模块级单元增补只合并人工确定的结果。"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import yaml
import profile_yaml


class UnitOverridesTest(unittest.TestCase):
    def test_additional_units_requires_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / "unit.yaml"
            base.write_text("units: [UNIT-S-ACTION]\n", encoding="utf-8")
            path = root / "blueprint/runtime/unit_overrides.yaml"
            path.parent.mkdir(parents=True)
            with patch.object(profile_yaml, "resolve_skill_yaml", return_value=base):
                path.write_text(yaml.safe_dump({"additional_units": {"UNIT-S-EXTRA": {"step": "extra", "reason": "独立阶段", "evidence": "hld_flow.md:12"}}}), encoding="utf-8")
                self.assertEqual(profile_yaml.load_unit_config(root, root)["units"], ["UNIT-S-ACTION", "UNIT-S-EXTRA"])
                path.write_text("additional_units:\n  UNIT-S-EXTRA: {reason: x, evidence: hld_flow.md:12}\n", encoding="utf-8")
                with self.assertRaises(ValueError):
                    profile_yaml.load_unit_config(root, root)


if __name__ == "__main__":
    unittest.main()
