# -*- coding: utf-8 -*-
"""Regression: reset-run keeps upstream artifacts and never touches keep dirs."""
from __future__ import annotations

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

import importlib.util
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).resolve().parent / "tool-common-reset-run.py"
    spec = importlib.util.spec_from_file_location("clean_stage", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _touch(path: Path, text: str = "x\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _fixture(impl, name: str) -> Path:
    root = impl.REPO_ROOT / "run" / name
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    _touch(root / "brief" / "spec_index.md")
    _touch(root / "brief" / "spec_config.md")
    _touch(root / "2-spec-check" / impl.SPEC_CHECK_REPORT)
    _touch(root / "2-spec-check" / "runtime" / "spec_check" / "mechanical.md")
    _touch(root / "contract" / "hld.md")
    _touch(root / "contract" / "protocol" / "demo.proto")
    _touch(root / "contract" / "runtime" / "delta_flow.md")
    _touch(root / "design_server.md")
    _touch(root / "design" / "server" / "M-flow.md")
    _touch(root / "blueprint" / "server" / "dd_data.md")
    _touch(root / "blueprint" / "test" / "7-check" / "PLAN.md")
    _touch(root / "blueprint" / "runtime" / "test" / "7-check" / "status.json", "{}\n")
    _touch(root / "blueprint" / "runtime" / "analysis" / "findings.json")
    _touch(root / "land-source" / "reports" / "quality_report.md")
    _touch(root / "replay-table" / "5-run" / "report.md")
    _touch(root / "replay-table" / "test" / "placeholder.json", "{}\n")
    _touch(root / "accept-build" / "runtime" / "verify_plan.json", "{}\n")
    _touch(root / "land-source" / "runtime" / "analysis_findings.json")
    _touch(root / "task_server.md")
    _touch(root / "runtime" / "tasks" / "server" / "T001.yaml")
    _touch(root / "runtime" / "tasks" / "server" / "parallel_waves.yaml")
    _touch(root / "runtime" / "implement_report.md")
    _touch(root / "runtime" / "gates" / "server" / "g1.txt")
    _touch(root / "test_verify_report.md")
    _touch(root / "runtime" / "gates" / "server" / "verify" / "out.txt")
    _touch(root / "runtime" / "gates" / "proto" / "proto-verify-result.json")
    _touch(root / "runtime" / "gates" / "localdev" / "sync" / "sync-result.json")
    _touch(root / "runtime" / "artifact_stamps.json", "{}\n")
    (root / "_meta").mkdir()
    _touch(root / "_meta" / "keep.txt")
    (root / "ref_compare").mkdir()
    _touch(root / "ref_compare" / "tool.py")
    return root


class CleanStageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.impl = _load()
        self.root = _fixture(self.impl, "_tmp_clean_stage")
        _touch(self.root / "change.yaml", "logic_series: \"x\"\n")

    def tearDown(self) -> None:
        if self.root.exists():
            shutil.rmtree(self.root)
        code = self.root.parent / "_tmp_clean_code"
        if code.exists():
            shutil.rmtree(code)
        base = self.root.parent / "_tmp_clean_base"
        if base.exists():
            shutil.rmtree(base)
        for rel in (
            Path("stable") / "unknown" / self.root.name,
            Path("stable") / "x" / self.root.name,
            Path("stable") / "x" / "_tmp_clean_base",
        ):
            path = self.root.parent / rel
            if path.exists():
                shutil.rmtree(path)
        for series in ("unknown", "x"):
            parent = self.root.parent / "stable" / series
            if parent.is_dir() and not any(parent.iterdir()):
                parent.rmdir()

    def test_with_code_requires_yes_and_only_deletes_game_dir(self):
        series = self.root.parent / "_tmp_clean_code" / "game_x"
        game = series / "x_server"
        sibling = series / "y_server"
        game.mkdir(parents=True)
        sibling.mkdir(parents=True)
        (game / "a.cpp").write_text("x", encoding="utf-8")
        (sibling / "b.cpp").write_text("x", encoding="utf-8")
        base = ["--from", "contract", "--module-dir", str(self.root), "--with-code",
                "--game-dir", str(game), "--no-backup", "--no-reset-phase"]
        self.assertEqual(self.impl.main(base), 2)
        self.assertTrue(game.is_dir())
        self.assertEqual(self.impl.main(base + ["--yes"]), 0)
        self.assertFalse(game.exists())
        self.assertTrue(sibling.is_dir())

    def test_series_delete_requires_whole_series(self):
        series = self.root.parent / "_tmp_clean_code" / "game_x"
        series.mkdir(parents=True)
        base = ["--from", "contract", "--module-dir", str(self.root), "--with-code",
                "--series-dir", str(series), "--yes", "--no-backup", "--no-reset-phase"]
        self.assertEqual(self.impl.main(base), 2)
        self.assertTrue(series.is_dir())
        self.assertEqual(self.impl.main(base + ["--whole-series"]), 0)
        self.assertFalse(series.exists())

    def test_default_backup_root_follows_env(self) -> None:
        archive = Path(tempfile.mkdtemp(prefix="xc-archive-")).resolve()
        old = os.environ.get("XFLOW_ARCHIVE_ROOT")
        os.environ["XFLOW_ARCHIVE_ROOT"] = str(archive)
        try:
            root = Path(self.impl.default_backup_root()).resolve()
        finally:
            if old is None:
                os.environ.pop("XFLOW_ARCHIVE_ROOT", None)
            else:
                os.environ["XFLOW_ARCHIVE_ROOT"] = old
            shutil.rmtree(archive, ignore_errors=True)
        self.assertTrue(root.is_absolute())
        self.assertEqual(root, archive)
        self.assertFalse(root.is_relative_to(self.impl.REPO_ROOT.resolve()))

    def _run(self, frm: str) -> int:
        return self.impl.main(
            [
                "--from",
                frm,
                "--module-dir",
                str(self.root),
                "--no-backup",
                "--no-reset-phase",
            ]
        )

    def test_from_3_drops_design_keeps_downstream(self):
        self.assertEqual(self._run("3"), 0)
        self.assertTrue((self.root / "contract" / "hld.md").is_file())
        self.assertFalse((self.root / "blueprint").exists())
        self.assertTrue((self.root / "land-source").is_dir())
        self.assertTrue((self.root / "replay-table" / "5-run" / "report.md").is_file())
        self.assertTrue((self.root / "test_verify_report.md").is_file())
        self.assertTrue((self.root / "_meta" / "keep.txt").is_file())
        self.assertTrue((self.root / "ref_compare" / "tool.py").is_file())
        stale = (self.root / "runtime" / "clean_stale.yaml").read_text(encoding="utf-8")
        self.assertIn("land-source", stale)
        self.assertIn("replay-table", stale)
        self.assertIn("accept-build", stale)
        self.assertIn("report_hash", stale)
        self.assertIn("event_id", stale)

    def test_from_3_drops_hld_keeps_design(self):
        self.assertEqual(self._run("contract"), 0)
        self.assertTrue((self.root / "brief" / "spec_index.md").is_file())
        self.assertTrue((self.root / "2-spec-check" / "spec_check_report.md").is_file())
        self.assertFalse((self.root / "contract" / "hld.md").exists())
        self.assertFalse((self.root / "contract" / "protocol").exists())
        self.assertFalse((self.root / "contract" / "runtime" / "delta_flow.md").exists())
        self.assertTrue((self.root / "design_server.md").is_file())
        self.assertTrue((self.root / "task_server.md").is_file())
        self.assertTrue((self.root / "runtime" / "artifact_stamps.json").is_file())

    def test_from_checked_drops_spec_keeps_arch(self):
        self.assertEqual(self._run("checked"), 0)
        self.assertFalse((self.root / "brief").exists())
        self.assertFalse((self.root / "2-spec-check").exists())
        self.assertTrue((self.root / "contract" / "hld.md").is_file())

    def test_from_1_drops_specs_and_old_check_dir(self):
        self.assertEqual(self._run("1"), 0)
        self.assertFalse((self.root / "brief").exists())
        self.assertFalse((self.root / "2-spec-check").exists())
        self.assertTrue((self.root / "contract" / "hld.md").is_file())
        self.assertTrue((self.root / "_meta" / "keep.txt").is_file())

    def test_from_4_drops_code_keeps_rule_and_verify(self):
        self.assertEqual(self._run("4"), 0)
        self.assertFalse((self.root / "land-source").exists())
        self.assertTrue((self.root / "blueprint" / "test" / "7-check" / "PLAN.md").is_file())
        self.assertTrue((self.root / "replay-table" / "5-run" / "report.md").is_file())
        self.assertTrue((self.root / "accept-build" / "runtime" / "verify_plan.json").is_file())
        stale = (self.root / "runtime" / "clean_stale.yaml").read_text(encoding="utf-8")
        self.assertIn("replay-table", stale)
        self.assertIn("accept-build", stale)

    def test_from_5_only_drops_rule_test(self):
        self.assertEqual(self._run("5"), 0)
        self.assertFalse((self.root / "replay-table").exists())
        self.assertTrue((self.root / "land-source").is_dir())
        self.assertTrue((self.root / "accept-build" / "runtime" / "verify_plan.json").is_file())
        self.assertTrue((self.root / "test_verify_report.md").is_file())
        stale = (self.root / "runtime" / "clean_stale.yaml").read_text(encoding="utf-8")
        self.assertIn("accept-build", stale)

    def test_from_6_only_drops_verify(self):
        self.assertEqual(self._run("6"), 0)
        self.assertTrue((self.root / "contract" / "hld.md").is_file())
        self.assertTrue((self.root / "replay-table" / "5-run" / "report.md").is_file())
        self.assertFalse((self.root / "accept-build").exists())
        self.assertFalse((self.root / "test_verify_report.md").exists())
        self.assertFalse((self.root / "runtime" / "gates" / "server" / "verify").exists())
        self.assertFalse((self.root / "runtime" / "gates" / "proto").exists())
        self.assertFalse((self.root / "runtime" / "gates" / "localdev").exists())
        self.assertFalse((self.root / "runtime" / "clean_stale.yaml").exists())

    def test_old_stage_numbers_are_rejected(self):
        self.assertEqual(self._run("7"), 2)
        self.assertEqual(self._run("5-task"), 2)
        self.assertEqual(self._run("land-source"), 2)
        self.assertTrue((self.root / "land-source").is_dir())
        self.assertTrue((self.root / "replay-table").is_dir())

    def test_dry_run_keeps_files(self):
        rc = self.impl.main(
            [
                "--from",
                "2",
                "--module-dir",
                str(self.root),
                "--dry-run",
                "--no-backup",
                "--no-reset-phase",
            ]
        )
        self.assertEqual(rc, 0)
        self.assertTrue((self.root / "contract" / "hld.md").is_file())

    def test_variant_keeps_base_baseline_and_rejects_whole_series(self):
        _touch(
            self.root / "change.yaml",
            "delta_of: \"_tmp_clean_base\"\nlogic_series: \"x\"\n",
        )
        base = self.root.parent / "stable" / "x" / "_tmp_clean_base"
        _touch(base / "proto_baseline.json", "{}\n")
        series = self.root.parent / "_tmp_clean_code" / "game_x"
        _touch(series / "x_server" / "main.cpp")
        rc = self.impl.main(
            [
                "--all",
                "--module-dir",
                str(self.root),
                "--no-backup",
                "--with-code",
                "--series-dir",
                str(series),
                "--whole-series",
                "--yes",
            ]
        )
        self.assertEqual(rc, 2)
        self.assertTrue(base.exists())

    def test_all_removes_baseline(self):
        baseline = self.root.parent / "stable" / "x" / self.root.name
        _touch(baseline / "proto_baseline.json", "{}\n")
        rc = self.impl.main(
            [
                "--all",
                "--module-dir",
                str(self.root),
                "--no-backup",
                "--no-reset-phase",
            ]
        )
        self.assertEqual(rc, 0)
        self.assertFalse(baseline.exists())

    def test_from_4_code_alias(self):
        self.assertEqual(self._run("land-source"), 0)
        self.assertFalse((self.root / "land-source").exists())
        self.assertTrue((self.root / "blueprint" / "server" / "dd_data.md").is_file())
        self.assertTrue((self.root / "test_verify_report.md").is_file())

    def test_unknown_stage(self):
        self.assertEqual(
            self.impl.main(
                ["--from", "nope", "--module-dir", str(self.root), "--no-reset-phase"]
            ),
            2,
        )


if __name__ == "__main__":
    unittest.main()
