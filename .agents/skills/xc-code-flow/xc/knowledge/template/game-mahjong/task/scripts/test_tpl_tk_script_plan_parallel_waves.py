# -*- coding: utf-8 -*-
"""5-task 波次：Hu focus / domain_cards / 禁止整本 design_server。"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


def _load_waves():
    path = (
        Path(__file__).resolve().parent
        / "server"
        / "tpl-tk-script-plan-parallel-waves.py"
    )
    spec = importlib.util.spec_from_file_location("plan_task_waves", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class TaskWavePlanPromptTests(unittest.TestCase):
    def test_hu_focus_requires_testhu(self):
        mod = _load_waves()
        focus = mod._step_focus("M-step-fw-mah-hu")
        self.assertIn("TestHu", focus)
        self.assertIn("CheckHu", focus)
        self.assertNotIn("定缺", focus)
        cards = mod._domain_cards_for_stem("M-step-fw-mah-hu")
        self.assertLessEqual(len(cards), 2)
        self.assertTrue(any("algorithm" in c for c in cards), cards)

    def test_kong_focus_keeps_two_judge(self):
        mod = _load_waves()
        focus = mod._step_focus("M-step-fw-mah-kong")
        self.assertIn("②", focus)
        self.assertIn("①", focus)
        self.assertNotIn("OP-027", focus)
        self.assertNotIn("定缺", focus)
        self.assertNotIn("擦挂", focus)

    def test_w1_drops_design_server_from_must_read(self):
        mod = _load_waves()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            srv = root / "design" / "server"
            srv.mkdir(parents=True)
            (srv / "M-step-fw-mah-hu.md").write_text("# hu\n", encoding="utf-8")
            waves = mod.build_server_waves(8, False, root)
            units = []
            for w in waves:
                if str(w.get("wave_id", "")).startswith("W1"):
                    units.extend(w.get("units") or [])
            hu = next(
                u
                for u in units
                if "hu" in str(u.get("shard_id") or "").lower()
                and "choose" not in str(u.get("shard_id") or "").lower()
            )
            self.assertNotIn("design_server.md", hu.get("must_read") or [])
            self.assertIn("TestHu", hu.get("focus") or "")
            self.assertTrue(hu.get("domain_cards"))

    def test_closing_card_is_profile_short(self):
        mod = _load_waves()
        self.assertTrue(mod.CLOSING_CARD.endswith("fw-mah-tk-closing-short.md"))
        card = (
            Path(__file__).resolve().parents[4]
            / "frameworks"
            / "server"
            / "game-mahjong"
            / "base"
            / "mahs"
            / "fw-mah-tk-closing-short.md"
        )
        self.assertTrue(card.is_file(), card)
        body = card.read_text(encoding="utf-8")
        self.assertIn("Msg*", body)
        self.assertIn("T020", body)
        self.assertIn("②", body)
        for tok in ("擦挂", "定缺", "飘"):
            self.assertNotIn(tok, body, tok)


if __name__ == "__main__":
    unittest.main()
