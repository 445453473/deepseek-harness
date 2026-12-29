# -*- coding: utf-8 -*-
import importlib.util
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location("stray", _HERE / "tool-common-check-stray-artifacts.py")
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


class StrayTests(unittest.TestCase):
    def test_root_stage_dir_blocks(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "blueprint" / "ir").mkdir(parents=True)
            self.assertEqual(_MOD.main(["--repo", str(root), "--gate"]), 1)

    def test_clean_root_passes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / ".xflow").mkdir()
            self.assertEqual(_MOD.main(["--repo", str(root), "--gate"]), 0)
