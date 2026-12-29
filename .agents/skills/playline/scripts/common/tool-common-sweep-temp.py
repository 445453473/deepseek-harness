# -*- coding: utf-8 -*-
"""清理流程运行时临时残留（阶段收口自动调用；只删白名单模式，不动产物）。

用法：
  py -3 tool-common-sweep-temp.py --module <id> [--dry-run]

清理项（相对 run/<module>/）：
  - brief/_tmp_*
  - brief/runtime/spec_check/_tmp_*、_gen02.py
  - blueprint/client/fgui/agent_results/（目录）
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
import sys
from pathlib import Path


def _utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


_utf8_stdio()

PATTERNS = [
    ("brief", "_tmp_*"),
    ("brief/runtime/spec_check", "_tmp_*"),
    ("brief/runtime/spec_check", "_gen02.py"),
]
DIRS = ["blueprint/client/fgui/agent_results"]
KEEP_LATEST = [("land-source/runtime/build_rounds", "round-*.log", 20)]
FILES = []


def sweep(module_dir: Path, dry_run: bool) -> list:
    removed = []
    for rel, pattern in PATTERNS:
        d = module_dir / rel
        if not d.is_dir():
            continue
        for p in sorted(d.glob(pattern)):
            if p.is_file():
                removed.append(p)
    for rel in DIRS:
        d = module_dir / rel
        if d.is_dir():
            removed.append(d)
    for rel, pattern, keep in KEEP_LATEST:
        d = module_dir / rel
        if d.is_dir():
            logs = sorted(d.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
            removed.extend(logs[keep:])
    for rel in FILES:
        p = module_dir / rel
        if p.is_file():
            removed.append(p)

    for p in removed:
        if dry_run:
            print("[dry-run] %s" % p.as_posix(), flush=True)
            continue
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
        else:
            try:
                p.unlink()
            except OSError:
                continue
        print("[sweep] %s" % p.as_posix(), flush=True)
    print("[sweep] %s %d 项" % ("计划清理" if dry_run else "已清理", len(removed)), flush=True)
    return removed


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module", required=True)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    root = Path(__file__).resolve().parents[2]
    module_dir = workspace_root() / "run" / args.module
    if not module_dir.is_dir():
        print("[sweep] module 目录不存在：%s" % module_dir.as_posix(), flush=True)
        return 0
    sweep(module_dir, args.dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
