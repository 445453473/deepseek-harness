# -*- coding: utf-8 -*-
"""契约测试：dd 调用参数个数与头文件/宏声明一致；AutoProperty 生成口与变参/出参不误报。"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-dd-check-symbols.py")
SPEC = importlib.util.spec_from_file_location("dd_check_symbols", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)

HEADER = """
#define LOGE(os, errcode) write(os, errcode)
class A {
 public:
    void Foo(int a, int b);
    void Bar();
    void Fill(int a, Out& out);
    AutoProperty(int32_t, chips, Chips);
    // 注释里的调用 GetSvrData()->GetIsWaitState( 不应被当成声明
};
"""

DOC_OK = """
1. `Foo(1, 2)`；`Bar()`；`Fill(1, x)`；`GetChips()`；`LOGE(a, b)`
"""

DOC_BAD = """
1. `Foo(1)`；`LOGE(a)`
"""


class CallArityTest(unittest.TestCase):
    def _env(self, tmp: str, doc: str):
        root = Path(tmp)
        src = root / "src"
        (src / "frame").mkdir(parents=True)
        (src / "frame" / "a.h").write_text(HEADER, encoding="utf-8")
        dd = root / "dd"
        dd.mkdir()
        (dd / "dd_x.md").write_text(doc, encoding="utf-8")
        return dd, src

    def test_param_count_and_split(self):
        self.assertEqual(MODULE._param_count(""), 0)
        self.assertEqual(MODULE._param_count("void"), 0)
        self.assertEqual(MODULE._param_count("int a, int b"), 2)
        self.assertEqual(MODULE._param_count("std::map<int,int> m, int n"), 2)

    def test_ok_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            dd, src = self._env(tmp, DOC_OK)
            self.assertEqual(MODULE.call_arity_issues(dd, src), [])

    def test_empty_paren_entry_marker_is_not_a_call(self):
        header = "class A {\n public:\n    void OnRelink(int seat);\n    void Foo(int a, int b);\n};\n"
        doc = "差量 `OnRelink()`\n1. `OnRelink(seat)`\n1. `Foo(1)`\n"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src"
            (src / "frame").mkdir(parents=True)
            (src / "frame" / "a.h").write_text(header, encoding="utf-8")
            dd = root / "dd"
            dd.mkdir()
            (dd / "dd_x.md").write_text(doc, encoding="utf-8")
            issues = MODULE.call_arity_issues(dd, src)
        joined = "\n".join(issues)
        self.assertNotIn("OnRelink", joined)
        self.assertIn("Foo", joined)

    def test_bad_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            dd, src = self._env(tmp, DOC_BAD)
            issues = MODULE.call_arity_issues(dd, src)
            joined = "\n".join(issues)
            self.assertIn("Foo", joined)
            self.assertIn("LOGE", joined)


if __name__ == "__main__":
    unittest.main(verbosity=2)
