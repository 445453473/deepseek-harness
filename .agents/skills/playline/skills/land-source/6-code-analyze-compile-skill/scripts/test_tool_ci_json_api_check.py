#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""json-api 契约：jsoncpp 风格直取必须报错，SafeGet 通过。"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-ci-json-api-check.py")


def _setup(root: Path, body: str) -> tuple[Path, Path]:
    module = root / "42324"
    (module / "land-source" / "runtime").mkdir(parents=True)
    code_root = root / "code"
    src = code_root / "src" / "game_demo"
    src.mkdir(parents=True)
    (src / "a.cpp").write_text(body, encoding="utf-8")
    return module, code_root


def _run(module: Path, code_root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--module-dir", str(module),
         "--code-root", str(code_root), "--series", "demo"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        module, code_root = _setup(Path(d), 'int v = config["a"].get<int>();\n')
        r = _run(module, code_root)
        assert r.returncode == 1, r.stdout + r.stderr
        assert (module / "land-source" / "runtime" / "json_api_check.md").is_file()

    with tempfile.TemporaryDirectory() as d:
        module, code_root = _setup(
            Path(d), "int v = CommonUtils::SafeGetJsonInt64(config, \"a\");\n"
        )
        r = _run(module, code_root)
        assert r.returncode == 0, r.stdout + r.stderr

    print("PASS json api check")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
