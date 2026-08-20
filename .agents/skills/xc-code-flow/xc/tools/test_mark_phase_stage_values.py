# -*- coding: utf-8 -*-
"""1-spec-clarify / 2-spec-check 的 mark_phase 入口必须写对各自的 phase。

曾误把 spec-check 的脚本拷到 spec-clarify/ 下，1 阶段会把 phase 写成 checked。
"""
from __future__ import annotations

import unittest
from pathlib import Path

_TOOLS = Path(__file__).resolve().parent


def _set_literal(stage_dir: str) -> str:
    src = (_TOOLS / stage_dir / "mark_phase.py").read_text(encoding="utf-8")
    if '"--set", "clarified"' in src:
        return "clarified"
    if '"--set", "checked"' in src:
        return "checked"
    raise AssertionError(f"{stage_dir}/mark_phase.py 没有 --set 字面量")


class MarkPhaseStageValuesTests(unittest.TestCase):
    def test_spec_clarify_writes_clarified(self):
        self.assertEqual(_set_literal("spec-clarify"), "clarified")

    def test_spec_check_writes_checked(self):
        self.assertEqual(_set_literal("spec-check"), "checked")


if __name__ == "__main__":
    unittest.main()
