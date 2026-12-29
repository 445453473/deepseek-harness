#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @xc.asset id: tool-common-check-stray-artifacts
# @layer: tool
# @stage: -
# @purpose: 仓库根出现阶段目录（brief/contract/blueprint/land-source/replay-table/accept-build）即告警/阻断
"""禁止把阶段产物写到仓库根：路径应从 module_dir 展开。"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

_COMMON = Path(__file__).resolve().parent
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from path_guard import stray_stage_dirs  # noqa: E402
from bootstrap import skill_root, workspace_root  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--report", default="")
    ap.add_argument("--gate", action="store_true")
    args = ap.parse_args(argv)

    repo = Path(args.repo).resolve()
    roots = []
    candidates = [repo, skill_root()]
    try:
        candidates.append(workspace_root())
    except FileNotFoundError:
        pass
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved not in roots:
            roots.append(resolved)
    stray = []
    for root in roots:
        stray.extend(stray_stage_dirs(root))
    lines = ["# 仓库根阶段目录检查", "", "结果：%s" % ("失败" if stray else "通过"), ""]
    if stray:
        lines += ["- 阶段目录必须位于 `run/<module>/`；仓库根发现："]
        lines += ["  - `%s`" % p.as_posix() for p in stray]
        lines += ["", "处理：删除该目录内容，产物改写到 `run/<module>/`。"]
    else:
        lines.append("- 无")
    report = Path(args.report) if args.report else None
    if report:
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(("FAIL" if stray else "OK") + " stray=%d" % len(stray) + ((" report=%s" % report.as_posix()) if report else ""))
    return 1 if (stray and args.gate) else 0


if __name__ == "__main__":
    sys.exit(main())
