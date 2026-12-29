# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-change-phase
# @layer: tool
# @stage: -
# @profile: -
# @purpose: tool-common-change-phase
# @owners: tools/common

"""change.yaml.phase 写盘/校验入口。强制: py -3 scripts/common/tool-common-change-phase.py --set blueprint_ready

误用 PATH 的 python(2.7) 时自动转调 py -3。
"""
from __future__ import print_function

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

from _py3_launcher import run_impl  # noqa: E402


if __name__ == "__main__":
    sys.exit(run_impl("tool-common-change-phase-impl.py", HERE))
