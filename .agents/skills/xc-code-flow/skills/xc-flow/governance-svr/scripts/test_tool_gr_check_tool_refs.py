#!/usr/bin/env python3
"""契约测试：docs 引用脚本缺失必须报 P0。"""
from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("tool_gr_check_tool_refs", HERE / "tool-gr-check-tool-refs.py")
MODULE = importlib.util.module_from_spec(spec)
spec.loader.exec_module(MODULE)


class ToolRefsTests(unittest.TestCase):
    def _root(self, tmp: str) -> Path:
        root = Path(tmp)
        (root / ".xflow").mkdir()
        skill = root / ".opencode" / "skills" / "demo"
        (skill / "scripts").mkdir(parents=True)
        (skill / "scripts" / "tool-ok.py").write_text("", encoding="utf-8")
        return root

    def test_existing_ref_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp)
            (root / ".opencode" / "skills" / "demo" / "SKILL.md").write_text(
                "py -3 skills/demo/scripts/tool-ok.py\n", encoding="utf-8")
            self.assertEqual(MODULE.check(root), [])

    def test_missing_ref_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp)
            (root / ".opencode" / "skills" / "demo" / "SKILL.md").write_text(
                "py -3 xc/tools/common/tool-deleted.py --x\n", encoding="utf-8")
            issues = MODULE.check(root)
            self.assertEqual(len(issues), 1)
            self.assertIn("tool-deleted.py", issues[0])


if __name__ == "__main__":
    unittest.main()
