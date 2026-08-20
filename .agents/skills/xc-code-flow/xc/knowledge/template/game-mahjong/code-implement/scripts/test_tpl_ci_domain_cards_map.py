# -*- coding: utf-8 -*-
"""Hu 写码卡须分到 algorithm-short（发权 TestHu），不能只落到 step_generic。"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).with_name("tpl-ci-script-export-task-cards.py")
    spec = importlib.util.spec_from_file_location("export_task_cards", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class HuDomainCardsTests(unittest.TestCase):
    def test_checkhu_goal_gets_algorithm_short(self):
        mod = _load()
        cards = mod._domain_cards_for(
            "P0 落地 CheckHu `src/game_scmj/common_game/com_game/common_game_com_hu.cpp`",
            "game-mahjong",
        )
        self.assertLessEqual(len(cards), 2)
        joined = " ".join(cards)
        self.assertIn("algorithm", joined)
        self.assertIn("step-types", joined)


class ClosingCardTests(unittest.TestCase):
    def test_ci_closing_requires_two_override(self):
        card = (
            Path(__file__).resolve().parents[4]
            / "frameworks"
            / "server"
            / "game-mahjong"
            / "base"
            / "mahs"
            / "fw-mah-ci-closing-short.md"
        )
        self.assertTrue(card.is_file(), card)
        body = card.read_text(encoding="utf-8")
        self.assertIn("②", body)
        self.assertIn("override", body)
        self.assertIn("仅当本卡策略为 ②", body)
        self.assertIn("① 卡保持空 stub", body)
        self.assertNotIn("禁止空 stub 交差", body)
        for tok in ("TestHu", "擦挂", "定缺", "若本卡涉及胡"):
            self.assertNotIn(tok, body, tok)


if __name__ == "__main__":
    unittest.main()
