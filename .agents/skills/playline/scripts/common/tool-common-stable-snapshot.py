#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把需求到详细设计的稳定产物快照到 run/stable/<series>/<module>/（直接覆盖）。
可提交 git；代码阶段（land-source）不备份，代码以入库为准。"""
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
from bootstrap import resolve_workspace_path, workspace_root  # noqa: E402

import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
XTEMP = workspace_root() / "run"
STAGES = ("brief", "contract", "blueprint")
SKIP_DIRS = {
    "runtime",
    "ir",
    "__pycache__",
    "autogen_fgui",
    "fgui_publish_tmp",
    "quality-compare",
    "agent_results",
}
SPEC_VERSION_RE = re.compile(r"(?m)^\s*spec_version:\s*['\"]?([^'\"\s]+)")
MODULE_RE = re.compile(r"(?m)^\s*(?:id|game_id):\s*['\"]?([A-Za-z0-9_][\w-]*)")
SERIES_RE = re.compile(r"(?m)^\s*logic_series:\s*['\"]?([A-Za-z0-9_][\w-]*)")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _module_id(module_dir: Path) -> str:
    for path in (module_dir / "change.yaml", XTEMP / "change.yaml"):
        if path.is_file():
            match = MODULE_RE.search(path.read_text(encoding="utf-8", errors="replace"))
            if match:
                return match.group(1)
    return module_dir.name


def _series(module_dir: Path) -> str:
    for path in (module_dir / "change.yaml", XTEMP / "change.yaml"):
        if path.is_file():
            match = SERIES_RE.search(path.read_text(encoding="utf-8", errors="replace"))
            if match:
                return match.group(1)
    return ""


def _spec_version(module_dir: Path) -> str:
    for path in (module_dir / "change.yaml", XTEMP / "change.yaml"):
        if path.is_file():
            match = SPEC_VERSION_RE.search(
                path.read_text(encoding="utf-8", errors="replace")
            )
            if match:
                return match.group(1)
    return ""


def _is_skipped(path: Path) -> bool:
    return any(part in SKIP_DIRS for part in path.parts)


def _collect(module_dir: Path) -> list[Path]:
    files: list[Path] = []
    for stage in STAGES:
        root = module_dir / stage
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*")):
            if path.is_file() and not _is_skipped(path.relative_to(module_dir)):
                files.append(path)
    return files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="快照需求到详细设计的稳定产物（不含代码）"
    )
    parser.add_argument("--module", default="", help="模块 id，缺省读 change.yaml")
    parser.add_argument("--module-dir", default="", help="覆盖模块目录")
    parser.add_argument("--version", default="", help="manifest 版本标记，缺省 spec_version")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    if args.module_dir:
        module_dir = Path(args.module_dir)
        if not module_dir.is_absolute():
            module_dir = resolve_workspace_path(str(module_dir)).resolve()
    else:
        module = args.module.strip() or _module_id(XTEMP)
        if not module:
            print("[ERR] need --module / --module-dir", flush=True)
            return 2
        module_dir = XTEMP / module

    if not module_dir.is_dir():
        print("[ERR] module-dir missing: %s" % module_dir, flush=True)
        return 2

    version = (args.version or _spec_version(module_dir) or "snapshot").strip()
    series = _series(module_dir) or "unknown"
    target = XTEMP / "stable" / series / module_dir.name

    files = _collect(module_dir)
    if not files:
        print("[ERR] no stable artifacts under %s" % module_dir, flush=True)
        return 2

    print(
        "[stable] module=%s version=%s files=%d dry=%s"
        % (module_dir.name, version, len(files), args.dry_run),
        flush=True,
    )
    if not args.dry_run:
        for stage in STAGES:
            if (target / stage).is_dir():
                shutil.rmtree(target / stage)
        target.mkdir(parents=True, exist_ok=True)

    manifest = {
        "module": _module_id(module_dir),
        "series": series,
        "version": version,
        "created_at": dt.datetime.now().isoformat(timespec="seconds"),
        "stages": list(STAGES),
        "exclude": sorted(SKIP_DIRS),
        "files": [],
    }
    for path in files:
        rel = path.relative_to(module_dir).as_posix()
        manifest["files"].append({"path": rel, "sha256": _sha(path)})
        if args.dry_run:
            print("[copy] %s" % rel, flush=True)
            continue
        dst = target / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dst)

    if not args.dry_run:
        (target / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        print("[OK] stable -> %s" % target, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
