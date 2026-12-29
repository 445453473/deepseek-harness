# -*- coding: utf-8 -*-
"""so-prep：复用 land-source SO / 缺则编译一次。"""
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

from core import artifacts, paths
from core.pipeline import so_prep


def _write_minimal_cmake(path: Path) -> None:
    path.write_text(
        "\n".join([
            "set(UNIFIED_SHARED_SRC_DIR ${CMAKE_CURRENT_SOURCE_DIR}/src)",
            "set(UNIFIED_WHMJ_DIR ${UNIFIED_SHARED_SRC_DIR}/game_whmj)",
            "set(UNIFIED_WHMJ_COMMON_GAME_DIR ${UNIFIED_WHMJ_DIR}/common_game)",
            "",
            "file(GLOB_RECURSE UNIFIED_WHMJ_COMMON_GAME_SOURCES",
            '    "${UNIFIED_WHMJ_COMMON_GAME_DIR}/*.cpp"',
            ")",
            "",
            "# AI 模型核心（系列无关）",
            "file(GLOB_RECURSE UNIFIED_AI_MODEL_SOURCES",
            '    "${UNIFIED_AI_MODEL_DIR}/*.cpp"',
            ")",
            "",
            "function(add_game_targets game_name game_logic_dir game_ids)",
            '    if(series_name STREQUAL "game_scmj")',
            "        set(x 1)",
            '    elseif(series_name STREQUAL "game_whmj")',
            "        set(series_common_sources   ${UNIFIED_WHMJ_COMMON_GAME_SOURCES})",
            '        set(series_common_game_dir  "${UNIFIED_WHMJ_COMMON_GAME_DIR}")',
            '        set(series_root_dir         "${UNIFIED_WHMJ_DIR}")',
            '        set(series_gan_yu_dir       "")',
            "    else()",
            "        set(x 0)",
            "    endif()",
            "endfunction()",
            "",
            "# 注册存在的系列目录（game_simple / game_scmj / game_gzmj / game_hzmj / game_whmj）",
            "set(ALL_SERIES_DIRS \"\")",
            'foreach(series_candidate IN ITEMS "${UNIFIED_SIMPLE_DIR}" "${UNIFIED_GAMES_DIR}" '
            '"${UNIFIED_GZMJ_DIR}" "${UNIFIED_HZMJ_DIR}" "${UNIFIED_WHMJ_DIR}")',
            "endforeach()",
            "",
        ]) + "\n",
        encoding="utf-8",
    )


def _setup_identity(tmp_path, monkeypatch, module="99055", series="demo"):
    monkeypatch.setattr(paths, "XTEMP", tmp_path)
    monkeypatch.setattr(paths, "ROOT", tmp_path)
    monkeypatch.setattr(paths, "XFLOW", tmp_path)
    monkeypatch.setattr(paths, "PROFILES", tmp_path / "profiles")
    monkeypatch.setattr(paths, "CHANGE", tmp_path / "run" / "change.yaml")
    monkeypatch.setattr(so_prep, "DOCKER_BUILD", tmp_path / "tool-ci-run-docker-build.py")
    so_prep.DOCKER_BUILD.write_text("# stub\n", encoding="utf-8")

    code_root = tmp_path / "mahjong_server"
    (code_root / "src" / "ai_model" / "scenario").mkdir(parents=True)
    _write_minimal_cmake(code_root / "CMakeLists.txt")
    series_dir = "game_%s" % series if not series.startswith("game_") else series
    (code_root / "src" / series_dir).mkdir(parents=True)
    paths.CHANGE.parent.mkdir(parents=True, exist_ok=True)
    artifacts.write_yaml(paths.CHANGE, {
        "project_profile": "game-mahjong",
        "game_info": {"game_id": module, "logic_series": series, "logic_game": series},
        "project_info": {"server_code_root": str(code_root)},
    })
    return code_root


def test_series_dirname():
    assert so_prep.series_dirname("ynmjong") == "game_ynmjong"
    assert so_prep.series_dirname("game_ynmjong") == "game_ynmjong"
    with pytest.raises(so_prep.SoPrepError):
        so_prep.series_dirname("")


def test_resolve_identity_uses_global_change(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "XTEMP", tmp_path)
    monkeypatch.setattr(paths, "ROOT", tmp_path)
    monkeypatch.setattr(paths, "XFLOW", tmp_path)
    monkeypatch.setattr(paths, "PROFILES", tmp_path / "profiles")
    monkeypatch.setattr(paths, "CHANGE", tmp_path / "run" / "change.yaml")
    paths.CHANGE.parent.mkdir(parents=True)
    (tmp_path / "cr").mkdir()
    artifacts.write_yaml(paths.CHANGE, {
        "project_profile": "game-mahjong",
        "game_info": {"game_id": "99999", "logic_series": "ynmjong", "logic_game": "other"},
        "project_info": {"server_code_root": str(tmp_path / "cr")},
    })
    mod = paths.module_dir("99999")
    mod.mkdir(parents=True)
    artifacts.write_yaml(mod / "change.yaml", {
        "project_profile": "game-mahjong",
        "game_info": {"game_id": "99999", "logic_series": "hzmj", "logic_game": "wrong"},
        "project_info": {"server_code_root": str(tmp_path / "cr")},
    })
    ident = so_prep.resolve_identity("99999")
    assert ident["game_id"] == "99999"
    assert ident["series"] == "ynmjong"
    assert ident["logic_dir"] == "cr"
    with pytest.raises(so_prep.SoPrepError, match="不一致"):
        so_prep.resolve_identity("42332")


def test_ensure_series_requires_code_root(tmp_path):
    code_root = tmp_path / "code_root"
    (code_root / "src" / "ai_model" / "scenario").mkdir(parents=True)
    series = "game_ynmjong"
    with pytest.raises(so_prep.SoPrepError, match="缺系列目录"):
        so_prep.ensure_series_in_code_root(code_root=code_root, series_dir=series)
    dest = code_root / "src" / series
    dest.mkdir(parents=True)
    out = so_prep.ensure_series_in_code_root(code_root=code_root, series_dir=series)
    assert out["action"] == "present"


def test_ensure_ai_model_required(tmp_path):
    code_root = tmp_path / "cr"
    code_root.mkdir()
    with pytest.raises(so_prep.SoPrepError, match="ai_model"):
        so_prep.ensure_ai_model(code_root)
    (code_root / "src" / "ai_model").mkdir(parents=True)
    with pytest.raises(so_prep.SoPrepError, match="scenario"):
        so_prep.ensure_ai_model(code_root)
    (code_root / "src" / "ai_model" / "scenario").mkdir()
    assert so_prep.ensure_ai_model(code_root).is_dir()


def test_ensure_cmake_series_patches_and_idempotent(tmp_path):
    code_root = tmp_path / "cr"
    code_root.mkdir()
    cmake = code_root / "CMakeLists.txt"
    _write_minimal_cmake(cmake)
    out = so_prep.ensure_cmake_series(code_root, "game_ynmjong")
    assert out["patched"] is True
    out2 = so_prep.ensure_cmake_series(code_root, "game_ynmjong")
    assert out2["patched"] is False


def test_prepare_reuses_existing_out_so(tmp_path, monkeypatch):
    module = "99055"
    _setup_identity(tmp_path, monkeypatch, module=module)
    out_dir = so_prep.out_so_dir(module, "mahjong_server")
    out_dir.mkdir(parents=True)
    so = out_dir / "lib99055-debug-Logic.1.0.0.so"
    so.write_bytes(b"so-body")
    # 基线残留不得冒充
    (out_dir / "lib42332-debug-Logic.3.7.0.3.so").write_bytes(b"baseline")

    called = []

    def boom(*a, **k):
        called.append(1)
        raise AssertionError("不应编译")

    monkeypatch.setattr(so_prep, "compile_via_4code", boom)
    out = so_prep.prepare(module, game_id=module, publish=False)
    assert called == []
    assert out["compiled"] is False
    assert out["compile_via"] == "reuse-4code-so"
    assert out["context_stage"] == "land-source"
    assert Path(paths.ROOT / out["so_path"]).read_bytes() == b"so-body"
    assert paths.authority_debug_so(module, module) is not None


def test_prepare_compiles_when_missing_then_copies(tmp_path, monkeypatch):
    module = "99055"
    _setup_identity(tmp_path, monkeypatch, module=module)

    def fake_compile(mod, game_id, *, up=False, round=1):
        out_dir = so_prep.out_so_dir(mod, "mahjong_server")
        out_dir.mkdir(parents=True)
        so = out_dir / ("lib%s-debug-Logic.1.0.0.so" % game_id)
        so.write_bytes(b"compiled")
        stamp = so_prep.so_export_stamp(mod)
        stamp.parent.mkdir(parents=True, exist_ok=True)
        artifacts.write_json(stamp, {
            "game_id": game_id,
            "path": str(so),
            "sha256": so_prep._sha256_file(so),
        })

    monkeypatch.setattr(so_prep, "compile_via_4code", fake_compile)
    out = so_prep.prepare(module, game_id=module, publish=False)
    assert out["compiled"] is True
    assert out["compile_via"] == "land-source/tool-ci-run-docker-build"
    assert out["context_stage"] == "land-source"
    assert (paths.ROOT / out["so_path"]).read_bytes() == b"compiled"


def test_prepare_reuse_cache_requires_existing_so(tmp_path, monkeypatch):
    module = "99055"
    _setup_identity(tmp_path, monkeypatch, module=module)
    with pytest.raises(so_prep.SoPrepError, match="无本 game_id"):
        so_prep.prepare(module, game_id=module, reuse_cache=True)


def test_prepare_rebuild_forces_compile_and_clears_stale_1so(tmp_path, monkeypatch):
    module = "99055"
    _setup_identity(tmp_path, monkeypatch, module=module)
    out_dir = so_prep.out_so_dir(module, "mahjong_server")
    out_dir.mkdir(parents=True)
    old_out = out_dir / "lib99055-debug-Logic.1.0.0.so"
    old_out.write_bytes(b"stale-out")
    so1 = paths.so_dir(module)
    so1.mkdir(parents=True)
    stale_a = so1 / "lib99055-debug-Logic.1.0.0.so"
    stale_b = so1 / "lib99055-debug-Logic.9.9.9.so"
    stale_a.write_bytes(b"old-a")
    stale_b.write_bytes(b"old-b")

    calls = []

    def fake_compile(mod, game_id, *, up=False, round=1):
        calls.append({"mod": mod, "game_id": game_id, "up": up})
        so = out_dir / ("lib%s-debug-Logic.2.0.0.so" % game_id)
        so.write_bytes(b"rebuilt")
        stamp = so_prep.so_export_stamp(mod)
        stamp.parent.mkdir(parents=True, exist_ok=True)
        artifacts.write_json(stamp, {
            "game_id": game_id,
            "path": str(so),
            "sha256": so_prep._sha256_file(so),
        })

    monkeypatch.setattr(so_prep, "compile_via_4code", fake_compile)
    with pytest.raises(so_prep.SoPrepError, match="--rebuild"):
        so_prep.prepare(module, game_id=module, rebuild=True, reuse_cache=True)
    out = so_prep.prepare(module, game_id=module, rebuild=True, publish=False)
    assert calls and out["compiled"] is True and out["rebuild"] is True
    dest = paths.ROOT / out["so_path"]
    assert dest.read_bytes() == b"rebuilt"
    assert dest.name == "lib99055-debug-Logic.2.0.0.so"
    assert not stale_a.exists() and not stale_b.exists()
    assert paths.authority_debug_so(module, module) == dest


def test_prepare_rejects_missing_series(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "XTEMP", tmp_path)
    monkeypatch.setattr(paths, "ROOT", tmp_path)
    monkeypatch.setattr(paths, "XFLOW", tmp_path)
    monkeypatch.setattr(paths, "PROFILES", tmp_path / "profiles")
    monkeypatch.setattr(paths, "CHANGE", tmp_path / "run" / "change.yaml")
    monkeypatch.setattr(so_prep, "DOCKER_BUILD", tmp_path / "tool-ci-run-docker-build.py")
    so_prep.DOCKER_BUILD.write_text("# stub\n", encoding="utf-8")
    module = "99055"
    code_root = tmp_path / "mahjong_server"
    (code_root / "src" / "ai_model" / "scenario").mkdir(parents=True)
    _write_minimal_cmake(code_root / "CMakeLists.txt")
    paths.CHANGE.parent.mkdir(parents=True, exist_ok=True)
    artifacts.write_yaml(paths.CHANGE, {
        "project_profile": "game-mahjong",
        "game_info": {"game_id": module, "logic_series": "demo", "logic_game": "demo"},
        "project_info": {"server_code_root": str(code_root)},
    })
    with pytest.raises(so_prep.SoPrepError, match="缺系列目录"):
        so_prep.prepare(module, game_id=module, publish=False)


def test_ensure_cmake_series_inserts_after_last_series_not_only_whmj(tmp_path):
    code_root = tmp_path / "cr"
    code_root.mkdir()
    cmake = code_root / "CMakeLists.txt"
    _write_minimal_cmake(cmake)
    text = cmake.read_text(encoding="utf-8").replace("WHMJ", "PHZ").replace("game_whmj", "game_phz")
    cmake.write_text(text, encoding="utf-8")
    out = so_prep.ensure_cmake_series(code_root, "game_newseries")
    assert out["patched"] is True
    patched = cmake.read_text(encoding="utf-8")
    assert "UNIFIED_NEWSERIES_DIR" in patched
    assert 'series_name STREQUAL "game_newseries"' in patched


def test_resolve_identity_stops_without_profile(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "CHANGE", tmp_path / "change.yaml")
    monkeypatch.setattr(paths, "XTEMP", tmp_path)
    artifacts.write_yaml(paths.CHANGE, {
        "game_info": {"game_id": "1", "logic_series": "s", "logic_game": "g"},
        "project_info": {"server_code_root": str(tmp_path)},
    })
    with pytest.raises(so_prep.SoPrepError, match="project_profile"):
        so_prep.resolve_identity("1")


def test_prepare_publish_defaults_off():
    import inspect
    assert inspect.signature(so_prep.prepare).parameters["publish"].default is False
