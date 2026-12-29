#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""slot-capacity 契约：变体提交必须显式 c 槽，且字段要装得下。"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

SCRIPT = Path(__file__).with_name("tool-da-check-slot-capacity.py")


def _setup(root: Path, atom: str, slots: list[str], fields: dict, reg_fields: list[str]) -> Path:
    module = root / "42324"
    runtime = module / "contract" / "runtime"
    runtime.mkdir(parents=True)
    (runtime / "slots.yaml").write_text(
        yaml.safe_dump({"atoms": {atom: {"disposition": "要提交", "slots": slots, "fields": fields}}},
                       allow_unicode=True),
        encoding="utf-8",
    )
    (runtime / "registry.yaml").write_text(
        yaml.safe_dump({"version": 1, "protocol": [
            {"id": "MSG-PIAO_C", "name": "MsgPiaoC", "fields": reg_fields}
        ]}),
        encoding="utf-8",
    )
    return module


def _run(module: Path) -> tuple[int, str]:
    r = subprocess.run(
        [sys.executable, str(SCRIPT), "--module-dir", str(module)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    rep = module / "contract" / "runtime" / "slot_capacity_check.md"
    return r.returncode, r.stdout + r.stderr + (rep.read_text(encoding="utf-8") if rep.is_file() else "")


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        m = _setup(Path(d), "AT-ST-001-001", ["variant:piao:c"],
                   {"variant:piao:c": ["piao_value"]}, ["piao_value"])
        rc, out = _run(m)
        assert rc == 0, out

    with tempfile.TemporaryDirectory() as d:
        m = _setup(Path(d), "AT-ST-001-001", ["variant:piao:rec"], {}, [])
        rc, out = _run(m)
        assert rc == 1 and "variant:*:c" in out, out

    with tempfile.TemporaryDirectory() as d:
        m = _setup(Path(d), "AT-ST-001-001", ["variant:piao:c"],
                   {"variant:piao:c": ["piao_value", "extra"]}, ["piao_value"])
        rc, out = _run(m)
        assert rc == 1 and "extra" in out, out

    print("PASS slot capacity")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
