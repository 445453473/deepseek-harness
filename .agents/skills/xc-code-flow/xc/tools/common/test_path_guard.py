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
            md = Path(d) / "xtemp" / "1"
            out = path_guard.resolve_module_artifact(md, "3-design/ir/x.md")
            self.assertEqual(out, (md / "3-design" / "ir" / "x.md").resolve())

    def test_escape_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            md = Path(d) / "xtemp" / "1"
            with self.assertRaises(ValueError):
                path_guard.resolve_module_artifact(md, "../../3-design/x.md")

    def test_absolute_outside_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            md = Path(d) / "xtemp" / "1"
            other = Path(d) / "3-design" / "x.md"
            with self.assertRaises(ValueError):
                path_guard.resolve_module_artifact(md, str(other))

    def test_module_dir_from_stage_artifact(self):
        with tempfile.TemporaryDirectory() as d:
            md = Path(d) / "xtemp" / "42332"
            art = md / "3-design" / "server" / "dd_init.md"
            # 实现会 resolve 路径；macOS 的 /var 会变成 /private/var，比较前先 resolve
            self.assertEqual(path_guard.module_dir_from_path(art), md.resolve())

    def test_stray_stage_dirs(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "3-design").mkdir()
            self.assertEqual(path_guard.stray_stage_dirs(root), [root / "3-design"])

    def test_assert_under_xtemp_accepts_inside(self):
        target = path_guard.XTEMP_DIR / "42332"
        self.assertEqual(path_guard.assert_under_xtemp(target), target.resolve())

    def test_assert_under_xtemp_accepts_repo_relative(self):
        rel = Path("xtemp/42332")
        self.assertEqual(path_guard.assert_under_xtemp(rel), (path_guard.ROOT / rel).resolve())

    def test_assert_under_xtemp_rejects_escape(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(SystemExit):
                path_guard.assert_under_xtemp(Path(d))
