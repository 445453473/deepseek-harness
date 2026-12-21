#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""profile contract 契约：reference_root 声明且存在通过；声明但缺失报错；未声明跳过。"""

from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-common-check-profile-contract.py")


def _mod():
    spec = importlib.util.spec_from_file_location("profile_contract", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def test_absent_reference_root_is_skipped(tmp_path: Path) -> None:
    assert _mod().reference_root_errors({}, tmp_path, "s", "g") == []


def test_existing_reference_root_passes(tmp_path: Path) -> None:
    (tmp_path / "src" / "game_simple").mkdir(parents=True)
    data = {"reference_root": "{code_root}/src/game_simple", "layout": {}}
    assert _mod().reference_root_errors(data, tmp_path, "s", "g") == []


def test_missing_reference_root_fails(tmp_path: Path) -> None:
    data = {"reference_root": "{code_root}/src/missing", "layout": {}}
    errors = _mod().reference_root_errors(data, tmp_path, "s", "g")
    assert errors and "reference_root" in errors[0]
