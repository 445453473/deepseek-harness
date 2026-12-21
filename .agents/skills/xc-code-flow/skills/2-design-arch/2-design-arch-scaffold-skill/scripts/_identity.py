# -*- coding: utf-8 -*-
"""从 xc_spce_info.json + 本 skill 的 scaffold.yaml 解析脚手架身份与路径。"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def _ensure_common() -> Path:
    p = Path(__file__).resolve()
    for parent in [p, *p.parents]:
        common = parent / "xc" / "tools" / "common"
        if common.is_dir():
            if str(common) not in sys.path:
                sys.path.insert(0, str(common))
            return common
    raise SystemExit("[ERR] cannot find xc/tools/common")


_ensure_common()

from bootstrap import resolve_workspace_path, workspace_root,  repo_root  # noqa: E402
from profile_yaml import resolve_skill_yaml  # noqa: E402

_BUNDLE = resolve_skill_yaml(Path(__file__).resolve().parents[1], "scaffold.yaml")

_SPCE = workspace_root() / "doc" / "xc_spce_info.json"


def load_spce_info(root: Path | None = None) -> dict[str, Any]:
    root = root or repo_root()
    path = root / _SPCE
    if not path.is_file():
        raise SystemExit("[ERR] 缺少 %s" % path.as_posix())
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise SystemExit("[ERR] 解析失败 %s: %s" % (path.as_posix(), e))
    if not isinstance(data, dict):
        raise SystemExit("[ERR] %s 顶层必须是 object" % path.as_posix())
    from game_identity import apply_game_config
    return apply_game_config(data, root)


def identity(root: Path | None = None) -> dict[str, str]:
    """profile / module / series / game，全部来自 xc_spce_info.json。"""
    root = root or repo_root()
    data = load_spce_info(root)
    gi = data.get("game_info") if isinstance(data.get("game_info"), dict) else {}
    sv = data.get("server") if isinstance(data.get("server"), dict) else {}
    out = {
        "profile": str(data.get("project_profile") or "").strip(),
        "module": str(data.get("game_id") or gi.get("game_id") or "").strip(),
        "series": str(sv.get("logic_series") or gi.get("logic_series") or "").strip(),
        "game": str(sv.get("logic_game") or gi.get("logic_game") or "").strip(),
        "client_res_id": str(gi.get("client_res_id") or data.get("game_id") or "").strip(),
    }
    missing = [k for k, v in out.items() if not v]
    if missing:
        raise SystemExit(
            "[ERR] %s 缺字段: %s"
            % ((root / _SPCE).as_posix(), ", ".join(missing))
        )
    return out


def load_bundle(profile: str, root: Path | None = None) -> dict[str, Any]:
    del profile, root
    try:
        import yaml
    except ImportError:
        raise SystemExit("[ERR] PyYAML 未安装，无法读 scaffold.yaml")
    if not _BUNDLE.is_file():
        raise SystemExit("[ERR] scaffold.yaml 不存在: %s" % _BUNDLE.as_posix())
    data = yaml.safe_load(_BUNDLE.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise SystemExit("[ERR] scaffold.yaml 顶层必须是 mapping: %s" % _BUNDLE.as_posix())
    return data


def bundle_block(profile: str, key: str, root: Path | None = None) -> dict[str, Any]:
    data = load_bundle(profile, root)
    block = data.get(key) or {}
    return block if isinstance(block, dict) else {}


def resolve_repo_path(raw: str, root: Path | None = None) -> Path:
    p = Path(raw)
    if p.is_absolute():
        return p
    text = str(raw).replace("\\", "/")
    if text.startswith(("xc/", "skills/", "commands/")):
        return (root or repo_root()) / p
    return resolve_workspace_path(raw)
