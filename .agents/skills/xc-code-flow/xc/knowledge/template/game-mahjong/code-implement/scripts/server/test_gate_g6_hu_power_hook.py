# -*- coding: utf-8 -*-
"""G6：发权须 TestHu；Judge* 禁调 CheckHu。"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).with_name("gate-g6-fan-weld.py")
    spec = importlib.util.spec_from_file_location("gate_g6_fan_weld", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


ALGO_H = """
class CommonGameFanFuncParams : public TFanFuncParams {};
virtual std::unique_ptr<TFanFuncParams> NewFanFuncParams();
virtual bool TestFan(TFanFuncParams* hp, TFanCnts& ftcnts, int64_t& point);
"""
ALGO_CPP = """
std::unique_ptr<TFanFuncParams> CommonGameAlgorithm::NewFanFuncParams() {
    return std::unique_ptr<TFanFuncParams>(new CommonGameFanFuncParams());
}
bool CommonGameAlgorithm::TestFan(TFanFuncParams* hp, TFanCnts& ftcnts, int64_t& point) {
    return true;
}
"""


class HuPowerHookTests(unittest.TestCase):
    def test_checkhu_only_factory_fails_new_fan_params(self):
        mod = _load()
        hu_h = "virtual void CheckHu(int16_t seat) override;"
        hu_cpp = """
void CommonGameHuStep::CheckHu(int16_t seat) {
    auto params = GetAlgorithm()->NewFanFuncParams();
}
"""
        errs = []
        mod.check_hu_new_fan_params(
            ALGO_H, ALGO_CPP, hu_cpp, hu_h, errs, algo_rel="algo", hu_rel="hu.cpp"
        )
        self.assertTrue(any(e.startswith("G6_HU_NEW_FAN_PARAMS") for e in errs), errs)

    def test_testhu_factory_passes_new_fan_params(self):
        mod = _load()
        hu_h = "virtual bool TestHu(int16_t seat) override;"
        hu_cpp = """
bool CommonGameHuStep::TestHu(int16_t seat) {
    auto params = GetAlgorithm()->NewFanFuncParams();
    return true;
}
"""
        errs = []
        mod.check_hu_new_fan_params(
            ALGO_H, ALGO_CPP, hu_cpp, hu_h, errs, algo_rel="algo", hu_rel="hu.cpp"
        )
        self.assertEqual(errs, [])

    def test_judge_calls_checkhu_fails(self):
        mod = _load()
        hu_cpp = """
bool CommonGameHuStep::JudgeSelf(int16_t seat) {
    CheckHu(seat);
    return true;
}
"""
        errs = []
        mod.check_hu_power_in_checkhu(hu_cpp, errs, hu_rel="hu.cpp")
        self.assertTrue(any(e.startswith("G6_HU_POWER_IN_CHECKHU") for e in errs), errs)

    def test_judge_delegates_testhu_passes(self):
        mod = _load()
        hu_cpp = """
bool CommonGameHuStep::JudgeSelf(int16_t seat) {
    return TestHu(seat);
}
"""
        errs = []
        mod.check_hu_power_in_checkhu(hu_cpp, errs, hu_rel="hu.cpp")
        self.assertEqual(errs, [])


if __name__ == "__main__":
    unittest.main()
