# -*- coding: utf-8 -*-
import sys
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import path_guard  # noqa: E402


class PathGuardTests(unittest.TestCase):
    def test_relative_resolves_under_module(self):
        with tempfile.TemporaryDirectory() as d:
            md = Path(d) / "run" / "1"
            out = path_guard.resolve_module_artifact(md, "blueprint/ir/x.md")
            self.assertEqual(out, (md / "blueprint" / "ir" / "x.md").resolve())

    def test_escape_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            md = Path(d) / "run" / "1"
            with self.assertRaises(ValueError):
                path_guard.resolve_module_artifact(md, "../../blueprint/x.md")

    def test_absolute_outside_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            md = Path(d) / "run" / "1"
            other = Path(d) / "blueprint" / "x.md"
            with self.assertRaises(ValueError):
                path_guard.resolve_module_artifact(md, str(other))

    def test_module_dir_from_stage_artifact(self):
        with tempfile.TemporaryDirectory() as d:
            md = Path(d) / "run" / "42332"
            art = md / "blueprint" / "server" / "dd_init.md"
            # 实现会 resolve 路径；macOS 的 /var 会变成 /private/var，比较前先 resolve
            self.assertEqual(path_guard.module_dir_from_path(art), md.resolve())

    def test_stray_stage_dirs(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "blueprint").mkdir()
            self.assertEqual(path_guard.stray_stage_dirs(root), [root / "blueprint"])

    def test_assert_under_run_accepts_inside(self):
        target = path_guard.XTEMP_DIR / "42332"
        self.assertEqual(path_guard.assert_under_run(target), target.resolve())

    def test_assert_under_run_accepts_repo_relative(self):
        rel = Path("run/42332")
        self.assertEqual(path_guard.assert_under_run(rel), (path_guard.ROOT / rel).resolve())

    def test_assert_under_run_rejects_escape(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(SystemExit):
                path_guard.assert_under_run(Path(d))
