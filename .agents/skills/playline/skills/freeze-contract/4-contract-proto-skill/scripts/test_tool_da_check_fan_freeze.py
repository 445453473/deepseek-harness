#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fan-freeze 契约：枚举号必须连续、字段前缀与落点合法。"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-da-check-fan-freeze.py")

HEAD = """# 番型

| 番型名称 | 枚举字段 | 枚举值 | 倍率 | 落点 |
| --- | --- | --- | --- | --- |
"""


def _setup(root: Path, rows: str) -> Path:
    (root / "empty-spec").mkdir(parents=True, exist_ok=True)
    module = root / "42324"
    arch = module / "contract"
    (arch / "runtime").mkdir(parents=True)
    (arch / "hld_fan.md").write_text(HEAD + rows, encoding="utf-8")
    return module


def _run(module: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--module-dir", str(module)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def test_does_not_read_actual_spec_directory(tmp_path):
    m = _setup(tmp_path, "| 甲 | kGftidA | 100 | ×2 | ② |\n")
    result = _run(m)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "--spec-doc" not in SCRIPT.read_text(encoding="utf-8")
    assert "spec_fan_names" not in SCRIPT.read_text(encoding="utf-8")


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        m = _setup(Path(d), "| 甲 | kGftidA | 100 | ×2 | ② |\n| 乙 | kGftidB | 101 | ×4 | ③ |\n")
        r = _run(m)
        assert r.returncode == 0, r.stdout + r.stderr

    with tempfile.TemporaryDirectory() as d:
        m = _setup(Path(d), "| 甲 | kGftidA | 100 | ×2 | ② |\n| 乙 | kGftidB | 102 | ×4 | ③ |\n")
        r = _run(m)
        assert r.returncode == 1
        assert "不连续" in r.stdout + r.stderr

    # 系列自有前缀（kFT*）与框架前缀（kMftid*）同样合法
    with tempfile.TemporaryDirectory() as d:
        m = _setup(Path(d), "| 甲 | kFTHzmjA | 100 | ×2 | ② |\n| 乙 | kFTHzmjB | 101 | ×4 | ③ |\n")
        r = _run(m)
        assert r.returncode == 0, r.stdout + r.stderr

    with tempfile.TemporaryDirectory() as d:
        m = _setup(Path(d), "| 甲 | kMftidC | 100 | ×2 | ② |\n")
        r = _run(m)
        assert r.returncode == 0, r.stdout + r.stderr

    with tempfile.TemporaryDirectory() as d:
        m = _setup(Path(d), "| 甲 | kOtherA | 100 | 2 | ② |\n")
        r = _run(m)
        assert r.returncode == 1
        out = r.stdout + r.stderr
        assert "kGftid" in out and "倍率" in out

    print("PASS fan freeze")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
