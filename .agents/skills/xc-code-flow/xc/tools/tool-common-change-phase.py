# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-change-phase
# @layer: tool
# @stage: -
# @profile: -
# @purpose: tool-common-change-phase
# @owners: tools

"""change.yaml.phase 写盘/校验入口。强制: py -3 .xflow/xc/tools/tool-common-change-phase.py --set detailed

误用 PATH 的 python(2.7) 时自动转调 py -3。
"""
from __future__ import print_function

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from _py3_launcher import run_impl  # noqa: E402


if __name__ == "__main__":
    sys.exit(run_impl("tool-common-change-phase-impl.py"))
