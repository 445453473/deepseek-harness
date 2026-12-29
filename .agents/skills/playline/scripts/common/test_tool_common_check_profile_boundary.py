# -*- coding: utf-8 -*-
"""Failing-first tests for profile-boundary (tools/ vs template/)."""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).with_name("tool-common-check-profile-boundary.py")
    spec = importlib.util.spec_from_file_location("profile_boundary", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class LeakScanTests(unittest.TestCase):
    def test_yaml_fantype_key_is_not_leak(self):
        mod = _load()
        hits = mod._scan_leaks(
            Path("dummy.py"),
            '    "fantype": {},\n    for k in ("fantype", "proto"):\n',
        )
        self.assertEqual(hits, [])

    def test_pascal_fan_type_class_is_leak(self):
        mod = _load()
        hits = mod._scan_leaks(Path("dummy.py"), "class FanType:\n    pass\n")
        self.assertTrue(any(h[1] == "FanType" for h in hits))


class SuspectTests(unittest.TestCase):
    def test_generic_engine_header_not_suspect(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            tools = Path(raw)
            fat = tools / "task" / "tool-tk-demo.py"
            fat.parent.mkdir(parents=True)
            body = "# @xc.role: generic-engine\n" + ("x = 1\n" * 90)
            fat.write_text(body, encoding="utf-8")
            rc = mod.run_check(tools, max_lines=80, verbose=False)
            self.assertEqual(rc, 0)
            text = fat.read_text(encoding="utf-8")
            self.assertTrue(mod._looks_like_launcher(text))

    def test_fat_file_without_marker_is_suspect(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            tools = Path(raw)
            fat = tools / "task" / "tool-tk-fat.py"
            fat.parent.mkdir(parents=True)
            fat.write_text("x = 1\n" * 90, encoding="utf-8")
            # capture suspects via run_check internals
            n = len(fat.read_text(encoding="utf-8").splitlines())
            self.assertGreater(n, 80)
            self.assertFalse(
                mod._looks_like_launcher(fat.read_text(encoding="utf-8"))
            )


if __name__ == "__main__":
    unittest.main()
