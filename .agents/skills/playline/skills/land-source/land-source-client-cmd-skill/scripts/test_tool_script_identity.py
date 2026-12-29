# -*- coding: utf-8 -*-
"""land-source 辅助脚本身份一致性：模块级 change.yaml 优先于全局。"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SCRIPTS = [
    HERE / "tool-cmd-gen.py",
    HERE / "tool-import-check.py",
    HERE.parents[1] / "1-code-client-protocol-skill/scripts/tool-proto-ts.py",
]


def _load(path: Path):
    spec = importlib.util.spec_from_file_location("script_%s" % path.stem.replace("-", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("path", SCRIPTS, ids=lambda p: p.parent.parent.name)
def test_load_spce_info_prefers_module_change(path, tmp_path):
    mod = _load(path)
    module = tmp_path / "99999"
    module.mkdir()
    (module / "change.yaml").write_text(
        "project_profile: test-profile\n"
        "game_info:\n"
        "  game_id: '99999'\n"
        "  client_res_id: '88888'\n"
        "project_info:\n"
        "  client_code_root: '/tmp/demo'\n"
        "  baseline_game_id: '77777'\n",
        encoding="utf-8")
    data = mod._load_spce_info(module)
    assert data["game_info"]["game_id"] == "99999"
    assert data["project_info"]["client_code_root"] == "/tmp/demo"


def test_module_from_scope(tmp_path):
    mod = _load(HERE / "tool-cmd-gen.py")
    module = tmp_path / "42332"
    scope = module / "blueprint/runtime/client_scope.yaml"
    assert mod._module_from_scope(str(scope)) == module.resolve()
    assert mod._module_from_scope("") is None
    assert mod._module_from_scope(str(module / "other.yaml")) is None
