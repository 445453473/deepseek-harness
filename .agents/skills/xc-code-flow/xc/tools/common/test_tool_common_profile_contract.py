#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""profile contract loader/checker 回归。"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import profile_yaml as P

_spec = importlib.util.spec_from_file_location(
    "profile_contract_check", Path(__file__).resolve().parent / "tool-common-check-profile-contract.py")
C = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(C)


def test_expand_mahjong_contract():
    doc = P.expand_contract(profile="game-mahjong")
    assert doc["profile"] == "game-mahjong"
    assert doc["lanes"]["client"] is True
    client = doc["client"]
    assert client["framework"]["classes"]["controller"] == "BaseMahController"
    assert client["framework"]["base_dir"] == "assets/42320/base_mahjong"
    assert client["framework"]["naming"]["controller"] == "HangzhouMahjongController"
    assert client["knowledge"]["default_template_id"] == "10001"


def test_zipai_contract_has_no_client_section():
    doc = P.expand_contract(profile="game-zipai")
    assert doc["lanes"]["client"] is False
    assert "client" not in doc


def test_contract_lane_mismatch_is_error(tmp_path):
    # 直接校验 contract_errors 的 lane 判断，不依赖 zipai 服务端目录。
    root = P.repo_root()
    profile = "game-mahjong"
    raw = {"common": {"lanes": {"server": True, "client": False}}}
    errors, _warns = C.contract_errors(root, profile, raw)
    assert any("lanes.client" in e for e in errors)
