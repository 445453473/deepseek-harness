# -*- coding: utf-8 -*-
"""merge_unit_routes: 框架默认能力 unit 补条目"""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).resolve().parent / "merge_unit_routes.py"
    spec = importlib.util.spec_from_file_location("merge_unit_routes", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class DefaultUnitEntriesTest(unittest.TestCase):
    def test_empty_existing_adds_default(self):
        mod = _load()
        got = mod.default_unit_entries(
            {"UNIT-S-MIXCARD": {"registry": ["MSG-RELINK_ON_MIX_CARD", "MSG-MIX_CARD"], "reason": "默认能力"}},
            {},
        )
        self.assertEqual(
            got,
            {
                "UNIT-S-MIXCARD": {
                    "registry_refs": ["MSG-MIX_CARD", "MSG-RELINK_ON_MIX_CARD"],
                    "reason": "默认能力",
                }
            },
        )

    def test_existing_skipped(self):
        mod = _load()
        got = mod.default_unit_entries(
            {"UNIT-S-MIXCARD": {"registry": ["MSG-MIX_CARD"]}},
            {"UNIT-S-MIXCARD": {"atom_refs": ["AT-X"]}},
        )
        self.assertEqual(got, {})

    def test_no_config(self):
        mod = _load()
        self.assertEqual(mod.default_unit_entries({}, {}), {})


if __name__ == "__main__":
    unittest.main()
