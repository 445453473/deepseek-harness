#!/usr/bin/env python3
"""tool-gr-check-kb-staleness 回归。"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-gr-check-kb-staleness.py")
SPEC = importlib.util.spec_from_file_location("kb_staleness", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class StalenessTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "kb" / "base" / "arch").mkdir(parents=True)
        (self.root / "src").mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def card(self, name: str, text: str) -> None:
        (self.root / "kb" / "base" / "arch" / name).write_text(text, encoding="utf-8")

    def cards(self) -> list[Path]:
        return MODULE.load_cards(self.root / "kb")

    def test_duplicate_rc(self) -> None:
        self.card("a.md", "一类：`RC-FOO`。\n")
        self.card("b.md", "一类：`RC-FOO`。\n")
        self.assertEqual(list(MODULE.duplicate_rc(self.cards())), ["RC-FOO"])

    def test_unique_rc_ok(self) -> None:
        self.card("a.md", "一类：`RC-FOO`。\n")
        self.card("b.md", "一类：`RC-BAR`。\n")
        self.assertEqual(MODULE.duplicate_rc(self.cards()), {})

    def test_missing_path(self) -> None:
        self.card("a.md", "对表 `mah_frame/base/base_define.h`。\n")
        self.assertEqual(
            MODULE.missing_paths(self.cards(), self.root / "src"),
            [{"card": "a.md", "path": "mah_frame/base/base_define.h"}],
        )

    def test_existing_path_ok(self) -> None:
        (self.root / "src" / "mah_frame" / "base").mkdir(parents=True)
        (self.root / "src" / "mah_frame" / "base" / "base_define.h").write_text("", encoding="utf-8")
        self.card("a.md", "对表 `mah_frame/base/base_define.h`。\n")
        self.assertEqual(MODULE.missing_paths(self.cards(), self.root / "src"), [])

    def test_missing_symbol(self) -> None:
        (self.root / "src" / "x.h").write_text("class FishStep {};\n", encoding="utf-8")
        self.card("a.md", "入口 `PlayStep`。\n")
        self.assertEqual(
            MODULE.missing_symbols(self.cards(), self.root / "src"),
            [{"card": "a.md", "symbol": "PlayStep"}],
        )

    def test_present_symbol_ok(self) -> None:
        (self.root / "src" / "x.cpp").write_text("void PlayStep() {}\n", encoding="utf-8")
        self.card("a.md", "入口 `PlayStep`。\n")
        self.assertEqual(MODULE.missing_symbols(self.cards(), self.root / "src"), [])

    def test_missing_anchor_call(self) -> None:
        (self.root / "src" / "x.h").write_text("class FooStep {};\n", encoding="utf-8")
        self.card("a.md", "锚：该口仍调用 `GetMinFan()`。\n")
        self.assertEqual(
            MODULE.missing_anchor_calls(self.cards(), self.root / "src"),
            [{"card": "a.md", "symbol": "GetMinFan"}],
        )

    def test_present_anchor_call_ok(self) -> None:
        (self.root / "src" / "x.cpp").write_text("int GetMinFan() { return 0; }\n", encoding="utf-8")
        self.card("a.md", "锚：该口仍调用 `GetMinFan()`。\n")
        self.assertEqual(MODULE.missing_anchor_calls(self.cards(), self.root / "src"), [])

    def test_missing_enum_ident(self) -> None:
        (self.root / "src" / "x.h").write_text("enum E { kGftidHu = 1 };\n", encoding="utf-8")
        self.card("a.md", "落点 `kGftidZiGang`。\n")
        self.assertEqual(
            MODULE.missing_enum_idents(self.cards(), self.root / "src"),
            [{"card": "a.md", "symbol": "kGftidZiGang"}],
        )

    def test_enum_ident_negative_example_skipped(self) -> None:
        (self.root / "src" / "x.h").write_text("enum E { kGftidHu = 1 };\n", encoding="utf-8")
        self.card("a.md", "拼写 `kGftidHu` ≠ `kGftidZiMo`。\n")
        self.assertEqual(MODULE.missing_enum_idents(self.cards(), self.root / "src"), [])


if __name__ == "__main__":
    unittest.main()
