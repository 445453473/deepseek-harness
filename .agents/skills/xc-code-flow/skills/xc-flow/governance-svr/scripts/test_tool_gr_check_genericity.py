# -*- coding: utf-8 -*-

# @xc.asset id: test-tool-gr-check-genericity
# @layer: tool
# @stage: governance
# @profile: -
# @purpose: 通用性探针冒烟测试：本局标识命中 P0，占位符与 generic-ok 不命中

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "tool-gr-check-genericity.py"


def run(target: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), "--target", str(target)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


class TestGenericity(unittest.TestCase):
    def test_specific_atom_is_p0(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.md"
            path.write_text("示例 AT-ST-003-001\n", encoding="utf-8")
            result = run(path)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("GEN_SPECIFIC", result.stdout)

    def test_placeholder_and_marker_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.md"
            path.write_text("占位 AT-ST-xxx-yyy\ngeneric-ok AT-ST-003-001\n", encoding="utf-8")
            result = run(path)
            self.assertEqual(result.returncode, 0, result.stdout)


if __name__ == "__main__":
    unittest.main()
