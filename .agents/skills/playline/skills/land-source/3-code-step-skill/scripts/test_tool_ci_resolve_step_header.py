# -*- coding: utf-8 -*-
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location("resolve_header", _HERE / "tool-ci-resolve-step-header.py")
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


class ResolveHeaderTests(unittest.TestCase):
    def test_find_by_class_name(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            com = root / "src" / "game_hzmj" / "common_game" / "com_game"
            com.mkdir(parents=True)
            (com / "common_game_com_action.h").write_text(
                "class BoxActionStep {};\nclass BoxHuStep {};\n", encoding="utf-8")
            old = _MOD.common_com_dir
            _MOD.common_com_dir = lambda cr, s: com
            try:
                rc = _MOD.main(["--code-root", str(root), "--series", "hzmj", "--class", "BoxHuStep"])
            finally:
                _MOD.common_com_dir = old
            self.assertEqual(rc, 0)

    def test_missing_class_fails(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            com = root / "src" / "game_hzmj" / "common_game" / "com_game"
            com.mkdir(parents=True)
            old = _MOD.common_com_dir
            _MOD.common_com_dir = lambda cr, s: com
            try:
                rc = _MOD.main(["--code-root", str(root), "--series", "hzmj", "--class", "BoxNope"])
            finally:
                _MOD.common_com_dir = old
            self.assertEqual(rc, 1)
