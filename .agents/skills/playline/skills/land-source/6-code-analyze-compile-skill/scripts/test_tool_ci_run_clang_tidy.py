# -*- coding: utf-8 -*-
"""契约测试：clang-tidy 正常执行分支不因报告路径被覆盖而崩溃。"""
from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SCRIPT = Path(__file__).with_name("tool-ci-run-clang-tidy.py")
SPEC = importlib.util.spec_from_file_location("tool_ci_run_clang_tidy", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class ClangTidyTest(unittest.TestCase):
    def test_normal_branch_writes_report_without_crash(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = root / "42324"
            code = root / "code"
            (code / "src" / "game_x").mkdir(parents=True)
            (code / "src" / "game_x" / "a.cpp").write_text("int main(){}\n", encoding="utf-8")
            (code / "build").mkdir()
            (code / "build" / "compile_commands.json").write_text("[]", encoding="utf-8")
            out = module / "land-source" / "runtime" / "clang_tidy_check.md"

            def fake_run(cmd, **kwargs):
                if "--version" in cmd:
                    return SimpleNamespace(returncode=0, stdout="clang-tidy 18\n", stderr="")
                return SimpleNamespace(returncode=1, stdout="a.cpp:1: warning: x\n", stderr="")

            with mock.patch.object(MODULE.shutil, "which", return_value="/fake/clang-tidy"), \
                    mock.patch.object(MODULE.subprocess, "run", side_effect=fake_run):
                rc = MODULE.main(["--module-dir", str(module), "--code-root", str(code),
                                  "--series", "x", "--out", str(out)])

            self.assertEqual(rc, 0)
            text = out.read_text(encoding="utf-8")
            self.assertIn("warning/error", text)
            self.assertIn("FAIL", text)


if __name__ == "__main__":
    unittest.main()
