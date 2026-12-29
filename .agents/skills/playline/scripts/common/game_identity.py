# -*- coding: utf-8 -*-
"""身份解析：game_info 为客户端/兼容字段，server 块为服务端身份。

xc_spce_info.json 是本次目标、玩法身份和 spec_info 的唯一配置源。
load_spce 把 client / server / game_name 合成旧读取方看到的同一份视图。

服务端规则：
  - logic_series = server.logic_series（即基线名）
  - logic_game   = server.logic_game
  - game_key     = logic_game（替代旧 game_key）
旧文件没有 server 块时回退到 game_info 的旧字段。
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

import json
from pathlib import Path


def repo_root(start: Path | None = None) -> Path:
    here = (start or Path(__file__)).resolve()
    for parent in [here, *here.parents]:
        if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()):
            return parent
    return Path.cwd()


def root_from_spce(path: Path | str) -> Path:
    resolved = Path(path).resolve()
    parts = resolved.parts
    for index, part in enumerate(parts):
        if part == ".xflow":
            return Path(*parts[:index]) if index else resolved.parent
    return repo_root()


def apply_game_config(data: dict, root: Path | str | None = None) -> dict:
    """把 JSON 里的 client / server / game_name 合成旧读取方看到的同一份视图。"""
    del root
    if not isinstance(data, dict):
        return {}
    merged = dict(data)
    game_info = dict(merged.get("game_info") or {}) if isinstance(merged.get("game_info"), dict) else {}
    client_block = merged.get("client") if isinstance(merged.get("client"), dict) else None
    if isinstance(client_block, dict):
        game_info.update(client_block)
    pointer_id = str(merged.get("game_id") or game_info.get("game_id") or "").strip()
    game_name = str(merged.get("game_name") or game_info.get("game_name") or "").strip()
    if pointer_id:
        merged["game_id"] = pointer_id
        if not str(game_info.get("game_id") or "").strip():
            game_info["game_id"] = pointer_id
    if game_name:
        merged["game_name"] = game_name
        game_info["game_name"] = game_name
        if not str(game_info.get("game_label") or "").strip():
            game_info["game_label"] = game_name
    server = merged.get("server") if isinstance(merged.get("server"), dict) else {}
    if server:
        series = str(server.get("logic_series") or "").strip()
        game = str(server.get("logic_game") or "").strip()
        if series and not str(game_info.get("logic_series") or "").strip():
            game_info["logic_series"] = series
        if game:
            if not str(game_info.get("logic_game") or "").strip():
                game_info["logic_game"] = game
            if not str(game_info.get("game_key") or "").strip():
                game_info["game_key"] = game
    if game_info:
        merged["game_info"] = game_info
    return merged


def load_spce_file(path: Path | str) -> dict:
    file = Path(path)
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return apply_game_config(data, root_from_spce(file))


def load_spce(root: Path | str | None = None) -> dict:
    del root
    path = workspace_root() / "req" / "xc_spce_info.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return apply_game_config(data)


def server_identity(root: Path | str | None = None) -> dict:
    data = load_spce(root)
    sv = data.get("server") or {}
    gi = data.get("game_info") or {}
    series = str(sv.get("logic_series") or gi.get("logic_series") or "").strip()
    game = str(sv.get("logic_game") or gi.get("logic_game") or "").strip()
    return {
        "logic_series": series,
        "logic_game": game,
        "game_key": game or str(gi.get("game_key") or "").strip(),
        "baseline": series,
    }


def game_info(root: Path | str | None = None) -> dict:
    """客户端字段 + 服务端派生字段的合并视图（旧读取方兼容）。"""
    data = load_spce(root)
    gi = dict(data.get("game_info") or {})
    if str(data.get("game_id") or "").strip():
        gi["game_id"] = str(data.get("game_id")).strip()
    if str(data.get("game_name") or "").strip():
        gi["game_name"] = str(data.get("game_name")).strip()
    sv = server_identity(root)
    gi["logic_series"] = sv["logic_series"]
    gi["logic_game"] = sv["logic_game"]
    gi["game_key"] = sv["game_key"]
    return gi
