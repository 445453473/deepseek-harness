# -*- coding: utf-8 -*-
"""身份解析：game_info 为客户端/兼容字段，server 块为服务端身份。

xc_spce_info.json 声明本次目标（project_profile + game_id）和 spec_info。
该 game_id 的玩法配置在 profiles/<profile>/games/<game_id>.yaml。spec_info 以 JSON 为准。
load_spce 把二者合成旧读取方看到的同一份视图。

服务端规则：
  - logic_series = server.logic_series（即基线名）
  - logic_game   = server.logic_game
  - game_key     = logic_game（替代旧 game_key）
旧文件没有 server 块时回退到 game_info 的旧字段。
没有 games/<game_id>.yaml 时，原样返回 JSON（测试里的完整 JSON 仍可用）。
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
from bootstrap import workspace_root  # noqa: E402

import json
from pathlib import Path

_POINTER_KEYS = {"_comment", "config_index", "project_profile", "game_id", "spec_info"}


def repo_root(start: Path | None = None) -> Path:
    here = (start or Path(__file__)).resolve()
    for parent in [here, *here.parents]:
        if (parent / "xc" / "knowledge").is_dir():
            return parent
    return Path.cwd()


def root_from_spce(path: Path | str) -> Path:
    resolved = Path(path).resolve()
    parts = resolved.parts
    for index, part in enumerate(parts):
        if part == ".xflow":
            return Path(*parts[:index]) if index else resolved.parent
    return resolved.parent


def game_config_path(root: Path | str, profile: str, game_id: str) -> Path:
    return (
        Path(root)
        / "xc"
        / "profiles"
        / profile
        / "games"
        / ("%s.yaml" % game_id)
    )


def _read_yaml(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        import yaml
    except ImportError:
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    return data if isinstance(data, dict) else {}


def apply_game_config(data: dict, root: Path | str | None = None) -> dict:
    """用 games/<game_id>.yaml 补上 JSON 里不再存放的配置。"""
    if not isinstance(data, dict):
        return {}
    r = Path(root) if root else repo_root()
    gi = data.get("game_info") if isinstance(data.get("game_info"), dict) else {}
    profile = str(data.get("project_profile") or "").strip()
    game_id = str(data.get("game_id") or gi.get("game_id") or "").strip()
    if not profile or not game_id:
        return data
    cfg = _read_yaml(game_config_path(r, profile, game_id))
    if not cfg:
        return data
    merged = dict(data)
    client_block = None
    for key, value in cfg.items():
        if key in _POINTER_KEYS:
            continue
        if key == "client" and isinstance(value, dict):
            client_block = value
            continue
        merged[key] = value
    if isinstance(client_block, dict):
        game_info = dict(merged.get("game_info") or {})
        game_info.update(client_block)
        merged["game_info"] = game_info
    pointer_id = str(data.get("game_id") or "").strip()
    if pointer_id:
        merged["game_id"] = pointer_id
    if str(data.get("project_profile") or "").strip():
        merged["project_profile"] = str(data.get("project_profile")).strip()
    gi_out = merged.get("game_info")
    game_name = str(merged.get("game_name") or "").strip()
    if isinstance(gi_out, dict) and (pointer_id or game_name):
        gi_out = dict(gi_out)
        if pointer_id and not str(gi_out.get("game_id") or "").strip():
            gi_out["game_id"] = pointer_id
        if game_name:
            gi_out["game_name"] = game_name
        if game_name and not str(gi_out.get("game_label") or "").strip():
            gi_out["game_label"] = game_name
        merged["game_info"] = gi_out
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
    r = Path(root) if root else repo_root()
    path = r / workspace_root() / "doc" / "xc_spce_info.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return apply_game_config(data, r)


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
