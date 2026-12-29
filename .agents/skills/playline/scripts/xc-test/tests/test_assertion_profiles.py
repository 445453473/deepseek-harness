# -*- coding: utf-8 -*-
"""断言档枚举单一来源：ids.ASSERTION_PROFILES → feature.yaml 一致（C17）。"""
from pathlib import Path

from core import artifacts
from core.pipeline import ids
from execution import compare

XT = Path(__file__).resolve().parents[1]


def _features():
    for p in sorted((XT / "features").glob("*/feature.yaml")):
        doc = artifacts.read_yaml(p) or {}
        if "allowed_assertion_profiles" in doc:
            yield p.parent.name, doc


def test_feature_profiles_partition_ids_constant():
    seen = []
    for name, doc in _features():
        allowed = list(doc["allowed_assertion_profiles"])
        assert set(allowed) <= set(ids.ASSERTION_PROFILES), name
        assert doc.get("default_assertion_profile") in allowed, name
        seen += allowed
    assert sorted(seen) == sorted(ids.ASSERTION_PROFILES)


def test_window_profiles_come_from_ids():
    assert compare.WINDOW_PROFILES is ids.WINDOW_PROFILES
    assert set(ids.WINDOW_PROFILES) < set(ids.ASSERTION_PROFILES)
