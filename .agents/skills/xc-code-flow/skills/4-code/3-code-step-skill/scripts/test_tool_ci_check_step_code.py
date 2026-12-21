# -*- coding: utf-8 -*-
import importlib.util
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location("check_step", _HERE / "tool-ci-check-step-code.py")
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


class CheckStepCodeTests(unittest.TestCase):
    def _run(self, root: Path, dirs: list[Path]) -> int:
        old = _MOD.step_dirs
        _MOD.step_dirs = lambda cr, s, g: dirs
        try:
            return _MOD.main(["--code-root", str(root), "--series", "hzmj", "--game", "xiaoshanmj"])
        finally:
            _MOD.step_dirs = old

    def test_missing_include_fails(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            src = root / "src"
            d1 = src / "game_hzmj" / "common_game" / "com_game"
            d1.mkdir(parents=True)
            (d1 / "a.h").write_text('#include "game_hzmj/common_game/com_game/nope.h"\n', encoding="utf-8")
            self.assertEqual(self._run(root, [d1]), 1)

    def test_duplicate_class_fails(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            src = root / "src"
            d1 = src / "game_hzmj" / "common_game" / "com_game"
            d2 = src / "game_hzmj" / "xiaoshanmj_server" / "com_game"
            d1.mkdir(parents=True)
            d2.mkdir(parents=True)
            (d1 / "a.h").write_text("class Dup { };\n", encoding="utf-8")
            (d2 / "b.h").write_text("class Dup { };\n", encoding="utf-8")
            self.assertEqual(self._run(root, [d1, d2]), 1)

    def test_clean_passes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            src = root / "src"
            d1 = src / "game_hzmj" / "common_game" / "com_game"
            d1.mkdir(parents=True)
            (d1 / "a.h").write_text("class Only { };\n", encoding="utf-8")
            self.assertEqual(self._run(root, [d1]), 0)
