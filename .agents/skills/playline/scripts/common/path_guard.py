#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""产物路径守卫：阶段产物一律解析到 <module_dir> 下，拒绝逃逸。"""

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

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
XTEMP_DIR = workspace_root() / "run"

STAGE_DIRS = ("brief", "contract", "blueprint", "land-source", "replay-table", "accept-build", "runtime")

ROOT = Path(__file__).resolve().parents[2]
XTEMP_ROOT = (workspace_root() / "run").resolve()


def assert_under_run(artifact: Path | str, label: str = "--module-dir") -> Path:
    """把模块目录解析到 <repo>/run 下；相对路径相对仓库根。

    逃出 run 或未指向 run 下的模块目录时报错退出。
    """
    text = str(artifact or "").strip()
    if not text:
        raise SystemExit("FAIL %s 为空" % label)
    raw = Path(text)
    cand = raw.resolve() if raw.is_absolute() else (workspace_root() / text).resolve()
    try:
        rel = cand.relative_to(XTEMP_ROOT)
    except ValueError:
        raise SystemExit("FAIL %s 必须位于 %s 下：%s"
                         % (label, XTEMP_ROOT.as_posix(), cand.as_posix()))
    if not rel.parts:
        raise SystemExit("FAIL %s 必须指向 run 下的模块目录：%s" % (label, cand.as_posix()))
    return cand


def assert_under_run(path: Path | str, label: str = "path") -> Path:
    """把 --module-dir 之类入参解析到 run 下，逃逸即报错。"""
    p = Path(path)
    cand = p.resolve() if p.is_absolute() else (workspace_root() / p).resolve()
    try:
        cand.relative_to(XTEMP_DIR.resolve())
    except ValueError:
        raise SystemExit("FAIL %s 必须位于 %s 下：%s"
                         % (label, XTEMP_DIR.as_posix(), cand.as_posix()))
    return cand


def resolve_module_artifact(module_dir: Path | str, raw: str) -> Path:
    """把 --out / 产物相对路径解析到 module_dir 下。

    - 绝对路径必须位于 module_dir 内；
    - 相对路径一律相对 module_dir（不再相对 CWD）；
    - 解析后逃出 module_dir 直接报错。
    """
    md = Path(module_dir).resolve()
    text = str(raw or "").strip()
    if not text:
        raise ValueError("产物路径为空")
    p = Path(text)
    cand = p.resolve() if p.is_absolute() else (md / text).resolve()
    try:
        cand.relative_to(md)
    except ValueError:
        raise ValueError("产物路径必须位于 %s 下：%s" % (md.as_posix(), cand.as_posix()))
    return cand


def module_dir_from_path(artifact: Path | str) -> Path | None:
    """由 <module_dir>/<stage>/... 产物反推 module_dir。"""
    p = Path(artifact).resolve()
    for parent in p.parents:
        if parent.parent.name == "run":
            return parent
    return None


def stray_stage_dirs(repo: Path | str) -> list[Path]:
    root = Path(repo)
    return [root / name for name in STAGE_DIRS if (root / name).is_dir() and name != "runtime"]
