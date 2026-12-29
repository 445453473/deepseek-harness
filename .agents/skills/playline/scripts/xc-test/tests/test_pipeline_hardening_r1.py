# -*- coding: utf-8 -*-
"""SO 路径别名、arm64 默认 platform。"""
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

import os
from pathlib import Path
from unittest import mock

import pytest

from adapters import assets
from execution import autogp


def test_resolve_so_accepts_run_alias(tmp_path, monkeypatch):
    # 构造仓库根下 run 布局不可行时，直接测 resolve 逻辑：run/ 回退
    so = tmp_path / "run" / "99999" / "lib99999-debug-Logic.1.0.0.so"
    so.parent.mkdir(parents=True)
    so.write_bytes(b"x")
    monkeypatch.setattr(assets.paths, "ROOT", tmp_path)
    doc = assets.resolve_so("99999", "99999", explicit="run/99999/lib99999-debug-Logic.1.0.0.so")
    assert doc["status"] == "ok"
    assert Path(doc["path"]).name == so.name


def test_default_platform_arm64(monkeypatch, capsys):
    monkeypatch.delenv("XC_TEST_AUTOGP_PLATFORM", raising=False)
    monkeypatch.delenv("XC_TEST_VERBOSE", raising=False)
    monkeypatch.setattr(autogp.py_platform, "machine", lambda: "arm64")
    assert autogp._default_platform(None) == "linux/amd64"
    assert capsys.readouterr().out == "", "默认值合理时不告警"
    monkeypatch.setenv("XC_TEST_VERBOSE", "1")
    assert autogp._default_platform(None) == "linux/amd64"
    assert "XC_TEST_AUTOGP_PLATFORM" in capsys.readouterr().out


def test_default_platform_env_wins(monkeypatch):
    monkeypatch.setenv("XC_TEST_AUTOGP_PLATFORM", "linux/arm64")
    monkeypatch.setattr(autogp.py_platform, "machine", lambda: "arm64")
    assert autogp._default_platform(None) == "linux/arm64"


def test_autogp_rerun_drops_stale_raw_and_input(tmp_path, monkeypatch):
    import json
    import subprocess
    from execution.backend import EncodedInput
    run_dir = tmp_path / "run"
    stale = run_dir / "raw" / "C-01"
    stale.mkdir(parents=True)
    (stale / "settlement.json").write_text("{}")
    (run_dir / "input").mkdir()
    (run_dir / "input" / "OLD.json").write_text("{}")

    def fake_run(argv, **kw):
        assert not (run_dir / "input" / "OLD.json").exists()
        (run_dir / "raw" / "C-01").mkdir(parents=True, exist_ok=True)
        (run_dir / "raw" / "C-01" / "failure.json").write_text(json.dumps({"error": "no settlement"}))
        return subprocess.CompletedProcess(argv, 1, "", "")

    backend = autogp.AutogpBackend(image="x", platform="linux/amd64")
    monkeypatch.setattr(backend, "docker_available", lambda: True)
    monkeypatch.setattr(autogp.subprocess, "run", fake_run)
    out = backend.run(EncodedInput(feature="operation", players=4, fixtures=[{"id": "C-01"}]),
                      {"run_dir": run_dir, "so_path": str(tmp_path / "x.so"), "proto_path": str(tmp_path / "p")})
    assert out[0].status == "rejected", "旧 settlement.json 不得盖过本次 failure.json"
