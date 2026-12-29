# -*- coding: utf-8 -*-
import importlib.util
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location("chk_reports", _HERE / "tool-ci-check-reports.py")
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


class TestCheckReports(unittest.TestCase):
    def _build(self, root: Path, cov_text=None, q_text=None):
        (root / "land-source" / "runtime").mkdir(parents=True)
        (root / "land-source" / "reports").mkdir(parents=True)
        verify = "静态 行为 执行 通过 失败 跳过 未验证\n"
        (root / "land-source" / "reports" / "coverage_report.md").write_text(
            cov_text if cov_text is not None else "## 验证分类\n%s" % verify,
            encoding="utf-8")
        q_sections = [s for s in _MOD.REQUIRED_SECTIONS if s != "## 10. 验证分类"]
        (root / "land-source" / "reports" / "quality_report.md").write_text(
            q_text if q_text is not None else
            "\n".join(q_sections) + "\n## 10. 验证分类\n%s" % verify,
            encoding="utf-8")

    def test_pass(self):
        with tempfile.TemporaryDirectory() as td:
            self._build(Path(td))
            self.assertEqual(_MOD.main(["--module-dir", td]), 0)

    def test_missing_section_fails(self):
        with tempfile.TemporaryDirectory() as td:
            self._build(Path(td), q_text="## 1. 结论\n")
            self.assertEqual(_MOD.main(["--module-dir", td]), 1)

    def test_metrics_file_is_not_required(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._build(root)
            metrics = root / "land-source" / "runtime" / "metrics_code.json"
            metrics.write_text('{"completeness": {"score": 0.1}}', encoding="utf-8")
            self.assertEqual(_MOD.main(["--module-dir", td]), 0)
            metrics.unlink()
            self.assertEqual(_MOD.main(["--module-dir", td]), 0)


if __name__ == "__main__":
    unittest.main()
