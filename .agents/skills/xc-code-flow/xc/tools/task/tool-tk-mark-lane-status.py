# -*- coding: utf-8 -*-

# @xc.asset id: tool-tk-mark-lane-status
# @layer: tool
# @stage: tk
# @profile: -
# @purpose: tool-tk-mark-lane-status
# @owners: tools
# @xc.role: generic-engine

"""Update runtime/lane_status.yaml and optional task.md index shell.

Usage:
  py -3 mark_lane_status.py --module-dir … --lane both --status tasked
  py -3 mark_lane_status.py --module-dir … --lane server --status tasked --write-index

5-task 收尾必须：--status tasked --write-index（禁止写成 completed）。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

_COMMON = Path(__file__).resolve().parents[1] / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

from lane_lib import expand_lanes, norm_lane, write_lane_status, write_task_index_shell

# absent=未做；tasked=5-task 已交付；implementing/done=6-code-implement 用
ALLOWED_STATUS = frozenset({"absent", "tasked", "implementing", "done"})
# 常见误用：completed 不是合法 lane 状态
REJECT_STATUS = frozenset({"completed", "complete", "finish", "finished", "ok"})


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--module-dir", required=True)
    p.add_argument("--lane", default="both")
    p.add_argument(
        "--status",
        required=True,
        help="absent|tasked|implementing|done（5-task 必须 tasked）",
    )
    p.add_argument("--write-index", action="store_true", help="rewrite compat task.md shell")
    args = p.parse_args(argv)

    status = (args.status or "").strip().lower()
    if status in REJECT_STATUS:
        print(
            "[ERR] status=%r invalid; 5-task must use --status tasked "
            "(not completed). Later code-implement may use implementing|done."
            % args.status,
            flush=True,
        )
        return 1
    if status not in ALLOWED_STATUS:
        print(
            "[ERR] status=%r not in %s"
            % (args.status, "|".join(sorted(ALLOWED_STATUS))),
            flush=True,
        )
        return 1

    module_dir = Path(args.module_dir)
    try:
        lane = norm_lane(args.lane)
    except ValueError as e:
        print("[ERR] %s" % e, flush=True)
        return 1

    kwargs = {}
    if lane == "both":
        kwargs["server"] = status
        kwargs["client"] = status
        kwargs["integration"] = status
        present = ["server", "client"]
    elif lane == "integration":
        kwargs["integration"] = status
        present = expand_lanes("both")
    else:
        kwargs[lane] = status
        present = [lane]

    path = write_lane_status(module_dir, **kwargs)
    print("[OK] wrote %s %s" % (path, kwargs), flush=True)

    if args.write_index:
        idx = write_task_index_shell(module_dir, present)
        print("[OK] index shell %s" % idx, flush=True)
    elif status == "tasked":
        print(
            "[WARN] 5-task delivery needs --write-index to create task.md; "
            "otherwise check_task_md --require-delivery will fail",
            flush=True,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
