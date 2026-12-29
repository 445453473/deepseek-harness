# -*- coding: utf-8 -*-

# @xc.asset id: _kb_profile
# @purpose: Read project_profile; kb root = frameworks/server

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

import json
from pathlib import Path

_INFO = Path("req") / "xc_spce_info.json"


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
    repo = Path(repo)
    info = repo / _INFO
    if not info.is_file():
        try:
            current = workspace_root().resolve()
        except FileNotFoundError:
            current = None
        from bootstrap import skill_root

        allowed = {skill_root().resolve()}
        if current is not None:
            allowed.add(current)
        if repo.resolve() in allowed and current is not None:
            info = current / _INFO
    if not info.is_file():
        raise SystemExit("xc_spce_info.json missing; cannot infer kb profile")
    data = json.loads(info.read_text(encoding="utf-8"))
    profile = str(data.get("project_profile") or "").strip()
    if not profile:
        raise SystemExit("project_profile empty")
    local_pack = repo / "packs" / profile
    if (local_pack / "frameworks" / "server").is_dir():
        return profile, (local_pack / "frameworks" / "server").resolve()
    from pack import knowledge_root

    kb = (knowledge_root(profile) / "frameworks" / "server").resolve()
    if not kb.is_dir():
        raise SystemExit("kb profile dir missing: frameworks/server")
    return profile, kb
