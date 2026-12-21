#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""utf8-bom 契约：.md 加 BOM，机器文件不加；重复跑不重复加。"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-common-utf8-bom.py")
BOM = b"\xef\xbb\xbf"


def _run(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        md = root / "a.md"
        md.write_text("# 标题\n", encoding="utf-8")
        yaml_file = root / "b.yaml"
        yaml_file.write_text("a: 1\n", encoding="utf-8")

        assert _run(root).returncode == 0
        assert md.read_bytes().startswith(BOM)
        assert not yaml_file.read_bytes().startswith(BOM)

        before = md.read_bytes()
        assert _run(root).returncode == 0
        assert md.read_bytes() == before, "重复跑不应再次加 BOM"
        print("PASS utf8 bom")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
