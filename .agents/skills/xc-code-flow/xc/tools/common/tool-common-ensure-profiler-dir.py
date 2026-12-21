# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-ensure-profiler-dir
# @layer: tool
# @stage: -
# @profile: -
# @purpose: ensure profiler-usage-result dir + reports subdir exist (idempotent)
# @owners: tools/common
# @xc.role: generic-engine

"""Ensure the profiler-usage-result workspace directories exist.

Creates (idempotent, exist_ok=True):
  xtemp/profiler-usage-result/           # trace data root (flow-profiler.ts writes here)
  xtemp/profiler-usage-result/reports/  # xc-profile-skill HTML report output

Called by 0-init-env as the first action so downstream xc-profile / flow-profiler
never fail on a missing base directory. Does not touch change.yaml / phase / source code.

目录创建流程：

 0-init-env 第一步
        |
        v
 tool-common-ensure-profiler-dir.py
        |
        +---> mkdir profiler-usage-result/   (递归建父级)
        +---> mkdir profiler-usage-result/reports/
        |
        v
 后续 flow-profiler / xc-profile 直接读写
"""
from __future__ import annotations

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

import sys
from pathlib import Path


def repo_root() -> Path:
    """用 xc/knowledge 标记定位仓库根，找不到则回退 parents[3]。"""
    p = Path(__file__).resolve()
    for parent in [p] + list(p.parents):
        if (parent / "xc" / "knowledge").is_dir():
            return parent
    # common/ -> tools/ -> xc/ -> .xflow/ -> repo
    return Path(__file__).resolve().parents[3]


def main() -> int:
    workspace = workspace_root()
    base = workspace / "xtemp" / "profiler-usage-result"
    reports = base / "reports"
    base.mkdir(parents=True, exist_ok=True)
    reports.mkdir(parents=True, exist_ok=True)
    print(f"[ensure] {base.relative_to(workspace).as_posix()}")
    print(f"[ensure] {reports.relative_to(workspace).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
