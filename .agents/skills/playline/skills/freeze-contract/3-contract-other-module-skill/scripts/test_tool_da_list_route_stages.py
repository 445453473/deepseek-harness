# -*- coding: utf-8 -*-
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location(
    "list_route_stages", HERE / "tool-da-list-route-stages.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def test_stage_names_keeps_only_matching_type():
    routes = {
        "cards": {
            "K-ROOM-01": {"modules": ["config"], "evidence": "ST-002-开局前准备.md《创房》"},
            "K-FAN-01": {"modules": ["fan", "define"], "evidence": "ST-007-吃碰杠胡.md《番》"},
            "R-FLOW-01": {"modules": ["flow"], "evidence": "ST-006-行牌.md《出牌》"},
            "A-SKIP-01": {"modules": [], "evidence": "ST-001-对局开始.md《动画》"},
        }
    }
    assert MODULE.stage_names(routes, "config") == ["ST-002-开局前准备.md"]
    assert MODULE.stage_names(routes, "fan") == ["ST-007-吃碰杠胡.md"]
    assert MODULE.stage_names(routes, "flow") == ["ST-006-行牌.md"]


def test_stage_names_uses_source_manifest_when_evidence_has_no_filename():
    routes = {
        "cards": {
            "K-ROOM-01": {"modules": ["config"], "evidence": "创房：配置项"},
            "R-FLOW-01": {"modules": ["flow"], "evidence": "出牌：流程处理"},
        }
    }
    mapping = {"K-ROOM-01": "ST-002-开局前准备.md", "R-FLOW-01": "ST-006-行牌.md"}
    assert MODULE.stage_names(routes, "config", mapping) == ["ST-002-开局前准备.md"]
    assert MODULE.stage_names(routes, "flow", mapping) == ["ST-006-行牌.md"]


def test_list_stage_paths_does_not_fall_back_when_routes_exist(tmp_path: Path):
    stages = tmp_path / "brief" / "stages"
    stages.mkdir(parents=True)
    (stages / "ST-001-对局开始.md").write_text("a", encoding="utf-8")
    (stages / "ST-002-开局前准备.md").write_text("b", encoding="utf-8")
    runtime = tmp_path / "contract" / "runtime"
    runtime.mkdir(parents=True)
    (runtime / "routes.yaml").write_text(
        "cards:\n  K-ROOM-01:\n    modules: [config]\n    evidence: 创房\n",
        encoding="utf-8",
    )
    (tmp_path / "brief" / "source_manifest.json").write_text(
        json.dumps({"files": [{"path": "ST-002-开局前准备.md", "cards": [{"id": "K-ROOM-01"}]}]}),
        encoding="utf-8",
    )
    paths = MODULE.list_stage_paths(tmp_path, "config")
    assert [p.name for p in paths] == ["ST-002-开局前准备.md"]


def test_list_stage_paths_falls_back_when_routes_missing(tmp_path: Path):
    stages = tmp_path / "brief" / "stages"
    stages.mkdir(parents=True)
    (stages / "ST-001-对局开始.md").write_text("a", encoding="utf-8")
    (stages / "ST-002-开局前准备.md").write_text("b", encoding="utf-8")
    paths = MODULE.list_stage_paths(tmp_path, "config")
    assert [p.name for p in paths] == ["ST-001-对局开始.md", "ST-002-开局前准备.md"]
