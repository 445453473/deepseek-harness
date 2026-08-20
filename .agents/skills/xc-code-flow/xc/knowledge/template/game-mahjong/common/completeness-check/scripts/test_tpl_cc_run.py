# -*- coding: utf-8 -*-
"""CLI tests for completeness-check runner (writes report.md + report_ai.md)."""
from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path


def _load_run():
    path = Path(__file__).with_name("tpl-cc-script-run.py")
    spec = importlib.util.spec_from_file_location("tpl_cc_script_run", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["tpl_cc_script_run"] = mod
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _fixture(root: Path) -> tuple[Path, Path]:
    mod = root / "play"
    design = mod / "design" / "server"
    design.mkdir(parents=True)
    (mod / "spec_index.md").write_text(
        "| 编号 | 实现功能 |\n| --- | --- |\n"
        "| `FAN-001` | 平胡 |\n| `FAN-002` | 自摸 |\n",
        encoding="utf-8",
    )
    (mod / "hld.md").write_text("series=`abmj`、game=`cdmj`\n", encoding="utf-8")
    (design / "M-fantype.md").write_text(
        "| SPEC | 符号 |\n| --- | --- |\n"
        "| `FAN-001` | `IsFanTypePingHu` |\n"
        "| `FAN-002` | `IsFanTypeZiMo` |\n",
        encoding="utf-8",
    )
    code = root / "code"
    src = code / "src" / "game_abmj" / "common_game"
    src.mkdir(parents=True)
    (src / "fan.cpp").write_text("bool IsFanTypePingHu() { return true; }\n", encoding="utf-8")
    return mod, code


class RunWritesReportsTests(unittest.TestCase):
    def test_writes_human_and_ai_reports(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            mod, code = _fixture(root)
            run = _load_run()
            rc = run.main(
                [
                    "--module-dir",
                    str(mod),
                    "--code-root",
                    str(code),
                    "--repo",
                    str(root),
                    "--profile",
                    "game-mahjong",
                ]
            )
            self.assertEqual(rc, 0)
            report = (mod / "runtime" / "completeness_check" / "report.md").read_text(
                encoding="utf-8"
            )
            ai = (mod / "runtime" / "completeness_check" / "report_ai.md").read_text(
                encoding="utf-8"
            )
            score = (mod / "runtime" / "completeness_check" / "score.yaml").read_text(
                encoding="utf-8"
            )
            self.assertIn("FAN-002", report)
            self.assertIn("FAN-002", ai)
            self.assertNotIn("FAN-001", ai)
            self.assertIn("落点覆盖", report)
            self.assertIn("实现深度", report)
            self.assertIn("landing:", score)
            self.assertIn("depth:", score)
            self.assertIn("gap:", score)
            self.assertNotIn("overall:", score)
            self.assertNotIn("参考", ai)
            self.assertNotIn("线上", ai)

    def test_all_gaps_exits_nonzero(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            mod = root / "play"
            design = mod / "design" / "server"
            design.mkdir(parents=True)
            (mod / "spec_index.md").write_text(
                "| 编号 | 实现功能 |\n| --- | --- |\n| `HU-001` | 天胡 |\n",
                encoding="utf-8",
            )
            (mod / "hld.md").write_text("series=`abmj`、game=`cdmj`\n", encoding="utf-8")
            (design / "M-hu.md").write_text("# no table\n", encoding="utf-8")
            code = root / "code"
            (code / "src" / "game_abmj" / "common_game").mkdir(parents=True)
            (code / "src" / "game_abmj" / "common_game" / "x.cpp").write_text("int x;\n", encoding="utf-8")
            run = _load_run()
            rc = run.main(
                [
                    "--module-dir",
                    str(mod),
                    "--code-root",
                    str(code),
                    "--repo",
                    str(root),
                ]
            )
            self.assertNotEqual(rc, 0)
            score = (mod / "runtime" / "completeness_check" / "score.yaml").read_text(
                encoding="utf-8"
            )
            self.assertIn("landing: null", score)
            self.assertNotIn("overall:", score)
            report = (mod / "runtime" / "completeness_check" / "report.md").read_text(
                encoding="utf-8"
            )
            self.assertIn("落点覆盖 —", report)

    def test_no_ai_report_flag(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            mod, code = _fixture(root)
            run = _load_run()
            rc = run.main(
                [
                    "--module-dir",
                    str(mod),
                    "--code-root",
                    str(code),
                    "--repo",
                    str(root),
                    "--no-ai-report",
                ]
            )
            self.assertEqual(rc, 0)
            self.assertTrue((mod / "runtime" / "completeness_check" / "report.md").is_file())
            self.assertFalse((mod / "runtime" / "completeness_check" / "report_ai.md").is_file())


class ScanCfgTests(unittest.TestCase):
    def test_empty_bundle_still_has_default_excludes(self):
        run = _load_run()
        cfg = run._scan_cfg({})
        self.assertIn("gan_yu", cfg["exclude_subdirs"])
        self.assertIn(".pb.cc", cfg["exclude_suffixes"])


if __name__ == "__main__":
    unittest.main()
