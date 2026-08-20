# -*- coding: utf-8 -*-
"""Failing-first: upstream artifact stamps + stale WARN (never hard-fail)."""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).resolve().parent / "common" / "tool-common-artifact-freshness.py"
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

    def test_stamp_after_mark_uses_change_id(self):
        af = _load()
        with tempfile.TemporaryDirectory() as raw:
            xtemp = Path(raw)
            change = xtemp / "change.yaml"
            change.write_text("id: demoMod\nphase: detailed\n", encoding="utf-8")
            mdir = xtemp / "demoMod"
            mdir.mkdir()
            (mdir / "hld.md").write_text("h\n", encoding="utf-8")
            out = af.stamp_after_mark(change, "tasked")
            self.assertIsNotNone(out)
            stamp = json.loads((mdir / "runtime" / "artifact_stamps.json").read_text(encoding="utf-8"))
            self.assertEqual(stamp["phase"], "tasked")
            self.assertIn("hld.md", stamp["files"])


class ProbeArt10Tests(unittest.TestCase):
    def test_stale_is_p1_not_p0(self):
        pc_path = (
            Path(__file__).resolve().parents[1]
            / "knowledge"
            / "template"
            / "game-mahjong"
            / "common"
            / "principle-check"
            / "scripts"
            / "tpl-pc-script-run.py"
        )
        spec = importlib.util.spec_from_file_location("tpl_pc_script_run", pc_path)
        pc = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(pc)
        af = _load()
        with tempfile.TemporaryDirectory() as raw:
            mod = Path(raw)
            (mod / "hld.md").write_text("v1\n", encoding="utf-8")
            af.write_stamp(mod, "tasked", af.collect_hashes(mod))
            (mod / "hld.md").write_text("v2\n", encoding="utf-8")
            findings = pc.probe_art_10_freshness(mod)
            self.assertTrue(
                any(f["code"] == "PC-ART-10" and f["level"] == "P1" for f in findings)
            )
            self.assertFalse(any(f["level"] == "P0" for f in findings))

    def test_no_stamp_silent(self):
        pc_path = (
            Path(__file__).resolve().parents[1]
            / "knowledge"
            / "template"
            / "game-mahjong"
            / "common"
            / "principle-check"
            / "scripts"
            / "tpl-pc-script-run.py"
        )
        spec = importlib.util.spec_from_file_location("tpl_pc_script_run", pc_path)
        pc = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(pc)
        with tempfile.TemporaryDirectory() as raw:
            self.assertEqual(pc.probe_art_10_freshness(Path(raw)), [])


if __name__ == "__main__":
    unittest.main()
