# -*- coding: utf-8 -*-
"""tool_da_common.resolve_window：两层游标 + series_state 缺项即失败。"""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "tool_da_common.py"
SPEC = importlib.util.spec_from_file_location("tool_da_common", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)

BASE = """# XYID 窗

| 键 | 值 | 用法 |
| --- | --- | --- |
| series_first | 1280 | x |
| series_last | 1536 | x |
| relink_begin | 1480 | x |
| next_ordinary | 1409 | x |
| play_first | 1936 | x |
| play_last | 2136 | x |
{extra}| series_state | {state} | x |
"""


def _md(state: str, extra: str = "| play_relink_begin | 2080 | x |\n") -> str:
    return BASE.format(extra=extra, state=state)


class ResolveWindowTest(unittest.TestCase):
    def test_existing_returns_two_cursors(self):
        win = MODULE.resolve_window(_md("existing"), "w.md")
        self.assertEqual(win["series_state"], "existing")
        self.assertEqual((win["relink_begin"], win["play_relink_begin"]), (1480, 2080))
        self.assertEqual((win["first"], win["last"], win["play_first"]), (1280, 1536, 1936))

    def test_new_needs_no_play_relink(self):
        win = MODULE.resolve_window(_md("new", extra=""), "w.md")
        self.assertEqual(win["series_state"], "new")
        self.assertIsNone(win["play_relink_begin"])

    def test_existing_without_play_relink_fails(self):
        with self.assertRaises(ValueError) as ctx:
            MODULE.resolve_window(_md("existing", extra=""), "w.md")
        self.assertIn("play_relink_begin", str(ctx.exception))

    def test_missing_required_key_fails(self):
        bad = BASE.format(extra="", state="new").replace("| series_first | 1280 | x |\n", "")
        with self.assertRaises(ValueError) as ctx:
            MODULE.resolve_window(bad, "w.md")
        self.assertIn("series_first", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
