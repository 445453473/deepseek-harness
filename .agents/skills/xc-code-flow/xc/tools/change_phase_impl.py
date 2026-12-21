# -*- coding: utf-8 -*-
"""Import/CLI shim → common/tool-common-change-phase-impl.py"""
from __future__ import annotations

import importlib.util
import runpy
import sys
from pathlib import Path

_TARGET = Path(__file__).resolve().parent / "common" / "tool-common-change-phase-impl.py"

if __name__ == "__main__":
    sys.argv[0] = str(_TARGET)
    runpy.run_path(str(_TARGET), run_name="__main__")
else:
    _SPEC = importlib.util.spec_from_file_location(
        "tool_common_change_phase_impl", _TARGET
    )
    if _SPEC is None or _SPEC.loader is None:
        raise ImportError("cannot load %s" % _TARGET)
    _MOD = importlib.util.module_from_spec(_SPEC)
    _SPEC.loader.exec_module(_MOD)
    globals().update({k: v for k, v in vars(_MOD).items() if not k.startswith("__")})
