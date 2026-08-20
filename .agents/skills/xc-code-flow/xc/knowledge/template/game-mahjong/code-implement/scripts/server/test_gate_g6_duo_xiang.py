# -*- coding: utf-8 -*-
"""G6：多响玩法禁止 SetDuoXiang(false)；单响仍要求 MISSING。"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).with_name("gate-g6-fan-weld.py")
    spec = importlib.util.spec_from_file_location("gate_g6_fan_weld", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _write_play(root: Path, *, multi: bool) -> None:
    word = "一炮多响" if multi else "一炮单响"
    (root / "hld.md").write_text("本玩法%s，点炮结算。\n" % word, encoding="utf-8")
    (root / "spec_index.md").write_text("| HU-001 | %s |\n" % word, encoding="utf-8")
    srv = root / "design" / "server"
    srv.mkdir(parents=True, exist_ok=True)
    (srv / "M-flow.md").write_text("行牌循环含%s。\n" % word, encoding="utf-8")


class DuoXiangWeldTests(unittest.TestCase):
    def test_multi_play_set_false_forbidden(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _write_play(root, multi=True)
            errs = []
            mod.check_duo_xiang_weld(
                "T031c 完成标准: SetDuoXiang(false) 落本卡",
                "void LoadBoxJsonConfig() { svr_cfg->SetDuoXiang(false); }\n",
                "",
                errs,
                logic_rel="common_game_logic.cpp",
                cfg_rel="server_config.cpp",
                module_dir=root,
            )
            self.assertTrue(
                any(e.startswith("G6_DUO_XIANG_FORBIDDEN") for e in errs), errs
            )
            self.assertFalse(
                any(e.startswith("G6_DUO_XIANG_MISSING") for e in errs), errs
            )

    def test_multi_play_no_set_false_passes(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _write_play(root, multi=True)
            errs = []
            mod.check_duo_xiang_weld(
                "T031c 完成标准: SetDuoXiang(false) 落本卡",
                "void LoadBoxJsonConfig() { svr_cfg->SetHuanzhangMode(1); }\n",
                "",
                errs,
                logic_rel="common_game_logic.cpp",
                cfg_rel="server_config.cpp",
                module_dir=root,
            )
            self.assertEqual(errs, [])

    def test_single_play_missing_set_false(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _write_play(root, multi=False)
            errs = []
            mod.check_duo_xiang_weld(
                "完成标准: 一炮单响须 SetDuoXiang(false)",
                "void LoadBoxJsonConfig() { svr_cfg->SetHuanzhangMode(1); }\n",
                "",
                errs,
                logic_rel="common_game_logic.cpp",
                cfg_rel="server_config.cpp",
                module_dir=root,
            )
            self.assertTrue(
                any(e.startswith("G6_DUO_XIANG_MISSING") for e in errs), errs
            )

    def test_single_play_has_set_false_passes(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _write_play(root, multi=False)
            errs = []
            mod.check_duo_xiang_weld(
                "完成标准: 一炮单响须 SetDuoXiang(false)",
                "void LoadBoxJsonConfig() { svr_cfg->SetDuoXiang(false); }\n",
                "",
                errs,
                logic_rel="common_game_logic.cpp",
                cfg_rel="server_config.cpp",
                module_dir=root,
            )
            self.assertEqual(errs, [])


if __name__ == "__main__":
    unittest.main()
