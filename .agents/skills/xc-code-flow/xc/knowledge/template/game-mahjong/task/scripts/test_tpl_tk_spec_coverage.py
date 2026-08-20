# -*- coding: utf-8 -*-
"""Failing-first tests: spec「覆盖:」语义豁免（入座/码牌/准备开始），非死号。"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).with_name("tpl-tk-script-check-task-md.py")
    spec = importlib.util.spec_from_file_location("tpl_tk_check_task_md", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class LogicOutExemptTests(unittest.TestCase):
    def test_ruozuo_mapai_exempt_by_semantics(self):
        mod = _load()
        index = (
            "| `FLOW-001` | 开局 4 人入座并洗牌码牌成牌墙；随后进入定庄 |"
            " `SRC-02.2-R01` |\n"
            "| `FLOW-002` | 首局定庄方式可配置：随机庄 / 房主庄 |"
            " `SRC-02.4-R01` |\n"
        )
        self.assertIn("FLOW-001", mod.logic_out_flow_ids(index))
        self.assertNotIn("FLOW-002", mod.logic_out_flow_ids(index))

    def test_hardcoded_flow002_number_not_enough(self):
        """血战 FLOW-002 是定庄，不得因杭麻死号豁免。"""
        mod = _load()
        self.assertFalse(hasattr(mod, "SPEC_TAG_EXEMPT") and "FLOW-002" in getattr(mod, "SPEC_TAG_EXEMPT", ()))

    def test_coverage_tags_miss_dingzhuang(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            d = Path(raw)
            (d / "spec_index.md").write_text(
                "# idx\n"
                "| 编号 | 实现功能 | 来源 |\n"
                "| --- | --- | --- |\n"
                "| `FLOW-001` | 开局入座并码牌成牌墙 | `SRC-a` |\n"
                "| `FLOW-002` | 首局定庄方式可配置 | `SRC-b` |\n"
                "| `FLOW-003` | 发牌后换张 | `SRC-c` |\n",
                encoding="utf-8",
            )
            items = [{"覆盖": "FLOW-003"}]
            errs = mod.check_spec_coverage_tags(items, d)
            joined = " ".join(errs)
            self.assertTrue(errs)
            self.assertIn("FLOW-002", joined)
            self.assertNotIn("FLOW-001", joined)


if __name__ == "__main__":
    unittest.main()
