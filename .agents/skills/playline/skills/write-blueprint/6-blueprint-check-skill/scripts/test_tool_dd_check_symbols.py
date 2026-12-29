# -*- coding: utf-8 -*-
import importlib.util
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location("dd_sym", _HERE / "tool-dd-check-symbols.py")
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


class TestDdSymbols(unittest.TestCase):
    def test_dd_symbols_reads_headings_and_columns(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "dd_x.md").write_text(
                "## 1. 清单\n\n| 原子项 ID | 符号 |\n| --- | --- |\n| A | `FooBar` |\n\n"
                "### `Klass::Method`\n",
                encoding="utf-8",
            )
            got = _MOD.dd_symbols(d)
            self.assertIn("dd_x.md", got)
            self.assertIn("FooBar", got["dd_x.md"])
            self.assertIn("Klass::Method", got["dd_x.md"])

    def test_exists_accepts_stem_and_rejects_unknown(self):
        blob = "class FooBar { void DoThing(); };\nmessage MsgReal { }\n"
        self.assertTrue(_MOD.exists("GetFooBar", blob))
        self.assertTrue(_MOD.exists("MsgReal", blob))
        self.assertFalse(_MOD.exists("MsgAny", blob))
        self.assertFalse(_MOD.exists("KongStep", "class FooBar {};"))

    def test_cross_check_resolves_definition_and_flags_unknown(self):
        with tempfile.TemporaryDirectory() as td:
            module = Path(td)
            dd = module / "blueprint" / "server"
            dd.mkdir(parents=True)
            (dd / "dd_data.md").write_text(
                "| 原子项 ID | 字段 |\n| --- | --- |\n| A-1 | `GetFoo` |\n",
                encoding="utf-8",
            )
            (dd / "dd_step_play.md").write_text(
                "调用 `GetFoo` 与 `GetBar`。\n", encoding="utf-8"
            )
            registry, _ = _MOD.cross_check(module, dd, None)
            self.assertIn("GetFoo", registry["definitions"])
            self.assertEqual(registry["definitions"]["GetFoo"]["owner"], "dd_data.md")
            self.assertIn("dd_step_play.md", registry["definitions"]["GetFoo"]["consumers"])
            self.assertEqual([u["symbol"] for u in registry["unresolved"]], ["GetBar"])

    def test_comments_do_not_satisfy_symbol(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td)
            (src / "a.h").write_text("// FooBar\nclass RealType {};\n", encoding="utf-8")
            blob = _MOD.code_blob(src)
            self.assertFalse(_MOD.exists("FooBar", blob))
            self.assertTrue(_MOD.exists("RealType", blob))


if __name__ == "__main__":
    unittest.main()
