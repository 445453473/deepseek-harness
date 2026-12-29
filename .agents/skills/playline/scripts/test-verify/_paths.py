# -*- coding: utf-8 -*-
"""test-verify 路径解析：只认 xc_spce_info + profile，不写死家族目录。

@xc.asset id: tv-paths
@layer: tool
@purpose: 统一解析 code_root / frame_dir / series_dir / game_dir / 装配清单

解析顺序：
  1) profile.yaml 的 code_root / layout
  2) xc_spce_info.json 的 server_code_root（旧字段）
  3) local-dev/game_*/games/<game_id>.json 的 server_src
  4) server/Logic 下唯一 *_server 目录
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
from bootstrap import resolve_workspace_path, workspace_root  # noqa: E402

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

_COMMON = REPO_ROOT / "scripts" / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))


def _root(root: Path | str | None) -> Path:
    return Path(root) if root else REPO_ROOT


def _profile_data(root: Path | str | None = None) -> dict:
    try:
        import profile_yaml
    except Exception:
        return {}
    try:
        return profile_yaml.profile_data(_root(root)) or {}
    except Exception:
        return {}


def spce_info(root: Path | str | None = None) -> dict:
    try:
        import game_identity
        return game_identity.load_spce(_root(root))
    except Exception:
        path = workspace_root() / "req" / "xc_spce_info.json"
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}


def game_info(root: Path | str | None = None) -> dict:
    try:
        import game_identity
        return game_identity.game_info(_root(root))
    except Exception:
        return spce_info(root).get("game_info") or {}


def _resolve(root: Path, raw: str) -> Path:
    path = Path(raw)
    return path if path.is_absolute() else resolve_workspace_path(raw)


def server_code_root(root: Path | str | None = None) -> Path | None:
    r = _root(root)
    raw = str(_profile_data(r).get("code_root") or "").strip()
    if not raw:
        raw = str(spce_info(r).get("server_code_root") or "").strip()
    if raw:
        path = _resolve(r, raw)
        if path.is_dir():
            return path
    game_id = str(game_info(r).get("game_id") or "").strip()
    if game_id:
        local_dev = workspace_root() / "xcodeDev" / "game" / "local-dev"
        for manifest in sorted(local_dev.glob("game_*/games/%s.json" % game_id)):
            try:
                data = json.loads(manifest.read_text(encoding="utf-8-sig"))
            except (OSError, ValueError):
                continue
            parts = str(data.get("server_src") or "").replace("\\", "/").split("/")
            if len(parts) >= 3 and parts[0] == "server" and parts[1] == "Logic":
                path = workspace_root() / "xcodeDev" / "game" / "server" / "Logic" / parts[2]
                if path.is_dir():
                    return path
    base = workspace_root() / "xcodeDev" / "game" / "server" / "Logic"
    cands = sorted(p for p in base.glob("*_server") if p.is_dir()) if base.is_dir() else []
    return cands[0] if len(cands) == 1 else None


def layout_path(
    code_root: Path | str,
    key: str,
    *,
    series: str = "",
    game: str = "",
    root: Path | str | None = None,
) -> Path | None:
    data = _profile_data(root)
    raw = str((data.get("layout") or {}).get(key) or "").strip()
    if not raw:
        return None
    lay = data.get("layout") or {}
    fmt = {k: str(v).format(series=series, game=game) for k, v in lay.items()}
    fmt.update({"series": series, "game": game})
    try:
        raw = raw.format(**fmt)
    except KeyError:
        return None
    path = Path(raw)
    return path if path.is_absolute() else (Path(code_root) / path)


def frame_dir(code_root: Path | str, root: Path | str | None = None) -> Path | None:
    path = layout_path(code_root, "frame_dir", root=root)
    if path and path.is_dir():
        return path
    src = Path(code_root) / "src"
    cands = sorted(p for p in src.glob("*_frame") if p.is_dir()) if src.is_dir() else []
    return cands[0] if len(cands) == 1 else None


def series_dir(
    code_root: Path | str, series: str, root: Path | str | None = None
) -> Path | None:
    path = layout_path(code_root, "series_dir", series=series, root=root)
    if path and path.is_dir():
        return path
    path = Path(code_root) / "src" / ("game_%s" % series)
    return path if path.is_dir() else None


def game_dir(
    code_root: Path | str,
    series: str,
    game: str,
    root: Path | str | None = None,
) -> Path | None:
    path = layout_path(code_root, "game_dir", series=series, game=game, root=root)
    if path and path.is_dir():
        return path
    parent = series_dir(code_root, series, root=root)
    if parent is None:
        return None
    path = parent / ("%s_server" % game)
    return path if path.is_dir() else None


def series_token(series: str | None) -> str:
    value = str(series or "").strip()
    return value[5:] if value.startswith("game_") else value


def known_series(root: Path | str | None = None) -> set[str]:
    r = _root(root)
    out: set[str] = set()
    bases = []
    code_root = server_code_root(r)
    if code_root:
        bases.append(code_root / "src")
    bases.append(workspace_root() / "xcodeDev" / "game" / "local-dev")
    for base in bases:
        if not base.is_dir():
            continue
        for child in base.glob("game_*"):
            if child.is_dir():
                out.add(child.name[5:])
    return out


def local_dev_dir(root: Path | str | None = None) -> Path:
    return workspace_root() / "xcodeDev" / "game" / "local-dev"
