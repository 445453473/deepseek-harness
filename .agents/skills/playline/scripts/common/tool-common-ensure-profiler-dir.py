# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-ensure-profiler-dir
# @layer: tool
# @stage: -
# @profile: -
# @purpose: do not pre-create empty profiler directories
# @owners: tools/common
# @xc.role: generic-engine

"""Do not pre-create empty profiler directories.

`run/profiler-usage-result/` and `reports/` are created by the profiler or
play-profile writer when the first real trace or HTML report is written.
ready-host no longer calls this script.
"""
from __future__ import annotations


def main() -> int:
    print("[skip] profiler 目录在首次写入 trace 或报告时再创建")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
