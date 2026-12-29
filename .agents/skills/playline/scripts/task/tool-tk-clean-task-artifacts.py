# -*- coding: utf-8 -*-

# @xc.asset id: tool-tk-clean-task-artifacts
# @layer: tool
# @stage: tk
# @profile: -
# @purpose: tool-tk-clean-task-artifacts
# @owners: tools
# @xc.role: generic-engine

"""清理 5-task 产物，便于重跑生成。

Usage:
  py -3 clean_task_artifacts.py --module-dir run/hangzhouMahjong --lane server
  py -3 clean_task_artifacts.py --module-dir … --lane both --reset-phase blueprint_ready
  py -3 clean_task_artifacts.py --module-dir … --lane server --purge-export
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
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

_COMMON = Path(__file__).resolve().parents[1] / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from lane_lib import LANE_TASK_FILES  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
CHANGE_PHASE = REPO_ROOT / "scripts" / "change_phase.py"
CHANGE_YAML = workspace_root() / "run" / "change.yaml"


def _rm(path: Path, *, dry_run: bool) -> None:
    if path.is_file():
        print("[del] %s" % path, flush=True)
        if not dry_run:
            path.unlink()
    elif path.is_dir():
        print("[del-dir] %s" % path, flush=True)
        if not dry_run:
            shutil.rmtree(path)
    else:
        print("[skip] %s" % path, flush=True)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Clean task lane artifacts for regen")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--lane", default="server", help="server|client|both")
    p.add_argument(
        "--reset-phase",
        default="",
        help="optional: blueprint_ready (reset change.yaml.phase for 5-task re-entry)",
    )
    p.add_argument(
        "--purge-export",
        action="store_true",
        help="also remove land-source export cards (T*.yaml/.ctx.md/.touched.txt)",
    )
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)

    module_dir = Path(args.module_dir)
    lane = args.lane.strip().lower()
    files = [module_dir / "task.md", module_dir / "integration.md"]
    if lane in ("server", "both"):
        files.append(module_dir / LANE_TASK_FILES["server"])
    if lane in ("client", "both"):
        files.append(module_dir / LANE_TASK_FILES["client"])
    files.append(module_dir / "runtime" / "lane_status.yaml")
    files.append(module_dir / "runtime" / "scaffold" / ("%s.skeleton.md" % Path(LANE_TASK_FILES["server"]).stem))

    for f in files:
        if f.is_file():
            _rm(f, dry_run=args.dry_run)
        else:
            print("[skip] %s" % f, flush=True)

    # 5-task 过程物：shards / parallel_waves（不影响 6 的 export，除非 --purge-export）
    if lane in ("server", "both"):
        srv = module_dir / "runtime" / "tasks" / "server"
        for name in ("parallel_waves.yaml", "parallel_waves.md"):
            _rm(srv / name, dry_run=args.dry_run)
        _rm(srv / "shards", dry_run=args.dry_run)
        if args.purge_export and srv.is_dir():
            for pat in ("T*.yaml", "T*.ctx.md", "T*.touched.txt"):
                for f in srv.glob(pat):
                    _rm(f, dry_run=args.dry_run)

    if lane in ("client", "both"):
        cli = module_dir / "runtime" / "tasks" / "client"
        for name in ("parallel_waves.yaml", "parallel_waves.md"):
            _rm(cli / name, dry_run=args.dry_run)
        _rm(cli / "shards", dry_run=args.dry_run)
        if args.purge_export and cli.is_dir():
            for pat in ("T*.yaml", "T*.ctx.md", "T*.touched.txt"):
                for f in cli.glob(pat):
                    _rm(f, dry_run=args.dry_run)

    if args.reset_phase:
        if not CHANGE_PHASE.is_file():
            print("[ERR] missing %s" % CHANGE_PHASE, flush=True)
            return 1
        cmd = [
            "py",
            "-3",
            str(CHANGE_PHASE),
            "--set",
            args.reset_phase,
            "--path",
            str(CHANGE_YAML),
        ]
        print("[phase] " + " ".join(cmd), flush=True)
        if not args.dry_run:
            return subprocess.call(cmd)
    return 0


if __name__ == "__main__":
    sys.exit(main())
