# -*- coding: utf-8 -*-
"""Failing-first: 需求原文禁止产物编号 / 线上字段名。"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).with_name("check_source_hygiene.py")
    spec = importlib.util.spec_from_file_location("check_source_hygiene", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class SourceHygieneTests(unittest.TestCase):
    def test_cfg_product_id_is_rejected(self):
        mod = _load()
        hits = mod.scan_text(
            "流局是否执行查大叫见创房/配置（`CFG-018`，默认开）\n",
            "06-结算.md",
        )
        self.assertTrue(any("CFG-018" in h["msg"] for h in hits))
        self.assertTrue(any(h["code"] == "SRC-HYG-ARTIFACT-ID" for h in hits))

    def test_online_field_after_align_is_rejected(self):
        mod = _load()
        hits = mod.scan_text(
            "#### 6.3.1 查叫类型（对齐线上 `cha_jiao_type`）\n",
            "06-结算.md",
        )
        self.assertTrue(any("cha_jiao_type" in h["msg"] for h in hits))

    def test_snake_field_in_backticks_is_rejected(self):
        mod = _load()
        hits = mod.scan_text(
            "| **通道** | 行中发即时流水（带 `score_type`）|\n",
            "06-结算.md",
        )
        self.assertTrue(any(h["code"] == "SRC-HYG-ONLINE-FIELD" for h in hits))
        self.assertTrue(any("score_type" in h["msg"] for h in hits))

    def test_business_rules_and_original_ids_pass(self):
        mod = _load()
        text = (
            "| **开关** | 流局是否执行查大叫见创房/配置（默认开）|\n"
            "| X16b | 庄点地胡 | ×32 | 庄点炮之地胡类（**默认开**）|\n"
            "| T03 | 杠上开花 | ×2 |\n"
            "默认值对齐线上血战 scmj。\n"
        )
        self.assertEqual(mod.scan_text(text, "04-番型.md"), [])

    def test_src_pipeline_id_is_rejected(self):
        mod = _load()
        hits = mod.scan_text("来源 `SRC-06.4-R03`\n", "02-游戏流程.md")
        self.assertTrue(any("SRC-06.4-R03" in h["msg"] for h in hits))

    def test_scan_path_directory_reports_file(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            d = Path(raw)
            (d / "ok.md").write_text("查大叫默认开\n", encoding="utf-8")
            (d / "bad.md").write_text("见 `FAN-022`\n", encoding="utf-8")
            hits = mod.scan_path(d)
            self.assertTrue(any("FAN-022" in h["msg"] and "bad.md" in h["where"] for h in hits))
            self.assertFalse(any("ok.md" in h["where"] for h in hits))


class LiveDemandDocTests(unittest.TestCase):
    def test_xuezhan_demand_docs_are_clean(self):
        doc = None
        for parent in Path(__file__).resolve().parents:
            cand = parent / ".xflow" / "xc" / "doc" / "血战麻将"
            if cand.is_dir():
                doc = cand
                break
        if doc is None:
            self.skipTest("血战麻将需求目录不存在")
        hits = _load().scan_path(doc)
        self.assertEqual(hits, [], msg=hits)


class ExtractL0HygieneGateTests(unittest.TestCase):
    def test_extract_l0_refuses_dirty_source(self):
        l0_path = Path(__file__).with_name("extract_l0_slices.py")
        spec = importlib.util.spec_from_file_location("extract_l0_slices", l0_path)
        l0 = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(l0)
        with tempfile.TemporaryDirectory() as raw:
            src = Path(raw) / "src.md"
            src.write_text("# 结算\n\n查大叫开关见 `CFG-018`\n", encoding="utf-8")
            out = Path(raw) / "runtime"
            code = l0.main(["--input", str(src), "--out-dir", str(out)])
            self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
