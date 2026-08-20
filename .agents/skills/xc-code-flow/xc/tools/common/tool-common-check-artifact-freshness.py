# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-check-artifact-freshness
# @layer: tool
# @stage: -
# @profile: -
# @purpose: CLI for artifact freshness WARN (exit 0)
# @owners: tools/common
# @xc.role: generic-engine

"""Shim → tool-common-artifact-freshness.py (check-only default)."""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

_TARGET = Path(__file__).with_name("tool-common-artifact-freshness.py")

if __name__ == "__main__":
    sys.argv = [str(_TARGET)] + sys.argv[1:]
    runpy.run_path(str(_TARGET), run_name="__main__")
