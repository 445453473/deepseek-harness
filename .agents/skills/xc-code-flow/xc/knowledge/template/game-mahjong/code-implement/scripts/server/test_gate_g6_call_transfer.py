# -*- coding: utf-8 -*-
"""RC-SETTLE-AXIS：多响轴下，转移类分项落地须有轴分支（函数名不写死）。"""
from __future__ import annotations

import importlib.util
import unittest


def _load():
    from pathlib import Path

    path = Path(__file__).with_name("gate-g6-fan-weld.py")
    spec = importlib.util.spec_from_file_location("gate_g6_fan_weld", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


NO_BRANCH = """
void CommonGameServerData::DoCallTransfer(int16_t from, int16_t to) {
    int32_t gang = GetGangScore(from);
    AddWinLost(from, -gang);
    AddWinLost(to, gang);
}
"""

WITH_BRANCH = """
void CommonGameServerData::DoCallTransfer(int16_t from, int16_t to) {
    if (GetSvrCfg()->IsDuoXiang() && CountHuSeats() > 1) return;
    int32_t gang = GetGangScore(from);
    AddWinLost(from, -gang);
    AddWinLost(to, gang);
}
"""

ALT_NAME_NO_BRANCH = """
void CommonGameServerData::ApplyHuJiaoZhuanYi(int16_t from, int16_t to) {
    AddWinLost(from, -GetGangScore(from));
    AddWinLost(to, GetGangScore(from));
}
"""

STUB = """
void CommonGameServerData::DoCallTransfer(int16_t from, int16_t to) {
    (void)from; (void)to;
}
"""

UNRELATED = """
void CommonGameServerData::CalcLiuJuHuaZhu(int16_t seat) {
    AddWinLost(seat, -32);
}
"""


class SettleAxisExceptionTests(unittest.TestCase):
    def test_multi_transfer_without_axis_branch_fails(self):
        mod = _load()
        errs: list[str] = []
        mod.check_settle_axis_exception(
            NO_BRANCH, "multi", "common_game_server_data.cpp", errs
        )
        self.assertTrue(
            any(e.startswith("G6_SETTLE_AXIS_NO_BRANCH") for e in errs), errs
        )

    def test_alt_transfer_name_without_branch_fails(self):
        mod = _load()
        errs: list[str] = []
        mod.check_settle_axis_exception(
            ALT_NAME_NO_BRANCH, "multi", "common_game_server_data.cpp", errs
        )
        self.assertTrue(
            any(e.startswith("G6_SETTLE_AXIS_NO_BRANCH") for e in errs), errs
        )
        self.assertTrue(any("ApplyHuJiaoZhuanYi" in e for e in errs), errs)

    def test_multi_with_axis_branch_passes(self):
        mod = _load()
        errs: list[str] = []
        mod.check_settle_axis_exception(
            WITH_BRANCH, "multi", "common_game_server_data.cpp", errs
        )
        self.assertEqual(errs, [])

    def test_single_axis_skips(self):
        mod = _load()
        errs: list[str] = []
        mod.check_settle_axis_exception(
            NO_BRANCH, "single", "common_game_server_data.cpp", errs
        )
        self.assertEqual(errs, [])

    def test_stub_skips(self):
        mod = _load()
        errs: list[str] = []
        mod.check_settle_axis_exception(
            STUB, "multi", "common_game_server_data.cpp", errs
        )
        self.assertEqual(errs, [])

    def test_unrelated_settle_fn_skips(self):
        mod = _load()
        errs: list[str] = []
        mod.check_settle_axis_exception(
            UNRELATED, "multi", "common_game_server_data.cpp", errs
        )
        self.assertEqual(errs, [])


if __name__ == "__main__":
    unittest.main()
