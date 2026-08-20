# -*- coding: utf-8 -*-

# @xc.asset id: tool-tk-migrate-legacy-task-md
# @layer: tool
# @stage: tk
# @profile: -
# @purpose: tool-tk-migrate-legacy-task-md
# @owners: tools
# @xc.role: generic-engine

"""Migrate legacy monolithic task.md → task_server.md + index shell.

Does NOT invent client tasks. If task.md is already an index shell, no-op.

Usage:
  py -3 migrate_legacy_task_md.py --module-dir .xflow/xc/xtemp/<module>
  py -3 migrate_legacy_task_md.py --module-dir … --force-index
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

_COMMON = Path(__file__).resolve().parents[1] / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

from lane_lib import LANE_TASK_FILES, write_lane_status, write_task_index_shell


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--module-dir", required=True)
    p.add_argument(
        "--force-index",
        action="store_true",
        help="rewrite task.md index even if task_server already exists",
    )
    args = p.parse_args(argv)
    module_dir = Path(args.module_dir)
    legacy = module_dir / "task.md"
    server = module_dir / LANE_TASK_FILES["server"]

    if not legacy.is_file() and not server.is_file():
        print("[ERR] no task.md or task_server.md", flush=True)
        return 2

    if legacy.is_file():
        text = legacy.read_text(encoding="utf-8")
        is_shell = "兼容壳" in text or "任务索引" in text[:80]
        if not server.is_file():
            if is_shell:
                print("[ERR] task.md is index shell but task_server.md missing", flush=True)
                return 2
            shutil.copy2(legacy, server)
            print("[OK] copied task.md → task_server.md", flush=True)
        elif not is_shell and args.force_index:
            bak = module_dir / "task.md.bak.pre-lane"
            if not bak.is_file():
                shutil.copy2(legacy, bak)
                print("[OK] backup %s" % bak, flush=True)
    elif server.is_file():
        print("[OK] task_server.md already present", flush=True)

    client_md = module_dir / LANE_TASK_FILES["client"]
    present = ["server"]
    if client_md.is_file():
        present.append("client")
    write_task_index_shell(module_dir, present)
    write_lane_status(
        module_dir,
        server="tasked" if server.is_file() else "absent",
        client="tasked" if client_md.is_file() else "absent",
    )
    print("[OK] wrote index shell + lane_status", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
