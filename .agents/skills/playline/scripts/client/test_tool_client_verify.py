#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""client-verify runner 回归：轮次封顶、路径派工、next_actions 归一、状态文件。"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

PATH = Path(__file__).resolve().with_name("tool-client-verify.py")
spec = importlib.util.spec_from_file_location("tool_client_verify", PATH)
V = importlib.util.module_from_spec(spec)
spec.loader.exec_module(V)

DISPATCH = {
    "default": "5-code-client-interaction-skill",
    "by_code_prefix": {
        "stage_": "0-blueprint-client-stage-skill",
        "schema_": "7-blueprint-client-check-skill",
        "runtime_acceptance_": "7-code-client-check-fix-skill",
    },
    "by_path": [
        {"match": "**/script/config/**", "skill": "2-code-client-define-skill"},
        {"match": "**/script/data/**", "skill": "3-code-client-game-data-skill"},
        {"match": "**/script/protocol/gameCmd/**", "skill": "land-source-client-cmd-skill"},
        {"match": "**/script/protocol/**", "skill": "1-code-client-protocol-skill"},
        {"match": "**/script/control/**", "skill": "land-source-client-cmd-skill"},
        {"match": "**/script/layer/**", "skill": "5-code-client-interaction-skill"},
    ],
}


class FakeRunner(V.Runner):
    def __init__(self, module_dir: Path, symbol_map: dict | None = None):
        self.mod = module_dir
        self.rt4 = module_dir / "land-source/runtime"
        self.rt3 = module_dir / "blueprint/runtime"
        self._loaded = {}
        self._symbol_files = symbol_map or {}

    def _dispatch(self):
        return DISPATCH

    def symbol_files(self):
        return self._symbol_files


def test_path_matches_directory_slice():
    assert V._path_matches("/a/b/script/config/Foo.ts", "**/script/config/**")
    assert V._path_matches("script/layer/XView.ts", "**/script/layer/**")
    assert not V._path_matches("/a/b/script/config/Foo.ts", "**/script/data/**")
    assert not V._path_matches("", "**/script/config/**")
    assert not V._path_matches("/a/b/x.ts", "")


def test_owner_for_prefers_code_prefix(tmp_path):
    runner = FakeRunner(tmp_path)
    assert runner.owner_for("stage_atom_missing", "") == "0-blueprint-client-stage-skill"
    assert runner.owner_for("schema_bad_version", "") == "7-blueprint-client-check-skill"
    assert runner.owner_for("runtime_acceptance_stale", "") == "7-code-client-check-fix-skill"


def test_owner_for_falls_back_to_path_then_default(tmp_path):
    runner = FakeRunner(tmp_path)
    assert runner.owner_for("DUP_01", "/r/assets/1/script/config/A.ts") == "2-code-client-define-skill"
    assert runner.owner_for("DUP_01", "/r/assets/1/script/data/A.ts") == "3-code-client-game-data-skill"
    assert runner.owner_for("DUP_01", "/r/assets/1/script/protocol/gameCmd/ACmd.ts") == "land-source-client-cmd-skill"
    assert runner.owner_for("DUP_01", "/r/assets/1/script/protocol/x_protocol.ts") == "1-code-client-protocol-skill"
    assert runner.owner_for("DUP_01", "") == "5-code-client-interaction-skill"


def test_collect_items_fills_file_from_symbol_map(tmp_path):
    runner = FakeRunner(tmp_path, {"Foo.onBar": "script/layer/Foo.ts"})
    report = tmp_path / "client_assertion_check.json"
    report.write_text(json.dumps({
        "findings": [
            {"id": "a", "kind": "event_listen", "target": "Foo.onBar", "blocking": True},
            {"id": "b", "kind": "hint", "target": "Foo.onBar", "blocking": False},
        ]
    }), encoding="utf-8")
    items = runner.collect_items([report])
    assert len(items) == 1
    assert items[0]["file"] == "script/layer/Foo.ts"
    assert items[0]["skill"] == "5-code-client-interaction-skill"


def test_collect_items_uses_detail_path_and_skips_markdown(tmp_path):
    runner = FakeRunner(tmp_path)
    report = tmp_path / "client_ownership_check.json"
    report.write_text(json.dumps({
        "violations": [{"kind": "base_mahjong_change_undeclared",
                        "detail": "base_mahjong/config/BaseMahDefine.ts"}]
    }), encoding="utf-8")
    md = tmp_path / "client_ownership_check.md"
    md.write_text("# not json", encoding="utf-8")
    items = runner.collect_items([report, md])
    assert len(items) == 1
    assert items[0]["file"].endswith(".ts")
    assert items[0]["skill"] == "5-code-client-interaction-skill"


def test_next_round_advances_and_caps():
    state = {"stage": "code", "round": 0}
    assert V.next_round(state, 3, False, False) == (1, "")
    assert state["round"] == 1
    assert V.next_round(state, 3, False, False) == (2, "")
    state["round"] = 3
    round_no, error = V.next_round(state, 3, False, False)
    assert round_no == 4
    assert "ROUND_LIMIT" in error
    assert state["round"] == 3  # 超限不落盘，等 --reset


def test_next_round_reset_and_dry_run():
    state = {"stage": "code", "round": 5}
    assert V.next_round(state, 3, True, False) == (1, "")
    assert state["round"] == 1
    state["round"] = 3
    assert V.next_round(state, 3, False, True) == (4, "")
    assert state["round"] == 3  # dry-run 不动状态


def test_settle_round_clears_after_clean():
    state = {"round": 3}
    V.settle_round(state, 3, True)
    assert state["round"] == 0
    assert V.next_round(state, 3, False, False) == (1, "")

    state["round"] = 2
    V.settle_round(state, 2, False)
    assert state["round"] == 2


def test_state_file_roundtrip_and_stage_switch(tmp_path):
    runner = FakeRunner(tmp_path)
    state = runner.load_state("code", 3)
    assert state["stage"] == "code" and state["round"] == 0
    state["round"] = 2
    runner.save_state(state)
    assert runner.load_state("code", 3)["round"] == 2
    # 换 stage 视为新流程
    assert runner.load_state("design", 3)["round"] == 0


@pytest.mark.parametrize("stage,expected", [("code", "client_verify_state.json"),
                                           ("design", "client_verify_state.json")])
def test_state_path_uses_stage_dir(tmp_path, stage, expected):
    runner = FakeRunner(tmp_path)
    runner.stage = stage
    path = runner.state_path()
    assert path.name == expected
    assert (path.parent == (tmp_path / "land-source/runtime" if stage == "code"
                            else tmp_path / "blueprint/runtime"))


def test_gate_module_name_prefers_change_yaml_game_id():
    """归档目录名（42332_2026-...）不能直接当 --module 用。"""
    assert V.gate_module_name({"game_id": "42332"}, Path("/x/42332_v3_20261119")) == "42332"
    assert V.gate_module_name({}, Path("/x/42332_v3")) == "42332_v3"
    assert V.gate_module_name({"game_id": "  "}, Path("/x/42332_v3")) == "42332_v3"


def test_partial_run_is_marked_in_report(tmp_path):
    mod = tmp_path / "42332"
    mod.mkdir()
    (mod / "change.yaml").write_text("game_info:\n  game_id: '42332'\n", encoding="utf-8")
    rc = V.main(["--module-dir", str(mod), "--stage", "code", "--dry-run", "--step", "import"])
    assert rc in (0, 1)
    payload = json.loads((mod / "land-source/runtime/client_verify_code.json").read_text(encoding="utf-8"))
    assert payload["partial"] is True
    assert payload["steps_run"] == ["import"]
    assert len(payload["steps_planned"]) > 1
    # dry-run 不跑收口闸门
    assert payload["phase_gate"]["status"] == "skipped"


def test_design_verify_writes_evidence_before_final_gate(tmp_path, monkeypatch):
    mod = tmp_path / "test-module"
    mod.mkdir()
    start = mod / "runtime/stage_runs/blueprint.client.start.json"
    start.parent.mkdir(parents=True)
    start.write_text(json.dumps({"run_id": "r", "lane": "client", "started_at": 1}), encoding="utf-8")

    class VerifyRunner(FakeRunner):
        def __init__(self, module_dir):
            super().__init__(module_dir)
            self.ident = {"game_id": mod.name}

        def steps_design(self):
            return [{"title": name, "path": "", "argv": [], "report": ""}
                    for name in ("design-check", "runtime-acceptance-design")]

        def _run(self, title, path, argv, report):
            return {"step": title, "exit": 0, "status": "pass", "seconds": 0}

        def collect_items(self, reports):
            return []

    calls = []
    def fake_gate(runner, stage, set_phase, skip, reuse):
        calls.append(set_phase)
        if set_phase:
            report = json.loads((mod / "blueprint/runtime/client_verify_design.json").read_text(encoding="utf-8"))
            assert report["run_id"] == "r"
            assert report["clean"] and report["snapshot"]["inputs"]["hash"]
        return {"step": "phase-gate", "status": "pass", "exit": 0}

    monkeypatch.setattr(V, "Runner", VerifyRunner)
    monkeypatch.setattr(V, "phase_gate", fake_gate)
    monkeypatch.setattr(V, "mark_client_design", lambda _module_dir: 0)
    assert V.main(["--module-dir", str(mod), "--stage", "design"]) == 0
    assert calls == [False, True]
