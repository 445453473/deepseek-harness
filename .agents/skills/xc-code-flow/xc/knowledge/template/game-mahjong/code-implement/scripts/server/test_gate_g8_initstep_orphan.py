# -*- coding: utf-8 -*-
"""G8：② Step 已有 Judge/Execute 差异时，InitStep 禁再焊框架父类。"""
from __future__ import annotations

import importlib.util
import unittest


def _load():
    from pathlib import Path

    path = Path(__file__).with_name("gate-g8-codegen-hygiene.py")
    spec = importlib.util.spec_from_file_location("gate_g8", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


PLAY_JUDGE = """
class CommonGamePlayStep : public PlayStep {};
bool CommonGamePlayStep::Judge(int16_t seat) {
    if (IsDingQueMah(seat, mah)) return false;
    return PlayStep::Judge(seat);
}
"""

PLAY_STUB = """
class CommonGamePlayStep : public PlayStep {};
bool CommonGamePlayStep::Judge(int16_t seat) {
    return PlayStep::Judge(seat);
}
"""

INIT_PARENT = """
void CommonGameInit::InitStep(IGameInterface* gi) {
    auto* play = CreateStep<PlayStep>(gi);
    play->AddNext(action);
}
"""

INIT_OVERRIDE = """
void CommonGameInit::InitStep(IGameInterface* gi) {
    auto* play = CreateStep<CommonGamePlayStep>(gi);
    play->AddNext(action);
}
"""

TKONG_EXEC = """
class BoxTKongStep : public TKongStep {};
void BoxTKongStep::Execute() {
    SetHiddenAnGang(true);
    TKongStep::Execute();
}
"""

INIT_TKONG_PARENT = """
void CommonGameInit::InitStep(IGameInterface* gi) {
    auto* tk = CreateStep<TKongStep>(gi);
    tk->AddNext(action);
}
"""


class InitStepOrphanOverrideTests(unittest.TestCase):
    def test_play_judge_weld_parent_fails(self):
        mod = _load()
        errs: list[str] = []
        mod.check_initstep_orphan_override(
            INIT_PARENT,
            {"com_play.cpp": PLAY_JUDGE},
            "common_game_init.cpp",
            errs,
        )
        self.assertTrue(
            any(e.startswith("G8_INITSTEP_ORPHAN_OVERRIDE") for e in errs), errs
        )
        self.assertTrue(any("CommonGamePlayStep" in e for e in errs), errs)

    def test_play_judge_weld_override_passes(self):
        mod = _load()
        errs: list[str] = []
        mod.check_initstep_orphan_override(
            INIT_OVERRIDE,
            {"com_play.cpp": PLAY_JUDGE},
            "common_game_init.cpp",
            errs,
        )
        self.assertEqual(errs, [])

    def test_parent_only_judge_may_weld_parent(self):
        mod = _load()
        errs: list[str] = []
        mod.check_initstep_orphan_override(
            INIT_PARENT,
            {"com_play.cpp": PLAY_STUB},
            "common_game_init.cpp",
            errs,
        )
        self.assertEqual(errs, [])

    def test_tkong_exec_weld_parent_fails(self):
        mod = _load()
        errs: list[str] = []
        mod.check_initstep_orphan_override(
            INIT_TKONG_PARENT,
            {"com_kong.cpp": TKONG_EXEC},
            "common_game_init.cpp",
            errs,
        )
        self.assertTrue(
            any(e.startswith("G8_INITSTEP_ORPHAN_OVERRIDE") for e in errs), errs
        )
        self.assertTrue(any("BoxTKongStep" in e for e in errs), errs)

    def test_no_override_class_passes(self):
        mod = _load()
        errs: list[str] = []
        mod.check_initstep_orphan_override(
            INIT_PARENT, {}, "common_game_init.cpp", errs
        )
        self.assertEqual(errs, [])


if __name__ == "__main__":
    unittest.main()
