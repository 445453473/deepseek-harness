# -*- coding: utf-8 -*-
"""Failing-first tests for spec-check mechanical ref probe."""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).with_name("tpl-sc-script-check-refs.py")
    spec = importlib.util.spec_from_file_location("tpl_sc_check_refs", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class CheckRefsTests(unittest.TestCase):
    def test_dangling_ref_is_reported(self):
        with tempfile.TemporaryDirectory() as raw:
            d = Path(raw)
            (d / "spec_index.md").write_text(
                "| 编号 | 实现功能 | 来源锚点 |\n| --- | --- | --- |\n| `CFG-001` | 底分 | `SRC-01` |\n",
                encoding="utf-8",
            )
            (d / "spec_config.md").write_text(
                "# cfg\n`CFG-001` 依赖 `CFG-099`\n", encoding="utf-8"
            )
            mod = _load()
            findings = mod.check_refs(d)
            self.assertTrue(any("CFG-099" in f["msg"] for f in findings))

    def test_index_id_missing_from_specs(self):
        with tempfile.TemporaryDirectory() as raw:
            d = Path(raw)
            (d / "spec_index.md").write_text(
                "| `CFG-001` | x |\n| `CFG-002` | y |\n", encoding="utf-8"
            )
            (d / "spec_config.md").write_text("`CFG-001`\n", encoding="utf-8")
            mod = _load()
            findings = mod.check_refs(d)
            self.assertTrue(any("CFG-002" in f["msg"] for f in findings))

    def test_tbd_placeholder_is_reported(self):
        with tempfile.TemporaryDirectory() as raw:
            d = Path(raw)
            (d / "spec_index.md").write_text("| `CFG-001` | x |\n", encoding="utf-8")
            (d / "spec_config.md").write_text("`CFG-001` TBD 待定\n", encoding="utf-8")
            mod = _load()
            findings = mod.check_refs(d)
            self.assertTrue(any(f["code"] == "SC-MECH-TBD" for f in findings))

    def test_index_row_without_backtick_is_reported(self):
        with tempfile.TemporaryDirectory() as raw:
            d = Path(raw)
            (d / "spec_index.md").write_text(
                "| 编号 | 实现功能 |\n| --- | --- |\n"
                "| CFG-001 | 底分 |\n| `SETTLE-001` | 结算 |\n",
                encoding="utf-8",
            )
            (d / "spec_config.md").write_text("`CFG-001`\n", encoding="utf-8")
            (d / "spec_settle.md").write_text("`SETTLE-001`\n", encoding="utf-8")
            mod = _load()
            findings = mod.check_refs(d)
            self.assertTrue(
                any(f["code"] == "SC-MECH-INDEX-NO-BACKTICK" for f in findings),
                findings,
            )
            self.assertTrue(any("CFG-001" in f["msg"] for f in findings), findings)

    def test_source_doc_artifact_id_is_reported(self):
        with tempfile.TemporaryDirectory() as raw:
            xtemp = Path(raw)
            (xtemp / "source_doc.md").write_text(
                "查大叫开关见 `CFG-018`\n", encoding="utf-8"
            )
            d = xtemp / "mod"
            d.mkdir()
            (d / "spec_index.md").write_text("| `CFG-001` | x |\n", encoding="utf-8")
            (d / "spec_config.md").write_text("`CFG-001`\n", encoding="utf-8")
            mod = _load()
            findings = mod.check_refs(d)
            self.assertTrue(
                any(f["code"] == "SC-MECH-SOURCE-HYGIENE" for f in findings)
            )


if __name__ == "__main__":
    unittest.main()
