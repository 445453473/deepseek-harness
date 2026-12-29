# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-check-phase
# @layer: tool
# @stage: -
# @profile: -
# @purpose: tool-common-check-phase
# @owners: tools/common

"""phase 阻塞 precheck 入口。强制: py -3 scripts/common/tool-common-check-phase.py blueprint_ready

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
    sys.exit(run_impl("tool-common-check-phase-impl.py", HERE))
