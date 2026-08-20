# -*- coding: utf-8 -*-
"""CLI shim → tool-da-clean-from-arch-artifacts.py"""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

_TARGET = Path(__file__).with_name("tool-da-clean-from-arch-artifacts.py")
sys.argv[0] = str(_TARGET)
runpy.run_path(str(_TARGET), run_name="__main__")
