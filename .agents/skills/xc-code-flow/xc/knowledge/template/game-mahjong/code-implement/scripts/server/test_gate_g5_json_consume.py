# -*- coding: utf-8 -*-
"""G5：Logic LoadBoxJsonConfig 须 contains hld §3.1 每个 JSON key。"""
from __future__ import annotations

import importlib.util
import unittest


def _load():
    from pathlib import Path

    path = Path(__file__).with_name("gate-g5-config-parent-fields.py")
    spec = importlib.util.spec_from_file_location("gate_g5_config", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


HLD_KEYS = ("round_count", "timely_rain", "huanzhang_mode")


class LoadBoxJsonConsumeTests(unittest.TestCase):
    def test_missing_hld_keys_fails(self):
        mod = _load()
        text = """
void CommonGameLogic::LoadBoxJsonConfig(const json& config) {
    if (config.contains("huanzhang_mode")) {
        GetSvrCfg()->SetHuanzhangMode(config["huanzhang_mode"].get<int>());
    }
}
"""
        errs = mod.check_logic_loadbox_json(
            text, list(HLD_KEYS), "common_game_logic.cpp"
        )
        self.assertTrue(any("G5_JSON_KEY_MISSING" in e for e in errs), errs)
        self.assertTrue(any("round_count" in e for e in errs), errs)
        self.assertTrue(any("timely_rain" in e for e in errs), errs)

    def test_all_keys_consumed_passes(self):
        mod = _load()
        text = """
void CommonGameLogic::LoadBoxJsonConfig(const json& config) {
    if (config.contains("round_count")) {
        GetSvrCfg()->SetRoundCount(config["round_count"].get<int>());
    }
    if (config.contains("timely_rain")) {
        GetSvrCfg()->SetTimelyRain(config["timely_rain"].get<bool>());
    }
    int hz = SafeGetJsonInt64(config, "huanzhang_mode");
    GetSvrCfg()->SetHuanzhangMode(hz);
}
"""
        errs = mod.check_logic_loadbox_json(
            text, list(HLD_KEYS), "common_game_logic.cpp"
        )
        self.assertEqual(errs, [])

    def test_no_loadbox_fn_skips(self):
        mod = _load()
        text = """
void CommonGameLogic::OnGameStart() {
    GetSvrCfg()->InitConfigByBox(4);
}
"""
        errs = mod.check_logic_loadbox_json(
            text, list(HLD_KEYS), "common_game_logic.cpp"
        )
        self.assertEqual(errs, [])

    def test_empty_hld_keys_skips(self):
        mod = _load()
        text = """
void CommonGameLogic::LoadBoxJsonConfig(const json& config) {
    if (config.contains("foo")) {}
}
"""
        self.assertEqual(
            mod.check_logic_loadbox_json(text, [], "common_game_logic.cpp"),
            [],
        )


if __name__ == "__main__":
    unittest.main()
