# -*- coding: utf-8 -*-
"""落点检查必须读取表格目标列。"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-dd-check-landing.py")


class LandingTest(unittest.TestCase):
    def test_series_target_in_target_column(self):
        with tempfile.TemporaryDirectory() as root:
            server = Path(root) / "blueprint" / "server"
            server.mkdir(parents=True)
            (server / "dd_step_a.md").write_text(
                "| 策略 | 落点 | target_h |\n| --- | --- | --- |\n"
                "| 调整 | ③ | src/game_x/common_game/a.h |\n", encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), "--module-dir", root, "--gate"],
                                    capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(result.returncode, 1, result.stdout)

    def test_new_series_allows_common_game(self):
        with tempfile.TemporaryDirectory() as root:
            server = Path(root) / "blueprint" / "server"
            runtime = Path(root) / "blueprint" / "runtime"
            server.mkdir(parents=True)
            runtime.mkdir(parents=True)
            (runtime / "code_ownership.yaml").write_text("series_state: new\n", encoding="utf-8")
            (server / "dd_step_a.md").write_text(
                "| 策略 | 落点 | target_h |\n| --- | --- | --- |\n"
                "| 调整 | ③ | src/game_x/common_game/a.h |\n", encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), "--module-dir", root, "--gate"],
                                    capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(result.returncode, 0, result.stdout)


if __name__ == "__main__":
    unittest.main()
