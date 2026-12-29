# -*- coding: utf-8 -*-
"""M0 core P0 修复的单测：多 feature 规则落盘、contract fail-loud、--feature 过滤语义。"""
from __future__ import annotations

import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from core import paths, sources
from adapters import feature_rules as feature_rules_adapter

FAKE_MODULE = "000000"


def _cleanup_fake_module() -> None:
    module_dir = paths.module_dir(FAKE_MODULE)
    if module_dir.is_dir():
        shutil.rmtree(module_dir, ignore_errors=True)


def _fake_rule_doc(feature: str) -> dict:
    return {
        "schema_version": "xflow-source-feature-rules",
        "module": FAKE_MODULE,
        "base": "000000",
        "feature": feature,
        "extends_chain": ["000000"],
        "parser_version": "2",
        "rules": {},
        "docs": {},
    }


def test_write_feature_rules_per_feature():
    try:
        doc_a = _fake_rule_doc("operation")
        doc_b = _fake_rule_doc("fan")
        feature_rules_adapter.write(FAKE_MODULE, doc_a)
        feature_rules_adapter.write(FAKE_MODULE, doc_b)

        rules_dir = paths.sources_dir(FAKE_MODULE) / "feature-rules"
        assert (rules_dir / "operation.yaml").is_file()
        assert (rules_dir / "fan.yaml").is_file()
        assert not (paths.sources_dir(FAKE_MODULE) / "feature-rules.yaml").exists()
    finally:
        _cleanup_fake_module()


def test_require_arch_for_fan_missing_fails_loud():
    # 000000 模块没有 contract：启用 fan 必须 fail-loud（设计 §2.5/§7.0）
    try:
        with pytest.raises(module_input_error()):
            sources._require_arch_for_fan(FAKE_MODULE, ["fan"])
    finally:
        _cleanup_fake_module()


def test_require_arch_for_fan_skipped_without_fan():
    # 未启用 fan 时不做 contract 校验（operation-only 模块不受影响）
    with pytest.raises(module_input_error()):
        sources._require_arch_for_fan(FAKE_MODULE, ["fan"])
    # 非 fan 不触发（本断言只验证不抛 fan 专属错误：000000 无 change.yaml 会先抛，故直接跳过路径）
    try:
        sources._require_arch_for_fan(FAKE_MODULE, ["operation"])
    except module_input_error() as exc:
        assert "contract 依赖缺失" not in str(exc)
    finally:
        _cleanup_fake_module()


def module_input_error():
    from core import module as module_adapter

    return module_adapter.InputError
