# -*- coding: utf-8 -*-
"""Tests for the shared SPEC id 前缀继承展开器 (§A)。

引擎层通用工具，跨 profile 共用（当前消费者都在 game-mahjong，见模块 docstring）。

覆盖：
  - docs/3至6阶段效率提升方案-v4-输出侧重构.md 附录 §A 举例的真实行（80 个编号）
  - 跨句/换行不误继承
  - 双前缀一致展开 / 不一致告警且不展开为区间
  - `/` 续写分隔符的已知边界（位宽不一致时不展开，锁住当前行为）
  - 区间跨度 >200 的保守退化（只留两端点）
"""
from __future__ import annotations

import importlib.util
import io
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path

PREFIXES = ("CFG", "BASE", "FLOW", "OP", "FAN", "HU", "SETTLE", "UI")


def _load():
    path = Path(__file__).with_name("tool-common-spec-id-expand.py")
    spec = importlib.util.spec_from_file_location("tool_common_spec_id_expand", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["tool_common_spec_id_expand"] = mod
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class DocExampleTests(unittest.TestCase):
    """docs/3至6阶段效率提升方案-v4-输出侧重构.md 附录 §A 举例的真实行。"""

    def test_expands_80_ids_with_correct_breakdown(self):
        mod = _load()
        text = (
            "FLOW-003~039 / BASE-001~011,040~058,072~080 / "
            "CFG-033,034,035,039"
        )
        ids = mod.expand_spec_ids(text, PREFIXES)
        flow = sorted(i for i in ids if i.startswith("FLOW-"))
        base = sorted(i for i in ids if i.startswith("BASE-"))
        cfg = sorted(i for i in ids if i.startswith("CFG-"))
        self.assertEqual(len(flow), 37)  # 003..039
        self.assertEqual(len(base), 39)  # 11 + 19 + 9
        self.assertEqual(cfg, ["CFG-033", "CFG-034", "CFG-035", "CFG-039"])
        self.assertEqual(len(ids), 80)

    def test_flow_range_endpoints(self):
        mod = _load()
        ids = mod.expand_spec_ids("FLOW-003~039", PREFIXES)
        self.assertIn("FLOW-003", ids)
        self.assertIn("FLOW-039", ids)
        self.assertNotIn("FLOW-002", ids)
        self.assertNotIn("FLOW-040", ids)

    def test_base_three_segment_continuation(self):
        mod = _load()
        ids = mod.expand_spec_ids("BASE-001~011,040~058,072~080", PREFIXES)
        self.assertIn("BASE-001", ids)
        self.assertIn("BASE-011", ids)
        self.assertIn("BASE-040", ids)
        self.assertIn("BASE-058", ids)
        self.assertIn("BASE-072", ids)
        self.assertIn("BASE-080", ids)
        self.assertNotIn("BASE-012", ids)
        self.assertNotIn("BASE-059", ids)

    def test_cfg_comma_continuation_no_range(self):
        mod = _load()
        ids = mod.expand_spec_ids("CFG-033,034,035,039", PREFIXES)
        self.assertEqual(ids, {"CFG-033", "CFG-034", "CFG-035", "CFG-039"})


class CrossSentenceTests(unittest.TestCase):
    def test_period_stops_inheritance(self):
        mod = _load()
        ids = mod.expand_spec_ids("BASE-001。另见 040~058 的说明。", PREFIXES)
        self.assertEqual(ids, {"BASE-001"})
        self.assertNotIn("BASE-040", ids)

    def test_newline_stops_inheritance(self):
        mod = _load()
        ids = mod.expand_spec_ids("CFG-001\n040 是无关数字", PREFIXES)
        self.assertEqual(ids, {"CFG-001"})


class DualPrefixTests(unittest.TestCase):
    def test_dual_prefix_consistent_expands_range(self):
        mod = _load()
        ids = mod.expand_spec_ids("FLOW-003~FLOW-039", PREFIXES)
        self.assertEqual(len(ids), 37)
        self.assertIn("FLOW-003", ids)
        self.assertIn("FLOW-039", ids)

    def test_dual_prefix_mismatch_kept_as_standalone_with_warning(self):
        mod = _load()
        buf = io.StringIO()
        with redirect_stderr(buf):
            ids = mod.expand_spec_ids("FLOW-003~CFG-039", PREFIXES)
        self.assertEqual(ids, {"FLOW-003", "CFG-039"})
        self.assertIn("[WARN]", buf.getvalue())
        self.assertIn("prefix mismatch", buf.getvalue())


class ContinuationBoundaryTests(unittest.TestCase):
    """`/` 是续写分隔符之一，锁住"该展开/不该展开"的边界（§A 第 2/3 条）。"""

    def test_slash_continuation_within_same_prefix_list(self):
        mod = _load()
        ids = mod.expand_spec_ids("FAN-010/011/012", PREFIXES)
        self.assertEqual(ids, {"FAN-010", "FAN-011", "FAN-012"})

    def test_slash_before_different_width_number_is_not_swallowed(self):
        """已知边界：位宽必须与锚点一致才续写。锚点 FLOW-010 是 3 位，
        `/` 后面的 2024 是 4 位，不会被误当成续写展成 FLOW-2024。"""
        mod = _load()
        ids = mod.expand_spec_ids("FLOW-010 / 2024 年新增", PREFIXES)
        self.assertEqual(ids, {"FLOW-010"})
        self.assertNotIn("FLOW-2024", ids)

    def test_slash_before_new_explicit_prefix_does_not_continue(self):
        mod = _load()
        ids = mod.expand_spec_ids("FLOW-003~039 / BASE-001", PREFIXES)
        self.assertIn("FLOW-039", ids)
        self.assertIn("BASE-001", ids)
        self.assertNotIn("FLOW-001", ids)  # BASE-001 不应被误读成延续 FLOW


class AbsurdRangeGuardTests(unittest.TestCase):
    def test_range_over_200_keeps_endpoints_only(self):
        mod = _load()
        ids = mod.expand_spec_ids("CFG-001~999", PREFIXES)
        self.assertEqual(ids, {"CFG-001", "CFG-999"})
        self.assertNotIn("CFG-500", ids)

    def test_range_at_200_expands_fully(self):
        mod = _load()
        ids = mod.expand_spec_ids("CFG-001~200", PREFIXES)
        self.assertEqual(len(ids), 200)
        self.assertIn("CFG-100", ids)


class EmptyInputTests(unittest.TestCase):
    def test_empty_text(self):
        mod = _load()
        self.assertEqual(mod.expand_spec_ids("", PREFIXES), set())

    def test_empty_prefixes(self):
        mod = _load()
        self.assertEqual(mod.expand_spec_ids("CFG-001", ()), set())

    def test_no_match(self):
        mod = _load()
        self.assertEqual(mod.expand_spec_ids("没有任何编号的文本", PREFIXES), set())


if __name__ == "__main__":
    unittest.main()
