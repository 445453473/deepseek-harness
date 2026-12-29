# -*- coding: utf-8 -*-
import importlib.util
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location("quality_report", _HERE / "tool-ci-build-quality-report.py")
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


class QualityReportTests(unittest.TestCase):
    def test_failure_report_has_sections_and_reason(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d) / "42332"
            (module / "runtime").mkdir(parents=True)
            (module / "land-source" / "runtime").mkdir(parents=True)
            (module / "runtime" / "step_timings.md").write_text(
                "| 阶段 | 步骤 | 状态 | 开始 | 结束 | 耗时 |\n| 4 | compile | 完成 | a | b | 1m |\n",
                encoding="utf-8")
            (module / "land-source" / "runtime" / "compile_rounds.jsonl").write_text(
                '{"exit": 1, "first_error": "a.cpp:1: error X"}\n', encoding="utf-8")
            rc = _MOD.main(["--module-dir", str(module), "--status", "fail", "--reason", "X 不存在"])
            self.assertEqual(rc, 0)
            text = (module / "land-source" / "reports" / "quality_report.md").read_text(encoding="utf-8")
            for head in ("## 1. 结论", "## 2. 数据来源", "## 6. 根因", "## 10. 验证分类"):
                self.assertIn(head, text)
            self.assertIn("X 不存在", text)
