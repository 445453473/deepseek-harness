# -*- coding: utf-8 -*-
"""家族通用断言 loader 契约：两族同逻辑、缺配置 fail-closed、无断言须显式声明。"""
import json

import pytest

from server import common_asserts

ASSERT_YAML = """version: 1
asserts:
- id: CA-X
  file: common_game/x.cpp
  pattern: foo\\d
  expect: present
waivers: []
"""

EMPTY_YAML = """version: 1
declared_empty: true
asserts: []
waivers: []
"""


def make_repo(root, profile, yaml_text=None):
    doc = root / "doc"
    doc.mkdir(parents=True)
    (doc / "xc_spce_info.json").write_text(json.dumps({"project_profile": profile}), encoding="utf-8")
    prof = root / "xc/profiles" / profile
    prof.mkdir(parents=True)
    (prof / "profile.yaml").write_text("common:\n  knowledge_root: xc/knowledge\n", encoding="utf-8")
    if yaml_text is not None:
        base = root / "xc/knowledge/frameworks/server" / profile / "base/frame"
        base.mkdir(parents=True)
        (base / "ref-common-asserts.yaml").write_text(yaml_text, encoding="utf-8")
    common_asserts.clear_cache()
    return root


def test_real_mahjong_family_asserts_present():
    cfg = common_asserts.load(profile="game-mahjong")
    ids = {a["id"] for a in cfg["asserts"]}
    assert "CA-FAN-COMBS" in ids
    assert cfg["declared_empty"] is False


def test_real_zipai_family_is_explicit_empty():
    cfg = common_asserts.load(profile="game-zipai")
    assert cfg["declared_empty"] is True
    assert cfg["asserts"] == []


def test_missing_yaml_fails_closed(tmp_path):
    root = make_repo(tmp_path, "game-zipai", None)
    with pytest.raises(common_asserts.CommonAssertConfigError):
        common_asserts.load(root=root)


def test_empty_without_declaration_fails_closed(tmp_path):
    root = make_repo(tmp_path, "game-zipai", "version: 1\nasserts: []\n")
    with pytest.raises(common_asserts.CommonAssertConfigError):
        common_asserts.load(root=root)


def test_empty_asserts_key_missing_fails_closed(tmp_path):
    root = make_repo(tmp_path, "game-zipai", "version: 1\ndeclared_empty: true\n")
    with pytest.raises(common_asserts.CommonAssertConfigError):
        common_asserts.load(root=root)


def test_declared_empty_with_asserts_is_contradiction(tmp_path):
    root = make_repo(
        tmp_path, "game-zipai",
        "version: 1\ndeclared_empty: true\nasserts:\n- id: X\n  file: f.cpp\n  pattern: a\n")
    with pytest.raises(common_asserts.CommonAssertConfigError):
        common_asserts.load(root=root)


def test_invalid_regex_fails_closed(tmp_path):
    root = make_repo(
        tmp_path, "game-zipai",
        "version: 1\nasserts:\n- id: X\n  file: f.cpp\n  pattern: '['\n")
    with pytest.raises(common_asserts.CommonAssertConfigError):
        common_asserts.load(root=root)


def test_invalid_expect_fails_closed(tmp_path):
    root = make_repo(
        tmp_path, "game-zipai",
        "version: 1\nasserts:\n- id: X\n  file: f.cpp\n  pattern: a\n  expect: maybe\n")
    with pytest.raises(common_asserts.CommonAssertConfigError):
        common_asserts.load(root=root)


def test_missing_profile_fails_closed(tmp_path):
    (tmp_path / "doc").mkdir(parents=True)
    (tmp_path / "doc/xc_spce_info.json").write_text("{}", encoding="utf-8")
    common_asserts.clear_cache()
    with pytest.raises(common_asserts.CommonAssertConfigError):
        common_asserts.load(root=tmp_path)


def test_valid_assert_list_parsed(tmp_path):
    root = make_repo(tmp_path, "game-zipai", ASSERT_YAML)
    cfg = common_asserts.load(root=root)
    assert [a["id"] for a in cfg["asserts"]] == ["CA-X"]
    assert cfg["declared_empty"] is False


def test_explicit_empty_matches_empty_yaml(tmp_path):
    root = make_repo(tmp_path, "game-zipai", EMPTY_YAML)
    cfg = common_asserts.load(root=root)
    assert cfg["declared_empty"] is True
    assert cfg["asserts"] == []
