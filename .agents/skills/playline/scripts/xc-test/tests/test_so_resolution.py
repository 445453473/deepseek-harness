# -*- coding: utf-8 -*-
"""SO 解析：只认 2-so 下 debug Logic（读兼容 1-so）；--so 显式文件。"""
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

import pytest

from adapters import assets


def _touch(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"fake so")
    return path


def test_resolve_missing_so(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    mod = root / "run" / "99999"
    mod.mkdir(parents=True)
    monkeypatch.setattr(assets.paths, "ROOT", root)
    monkeypatch.setattr(assets.paths, "module_dir", lambda m: root / "run" / m)
    doc = assets.resolve_so("99999", "99999")
    assert doc["status"] == "missing"
    assert "2-so" in doc["reason"]
    assert "compile_game.py" in doc["compile_hint"]


def test_resolve_from_2so_without_manifest(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    mod = root / "run" / "99999"
    debug = _touch(mod / "replay-table" / "2-so" / "lib99999-debug-Logic.1.0.0.so")
    monkeypatch.setattr(assets.paths, "ROOT", root)
    monkeypatch.setattr(assets.paths, "module_dir", lambda m: root / "run" / m)
    doc = assets.resolve_so("99999", "99999")
    assert doc["status"] == "ok"
    assert doc["source"] == "2-so"
    assert doc["debug"] is True
    assert doc["gate_eligible"] is True
    assert doc["path"].endswith(debug.name)


def test_resolve_legacy_1so_compatible(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    mod = root / "run" / "99999"
    debug = _touch(mod / "replay-table" / "1-so" / "lib99999-debug-Logic.1.0.0.so")
    monkeypatch.setattr(assets.paths, "ROOT", root)
    monkeypatch.setattr(assets.paths, "module_dir", lambda m: root / "run" / m)
    doc = assets.resolve_so("99999", "99999")
    assert doc["status"] == "ok"
    assert doc["source"] == "1-so"
    assert doc["path"].endswith(debug.name)


def test_resolve_json_only_missing(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    mod = root / "run" / "99999"
    leftover = mod / "replay-table" / "2-so" / "note.json"
    leftover.parent.mkdir(parents=True)
    leftover.write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(assets.paths, "ROOT", root)
    monkeypatch.setattr(assets.paths, "module_dir", lambda m: root / "run" / m)
    doc = assets.resolve_so("99999", "99999")
    assert doc["status"] == "missing"


def test_resolve_release_only_missing(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    mod = root / "run" / "99999"
    _touch(mod / "replay-table" / "2-so" / "lib99999-release-Logic.1.0.0.so")
    monkeypatch.setattr(assets.paths, "ROOT", root)
    monkeypatch.setattr(assets.paths, "module_dir", lambda m: root / "run" / m)
    doc = assets.resolve_so("99999", "99999", require_debug=True)
    assert doc["status"] == "missing"


def test_resolve_explicit_file(tmp_path):
    debug = _touch(tmp_path / "lib99999-debug-Logic.1.0.0.so")
    doc = assets.resolve_so("42332", "99999", explicit=str(debug))
    assert doc["status"] == "ok"
    assert doc["source"] == "explicit"
    assert doc["debug"] is True


def test_resolve_explicit_dir_rejected(tmp_path):
    _touch(tmp_path / "lib99999-debug-Logic.1.0.0.so")
    with pytest.raises(assets.AssetError, match="目录"):
        assets.resolve_so("42332", "99999", explicit=str(tmp_path))


def test_resolve_explicit_release_rejected_when_require_debug(tmp_path):
    release = _touch(tmp_path / "lib99999-release-Logic.1.0.0.so")
    with pytest.raises(assets.AssetError, match="debug"):
        assets.resolve_so("42332", "99999", explicit=str(release), require_debug=True)


def test_resolve_explicit_missing_file_raises(tmp_path):
    with pytest.raises(assets.AssetError):
        assets.resolve_so("42332", "99999", explicit=str(tmp_path / "nope.so"))
