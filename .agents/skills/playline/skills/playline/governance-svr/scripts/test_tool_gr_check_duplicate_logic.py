# -*- coding: utf-8 -*-
"""tool-gr-check-duplicate-logic 契约：同体判 P0，仅改名判 P1，baseline 可豁免。"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-gr-check-duplicate-logic.py")

BODY = """
def {name}(rows):
    out = []
    for row in rows:
        name = str(row.get("name") or "").strip()
        if not name:
            continue
        if name.endswith("Config") and "RoomConfig" not in name:
            out.append(name)
        elif name.endswith("Settle"):
            out.append(name)
        elif name.endswith("Flow"):
            out.append(name)
    return out
"""


def _tree(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")


def _run(root: Path, baseline: Path | None = None, gate: bool = True) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(SCRIPT), "--root", str(root), "--report", str(root / "r.md"), "--min-stmts", "5"]
    if baseline:
        cmd += ["--baseline", str(baseline)]
    if gate:
        cmd.append("--gate")
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        _tree(root, {"a.py": BODY.format(name="pick_a"), "b.py": BODY.format(name="pick_b")})
        r = _run(root)
        assert r.returncode == 1, r.stdout + r.stderr
        assert "P0=1" in r.stdout, r.stdout

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        _tree(root, {
            "a.py": BODY.format(name="pick_a"),
            "b.py": "def other(rows):\n    return [x for x in rows if x]\n",
        })
        r = _run(root)
        assert r.returncode == 0, r.stdout + r.stderr
        assert "P0=0" in r.stdout, r.stdout

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        _tree(root, {"a.py": BODY.format(name="pick_a"), "b.py": BODY.format(name="pick_b")})
        base = root / "base.yaml"
        base.write_text("allow:\n  - [a.py::pick_a, b.py::pick_b]\n", encoding="utf-8")
        r = _run(root, baseline=base)
        assert r.returncode == 0, r.stdout + r.stderr
        assert "P0=0" in r.stdout, r.stdout

    print("PASS duplicate-logic")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
