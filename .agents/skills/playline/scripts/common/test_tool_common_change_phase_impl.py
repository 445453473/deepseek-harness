#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""change-phase 契约：写 phase（含备份）、校验 equal/unequal/missing。"""

from __future__ import annotations

import importlib.util
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-common-change-phase-impl.py")


def _load():
    spec = importlib.util.spec_from_file_location("change_phase_impl", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    mod = _load()
    with tempfile.TemporaryDirectory() as d:
        change = Path(d) / "change.yaml"
        change.write_text('project_profile: "demo"\nphase: clarified\n', encoding="utf-8")

        assert mod.main(["--path", str(change), "--check", "clarified"]) == 0
        assert mod.main(["--path", str(change), "--check", "contract_frozen"]) == 2

        quoted = Path(d) / "quoted.yaml"
        quoted.write_text('project_profile: "demo"\nphase: "contract_frozen"\n', encoding="utf-8")
        assert mod.get_phase(quoted.read_text(encoding="utf-8")) == "contract_frozen"
        assert mod.main(["--path", str(quoted), "--check", "contract_frozen"]) == 0
        assert mod.main(["--path", str(quoted), "--check-any", "contract_frozen,blueprint_ready"]) == 0
        assert mod.main(["--path", str(change), "--check-any", "brief_locked,clarified"]) == 0
        assert mod.main(["--path", str(change), "--check-any", "blueprint_ready,source_landed"]) == 2

        assert mod.main(["--path", str(change), "--set", "contract_frozen"]) == 0
        text = change.read_text(encoding="utf-8")
        assert "phase: contract_frozen" in text
        assert (Path(d) / "change.yaml.bak").is_file(), "set 前必须留备份"

        # 缺 phase 时追加
        no_phase = Path(d) / "no_phase.yaml"
        no_phase.write_text('project_profile: "demo"\n', encoding="utf-8")
        assert mod.main(["--path", str(no_phase), "--set", "brief_locked"]) == 0
        assert "phase: brief_locked" in no_phase.read_text(encoding="utf-8")

        # 缺文件：check 应非 0
        assert mod.main(["--path", str(Path(d) / "missing.yaml"), "--check", "brief_locked"]) != 0

    print("PASS change phase")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
