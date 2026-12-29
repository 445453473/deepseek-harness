# -*- coding: utf-8 -*-
"""Failing-first: upstream artifact stamps + stale WARN (never hard-fail)."""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).resolve().parent / "tool-common-artifact-freshness.py"
    spec = importlib.util.spec_from_file_location("artifact_freshness", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class StampRoundtripTests(unittest.TestCase):
    def test_skips_spec_check_report(self):
        af = _load()
        with tempfile.TemporaryDirectory() as raw:
            mod = Path(raw)
            (mod / "spec_index.md").write_text("i\n", encoding="utf-8")
            (mod / "spec_check_report.md").write_text("r\n", encoding="utf-8")
            files = af.collect_hashes(mod)
            self.assertIn("spec_index.md", files)
            self.assertNotIn("spec_check_report.md", files)

    def test_unchanged_no_diff(self):
        af = _load()
        with tempfile.TemporaryDirectory() as raw:
            mod = Path(raw)
            (mod / "hld.md").write_text("hello\n", encoding="utf-8")
            files = af.collect_hashes(mod)
            af.write_stamp(mod, "tasked", files)
            self.assertEqual(af.diff_stamps(af.collect_hashes(mod), files), [])

    def test_hld_edit_is_changed(self):
        af = _load()
        with tempfile.TemporaryDirectory() as raw:
            mod = Path(raw)
            (mod / "hld.md").write_text("v1\n", encoding="utf-8")
            stamped = af.collect_hashes(mod)
            af.write_stamp(mod, "tasked", stamped)
            (mod / "hld.md").write_text("v2\n", encoding="utf-8")
            diff = af.diff_stamps(af.collect_hashes(mod), stamped)
            self.assertTrue(any(p == "hld.md" and why == "changed" for p, why in diff))

    def test_missing_stamp_is_empty_warnings(self):
        af = _load()
        with tempfile.TemporaryDirectory() as raw:
            mod = Path(raw)
            (mod / "hld.md").write_text("x\n", encoding="utf-8")
            self.assertEqual(af.freshness_warnings(mod), [])

    def test_cli_stale_exits_zero(self):
        af = _load()
        with tempfile.TemporaryDirectory() as raw:
            mod = Path(raw)
            (mod / "hld.md").write_text("v1\n", encoding="utf-8")
            af.write_stamp(mod, "tasked", af.collect_hashes(mod))
            (mod / "hld.md").write_text("v2\n", encoding="utf-8")
            rc = af.main(["--module-dir", str(mod)])
            self.assertEqual(rc, 0)

    def test_stamp_after_mark_uses_game_id(self):
        af = _load()
        with tempfile.TemporaryDirectory() as raw:
            run = Path(raw)
            change = run / "change.yaml"
            change.write_text(
                "game_info:\n  game_id: demoMod\nphase: blueprint_ready\n",
                encoding="utf-8",
            )
            mdir = run / "demoMod"
            mdir.mkdir()
            (mdir / "hld.md").write_text("h\n", encoding="utf-8")
            out = af.stamp_after_mark(change, "tasked")
            self.assertIsNotNone(out)
            stamp = json.loads((mdir / "runtime" / "artifact_stamps.json").read_text(encoding="utf-8"))
            self.assertEqual(stamp["phase"], "tasked")
            self.assertIn("hld.md", stamp["files"])


if __name__ == "__main__":
    unittest.main()
