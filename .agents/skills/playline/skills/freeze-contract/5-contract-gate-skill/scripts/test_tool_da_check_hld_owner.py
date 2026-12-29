# -*- coding: utf-8 -*-
"""契约测试：hld 的“新增/调整”阶段必须有承接；复用阶段豁免。"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-da-check-hld-owner.py")
SPEC = importlib.util.spec_from_file_location("da_check_hld_owner", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)

FLOW = """
| 原子项 ID | 功能点 ID | 序 | Step | 前一步 | 后一步 | 复用/差异 |
| --- | --- | --- | --- | --- | --- | --- |
| — | — | 1 | start | — | chip | 复用 |
| — | — | 2 | chip | start | banker_level | 复用 |
| — | — | 3 | banker_level | chip | extra_stage | 新增 |
| — | — | 4 | extra_stage | banker_level | — | 调整 |
"""


class HldOwnerTest(unittest.TestCase):
    def test_reuse_waived_and_missing(self):
        owned = MODULE.owned_tokens({"step_waivers": {"extra_stage": {"owner": "UNIT-S-CHIP"}, "banker_level": {"owner": "UNIT-S-CHIP"}}})
        self.assertEqual(MODULE.unowned_stages(FLOW, owned), [])

    def test_new_stage_without_owner_fails(self):
        missing = MODULE.unowned_stages(FLOW, set())
        self.assertEqual(missing, ["banker_level", "extra_stage"])

    def test_waiver_key_normalized(self):
        owned = MODULE.owned_tokens({"step_waivers": {"UNIT-S-EXTRASTAGE": {}}})
        self.assertIn("extrastage", owned)


if __name__ == "__main__":
    unittest.main(verbosity=2)
