# -*- coding: utf-8 -*-
import importlib.util
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location("docker_build", _HERE / "tool-ci-run-docker-build.py")
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


class CleanBuildCacheTests(unittest.TestCase):
    def test_removes_cache_and_cmake_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "build" / "CMakeFiles").mkdir(parents=True)
            (root / "build" / "CMakeCache.txt").write_text("cache", encoding="utf-8")
            removed = _MOD.clean_stale_build(root)
            self.assertEqual(len(removed), 2)
            self.assertFalse((root / "build" / "CMakeCache.txt").exists())
            self.assertFalse((root / "build" / "CMakeFiles").exists())

    def test_keeps_when_no_cache(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "build").mkdir()
            self.assertEqual(_MOD.clean_stale_build(root), [])
