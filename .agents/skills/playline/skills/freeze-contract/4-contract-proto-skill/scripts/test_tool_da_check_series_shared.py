# -*- coding: utf-8 -*-
"""契约测试：系列共享保留闸门在 --strict 下不得跳过。"""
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

import importlib.util
import sys
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-da-check-series-shared.py")


def load_mod():
    spec = importlib.util.spec_from_file_location("series_shared", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def build(tmp_path: Path) -> Path:
    (tmp_path / "run").mkdir(parents=True, exist_ok=True)
    (tmp_path / "run" / "change.yaml").write_text(
        'project_info:\n  game_info:\n    logic_series: "hzmj"\n    logic_game: "xiaoshanmj"\n',
        encoding="utf-8",
    )
    arch = tmp_path / "42332" / "contract"
    (arch / "runtime").mkdir(parents=True, exist_ok=True)
    return arch


def run(mod, monkeypatch, arch: Path, *extra: str) -> int:
    monkeypatch.setattr(mod, "repo_root", lambda: arch.parents[1])
    argv = ["tool", "--module-dir", str(arch), *extra]
    monkeypatch.setattr(sys, "argv", argv)
    return mod.main()


def test_strict_without_ref_fails(tmp_path, monkeypatch):
    mod = load_mod()
    arch = build(tmp_path)
    rc = run(mod, monkeypatch, arch, "--strict")
    assert rc == 1
    report = (arch / "runtime" / "series_shared_check.md").read_text(encoding="utf-8")
    assert "失败" in report


def test_skip_without_strict(tmp_path, monkeypatch):
    mod = load_mod()
    arch = build(tmp_path)
    rc = run(mod, monkeypatch, arch)
    assert rc == 0
    report = (arch / "runtime" / "series_shared_check.md").read_text(encoding="utf-8")
    assert "跳过" in report
