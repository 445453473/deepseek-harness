# -*- coding: utf-8 -*-

# @xc.asset id: _kb_profile
# @purpose: Read project_profile; kb root = frameworks/server/<profile>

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

import json
from pathlib import Path

_INFO = workspace_root() / "doc" / "xc_spce_info.json"


def _knowledge_root_from_profile(path: Path) -> str:
    """支持 common.knowledge_root 与历史扁平 knowledge_root。"""
    if not path.is_file():
        return ""
    for raw in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, _, value = line.partition(":")
        if key.strip() == "knowledge_root":
            return value.strip().strip("'\"")
    return ""


def load_profile(repo: Path) -> tuple[str, Path]:
    info = repo / _INFO
    if not info.is_file():
        raise SystemExit("xc_spce_info.json missing; cannot infer kb profile")
    data = json.loads(info.read_text(encoding="utf-8"))
    profile = str(data.get("project_profile") or "").strip()
    if not profile:
        raise SystemExit("project_profile empty")
    root = str((data.get("project_info") or {}).get("knowledge_root_path") or "").strip()
    if not root:
        root = _knowledge_root_from_profile(repo / "xc" / "profiles" / profile / "profile.yaml")
    if not root:
        raise SystemExit("knowledge_root_path empty")
    kb = (repo / root / "frameworks" / "server" / profile).resolve()
    if not kb.is_dir():
        raise SystemExit("kb profile dir missing: frameworks/server/%s" % profile)
    return profile, kb
