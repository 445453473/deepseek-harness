# -*- coding: utf-8 -*-
"""CLI shim → tool-ci-gen-proto.py"""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

_TARGET = Path(__file__).with_name("tool-ci-gen-proto.py")
sys.argv[0] = str(_TARGET)
runpy.run_path(str(_TARGET), run_name="__main__")
