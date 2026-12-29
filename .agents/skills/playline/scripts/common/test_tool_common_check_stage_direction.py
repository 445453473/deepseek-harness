# -*- coding: utf-8 -*-
"""契约测试：阶段单向探针——下游路径读取必报，测试文件与 allow-downstream 豁免。"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-common-check-stage-direction.py")
SPEC = importlib.util.spec_from_file_location("gr_stage_direction", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class StageDirectionTest(unittest.TestCase):
    def _write(self, root: Path, rel: str, text: str) -> Path:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        return path

    def test_downstream_read_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(Path(tmp), "skills/x/scripts/a.py",
                            'p = module_dir / "blueprint" / "server" / "units.yaml"\n')
            self.assertEqual(len(MODULE.scan(p)), 1)

    def test_test_file_exempt(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(Path(tmp), "skills/x/scripts/test_a.py",
                            'p = module_dir / "blueprint" / "server" / "units.yaml"\n')
            self.assertEqual(MODULE.scan(p), [])

    def test_upstream_read_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(Path(tmp), "skills/x/scripts/a.py",
                            'p = root / "contract" / "ir" / "model.yaml"\n')
            self.assertEqual(MODULE.scan(p), [])

    def test_report_omits_extra_refs(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "stage_direction_check.md"
            rc = MODULE.main.__wrapped__ if hasattr(MODULE.main, "__wrapped__") else None
            del rc
            import sys
            old = sys.argv
            try:
                sys.argv = ["tool-common-check-stage-direction.py", "--report", str(report)]
                MODULE.main()
            finally:
                sys.argv = old
            text = report.read_text(encoding="utf-8")
            self.assertIn("跨阶段引用（仅报告）", text)
            self.assertLessEqual(text.count(" -> "), 20)
            if "其余 " in text:
                self.assertIn("条省略", text)

    def test_mapping_constant_not_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(Path(tmp), "skills/x/scripts/a.py",
                            'D = {"code": module_dir / "land-source" / "runtime" / "x.json"}\n')
            self.assertEqual(MODULE.scan(p), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
