#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""decisions 契约：open/deferred/landing 规则与 evidence 校验。"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

SCRIPT = Path(__file__).with_name("tool-dd-check-decisions.py")


def _setup(root: Path, decisions: list[dict]) -> Path:
    module = root / "42324"
    runtime = module / "blueprint" / "runtime"
    (module / "blueprint" / "server").mkdir(parents=True)
    runtime.mkdir(parents=True, exist_ok=True)
    (module / "blueprint" / "server" / "dd_step_hu.md").write_text("void TestHu();\n", encoding="utf-8")
    (runtime / "design_decisions.yaml").write_text(
        yaml.safe_dump({"decisions": decisions}, allow_unicode=True), encoding="utf-8"
    )
    return module


def _run(module: Path, extra: list[str] | None = None) -> tuple[int, str]:
    r = subprocess.run(
        [sys.executable, str(SCRIPT), "--module-dir", str(module), "--stage", "blueprint", "--gate"]
        + list(extra or []),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    report = module / "blueprint" / "runtime" / "decisions_check.md"
    text = report.read_text(encoding="utf-8", errors="replace") if report.is_file() else ""
    return r.returncode, r.stdout + r.stderr + text


def main() -> int:
    decided = {
        "id": "D-1",
        "question": "亮倒是否可碰",
        "authority": "dd_step_hu.md",
        "decision": "不可碰",
        "landing": "blueprint",
        "status": "decided",
        "evidence": "blueprint/server/dd_step_hu.md#TestHu",
    }
    with tempfile.TemporaryDirectory() as d:
        rc, out = _run(_setup(Path(d), [decided]))
        assert rc == 0, out

    with tempfile.TemporaryDirectory() as d:
        rc, out = _run(_setup(Path(d), [dict(decided, id="D-2", status="open")]))
        assert rc == 1 and "open" in out, out

    with tempfile.TemporaryDirectory() as d:
        rc, out = _run(_setup(Path(d), [dict(decided, id="D-3", status="deferred", landing="blueprint")]))
        assert rc == 1 and "deferred" in out, out

    with tempfile.TemporaryDirectory() as d:
        rc, out = _run(_setup(Path(d), [dict(decided, id="D-4", evidence="blueprint/server/nope.md#X")]))
        assert rc == 1 and "evidence" in out, out

    # 共享层改动未登记：默认只告警，--block-shared-layer 才阻断
    with tempfile.TemporaryDirectory() as d:
        module = _setup(Path(d), [decided])
        dd = module / "blueprint" / "server" / "dd_step_tkong.md"
        dd.write_text("在 common_game_define.h 追加 kHzmjStateTest = 600。\n", encoding="utf-8")
        rc, out = _run(module)
        assert rc == 0 and "共享层改动未登记" in out, out

        rc, out = _run(module, ["--block-shared-layer"])
        assert rc == 1 and "共享层改动未登记" in out, out

    print("PASS decisions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
