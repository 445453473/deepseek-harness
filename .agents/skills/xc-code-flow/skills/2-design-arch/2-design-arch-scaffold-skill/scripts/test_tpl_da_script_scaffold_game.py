# -*- coding: utf-8 -*-
"""契约测试：脚手架不得覆盖已有 common_game。"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("tpl-da-script-scaffold-game.py")


def load_mod():
    spec = importlib.util.spec_from_file_location("scaffold_game", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def fake_layout(code_root: Path, key: str, **kw):
    series = kw.get("series")
    game = kw.get("game")
    base = code_root / "src"
    if key == "series_dir":
        return base / ("game_%s" % series)
    if key == "game_dir":
        return base / ("game_%s" % series) / ("%s_server" % game)
    return None


def seed(code_root: Path, *, with_common: bool) -> None:
    (code_root / "src/game_simple/common_game").mkdir(parents=True)
    (code_root / "src/game_simple/common_game/a.h").write_text("x", encoding="utf-8")
    (code_root / "src/game_simple/simple_server").mkdir(parents=True)
    (code_root / "src/game_simple/simple_server/m.cpp").write_text("x", encoding="utf-8")
    if with_common:
        common = code_root / "src/game_s/common_game"
        common.mkdir(parents=True)
        (common / "keep.h").write_text("x", encoding="utf-8")


def test_new_mode_refuses_existing_common(tmp_path, monkeypatch):
    mod = load_mod()
    monkeypatch.setattr(mod, "layout_path", fake_layout)
    code = tmp_path / "code"
    seed(code, with_common=True)
    with pytest.raises(FileExistsError, match="common_game"):
        mod.build_scaffold_jobs(code, "s", "g", "new", force=True)


def test_existing_mode_copies_only_game_server(tmp_path, monkeypatch):
    mod = load_mod()
    monkeypatch.setattr(mod, "layout_path", fake_layout)
    code = tmp_path / "code"
    seed(code, with_common=True)
    jobs = mod.build_scaffold_jobs(code, "s", "g", "existing")
    assert len(jobs) == 1
    assert jobs[0].src == code / "src/game_simple/simple_server"
    assert "common_game" not in jobs[0].src.parts


def test_new_mode_empty_series_ok(tmp_path, monkeypatch):
    mod = load_mod()
    monkeypatch.setattr(mod, "layout_path", fake_layout)
    code = tmp_path / "code"
    seed(code, with_common=False)
    jobs = mod.build_scaffold_jobs(code, "s", "g", "new")
    assert jobs[0].src == code / "src/game_simple"
