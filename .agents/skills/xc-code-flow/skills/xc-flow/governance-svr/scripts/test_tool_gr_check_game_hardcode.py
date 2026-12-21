# -*- coding: utf-8 -*-
"""玩法字面量静态检查：命中反例；默认只报，--gate 才阻断。"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-gr-check-game-hardcode.py")


def run(root: Path, out: Path, gate: bool = False) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(SCRIPT), "--root", str(root), "--out", str(out)]
    if gate:
        cmd.append("--gate")
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})


def test_counterexample_is_hit(tmp_path):
    tools = tmp_path / "xc/tools"
    tools.mkdir(parents=True)
    (tools / "bad.py").write_text("FOO = kGftidBad\nBAR = 'MsgSettle'\n", encoding="utf-8")
    (tools / "ok.py").write_text("BAZ = 1\n", encoding="utf-8")
    report = tmp_path / "report.md"
    r = run(tmp_path, report)
    assert r.returncode == 0, r.stdout + r.stderr
    text = report.read_text(encoding="utf-8")
    assert "kGftidBad" in text and "MsgSettle" in text
    assert "ok.py" not in text

    r = run(tmp_path, report, gate=True)
    assert r.returncode == 1


def test_clean_tree_reports_pass(tmp_path):
    tools = tmp_path / "xc/tools"
    tools.mkdir(parents=True)
    (tools / "ok.py").write_text("BAZ = 1\n", encoding="utf-8")
    report = tmp_path / "report.md"
    r = run(tmp_path, report)
    assert r.returncode == 0
    assert "通过" in report.read_text(encoding="utf-8")
