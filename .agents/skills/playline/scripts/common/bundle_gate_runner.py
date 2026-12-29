# -*- coding: utf-8 -*-
"""Import shim → tool-common-bundle-gate-runner.py (kebab filename is not a valid Python module name)."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_TARGET = Path(__file__).with_name("tool-common-bundle-gate-runner.py")
_SPEC = importlib.util.spec_from_file_location("tool_common_bundle_gate_runner", _TARGET)
if _SPEC is None or _SPEC.loader is None:
    raise ImportError("cannot load %s" % _TARGET)
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[__name__] = _MOD
sys.modules["tool_common_bundle_gate_runner"] = _MOD
_SPEC.loader.exec_module(_MOD)
