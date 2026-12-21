# -*- coding: utf-8 -*-
"""模块 test-config fail-loud。"""
import pytest

from core import module as module_mod, paths


@pytest.fixture()
def _env(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "XTEMP", tmp_path)
    return tmp_path


def test_module_test_config_missing_fails_loud(_env):
    with pytest.raises(module_mod.InputError) as exc:
        module_mod._module_test_config("nomod")
    assert "module test-config 缺失" in str(exc.value)


def test_module_test_config_legacy_path_fails_loud(_env):
    legacy = paths.module_test_config_legacy("mod1")
    legacy.parent.mkdir(parents=True)
    legacy.write_text("features:\n  operation: true\nplayers: [4]\n", encoding="utf-8")
    with pytest.raises(module_mod.InputError) as exc:
        module_mod._module_test_config("mod1")
    assert "旧落点" in str(exc.value)


def test_module_test_config_present_returns_doc(_env):
    cfg = paths.module_test_config("mod1")
    cfg.parent.mkdir(parents=True)
    cfg.write_text(
        "features:\n  operation: true\nplayers: [4]\ncai_shen_modes: [flip]\n", encoding="utf-8")
    doc = module_mod._module_test_config("mod1")
    assert doc["players"] == [4]
