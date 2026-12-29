# -*- coding: utf-8 -*-
"""case-advance：env → so-prep 强制，写 progress。"""
from __future__ import annotations

import pytest

from core import artifacts, paths
from core.pipeline import advance, flow, ladder_list
from core import kb_catalog

M = "99001"


@pytest.fixture()
def module(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "XTEMP", tmp_path)
    src = paths.sources(M)
    artifacts.write_yaml(src / "ladder.yaml", ladder_list.build_ladder())
    artifacts.write_yaml(src / "taxonomy.yaml", ladder_list.taxonomy_doc())
    artifacts.write_yaml(src / "module.yaml", {
        "module": M, "base": "42320", "target_game": "99999",
        "players": [4], "features": ["operation"],
    })
    artifacts.write_json(src / "kb-catalog.json", {"cases": kb_catalog.case_rows()})
    artifacts.write_yaml(src / "spec.yaml", {"requirements": []})
    return M


def test_advance_requires_env_first(module):
    with pytest.raises(flow.FlowError, match="环境验收"):
        advance.advance(module, mode="advance")


def _write_so(module):
    so = paths.so_dir(module) / "lib99999-debug-Logic.1.0.0.so"
    so.parent.mkdir(parents=True, exist_ok=True)
    so.write_bytes(b"fake")


def _write_env_pass(module, *, replay_ready="pass"):
    artifacts.write_json(paths.env_status(module), {
        "schema_version": "xflow-test-env",
        "status": "pass",
        "replay_ready": replay_ready,
        "so_action": "skip",
        "items": [{"id": "logic-host", "status": "pass", "note": "实检"}],
    })
    artifacts.write_text(paths.env_dir(module) / "report.md", "# 环境验收\n\n- logic-host：pass\n")


def test_advance_requires_real_env(module):
    _write_so(module)
    with pytest.raises(flow.FlowError, match="环境验收"):
        advance.advance(module, mode="advance")


def test_advance_rejects_placeholder_env(module):
    _write_so(module)
    artifacts.write_json(paths.env_status(module), {
        "schema_version": "xflow-test-env",
        "status": "pass",
        "items": [{"id": "bootstrap", "status": "pass", "note": "占位：由 1-test-env-skill 实检"}],
    })
    artifacts.write_text(paths.env_dir(module) / "report.md", "# 环境验收\n\n- bootstrap：pass（占位）\n")
    with pytest.raises(flow.FlowError, match="占位"):
        advance.advance(module, mode="advance")


def test_advance_rejects_replay_ready_fail(module):
    _write_so(module)
    artifacts.write_json(paths.env_status(module), {
        "schema_version": "xflow-test-env",
        "status": "pass",
        "replay_ready": "fail",
        "items": [{"id": "logic-host", "status": "pass", "note": "实检"}],
    })
    artifacts.write_text(paths.env_dir(module) / "report.md", "# 环境验收\n")
    with pytest.raises(flow.FlowError, match="回放通道"):
        advance.advance(module, mode="advance")


def test_advance_env_then_so_prep(module):
    _write_so(module)
    _write_env_pass(module)
    out = advance.advance(module, mode="advance")
    assert out["so"]["debug"] is True
    assert out["env"]["status"] == "pass"
    assert out["env"]["report"] == "replay-table/1-env/report.md"
    assert out["progress"]["completed"].index("env") < out["progress"]["completed"].index("so_prep")
    assert out["next"]["id"] == "data"
    assert paths.progress_path(module).is_file()
    assert paths.env_status(module).is_file()


def test_advance_requires_2so_after_env(module):
    _write_env_pass(module)
    with pytest.raises(flow.FlowError, match="2-so"):
        advance.advance(module, mode="advance")
