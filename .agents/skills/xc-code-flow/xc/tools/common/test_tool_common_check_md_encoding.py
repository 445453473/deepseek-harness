#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check-md-encoding 契约：UTF-8 通过，非 UTF-8 / 中文丢失失败。"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-common-check-md-encoding.py")


def _run(path: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--file", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        ok = Path(d) / "ok.md"
        ok.write_text("# 标题\n\n中文内容\n", encoding="utf-8")
        assert _run(ok).returncode == 0

        gbk = Path(d) / "gbk.md"
        gbk.write_bytes("# 标题\n\n中文内容\n".encode("gbk"))
        assert _run(gbk).returncode == 1

        lost = Path(d) / "lost.md"
        lost.write_text("?" * 40, encoding="utf-8")
        assert _run(lost).returncode == 1

        print("PASS md encoding")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
