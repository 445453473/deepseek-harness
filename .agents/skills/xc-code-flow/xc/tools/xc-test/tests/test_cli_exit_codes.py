# -*- coding: utf-8 -*-
"""CLI 退出码契约：0 通过 / 1 未通过 / 2 输入或前置错误，不抛 traceback。"""
import pytest

import cli
from core import paths

MODULE = "mod3"


@pytest.fixture()
def _env(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "XTEMP", tmp_path)
    return tmp_path


def test_missing_module_sources_exits_2(_env, capsys):
    assert cli.main(["sources", "--module", "no-such-module"]) == 2
    assert capsys.readouterr().err.strip()


def test_run_before_ready_exits_2(_env, capsys):
    assert cli.main(["run", "--module", MODULE, "--stage", "OP-NJ-DRAW"]) == 2
    assert "[flow]" in capsys.readouterr().err


def test_record_before_ready_exits_2(_env, tmp_path, capsys):
    results = tmp_path / "r.json"
    results.write_text("[]", encoding="utf-8")
    assert cli.main(["record", "--module", MODULE, "--stage", "OP-NJ-DRAW", "--results", str(results)]) == 2
    assert "[flow]" in capsys.readouterr().err


def test_removed_commands_rejected():
    for old in ("design", "flow", "pipeline", "ladder", "review", "replay", "run-sync", "fix"):
        with pytest.raises(SystemExit):
            cli.main([old, "--module", MODULE])


def test_record_manual_pass_requires_evidence_and_formal_so_sha(_env, tmp_path, capsys, monkeypatch):
    from adapters import assets as assets_adapter
    from core.pipeline import flow
    so = {"status": "ok", "source": "explicit", "path": "x.so", "sha256": "abc", "gate_eligible": True}
    monkeypatch.setattr(assets_adapter, "resolve_so", lambda *a, **k: so)
    ev = tmp_path / "ev.json"
    ev.write_text("{}", encoding="utf-8")
    row = {"case_id": "C1", "players": 4, "result": "pass", "so": "x.so", "formal_so": True, "live_run": True}
    probs = flow.manual_pass_problems(MODULE, [{**row, "so_sha256": "abc"}])
    assert any("evidence" in p for p in probs)
    probs = flow.manual_pass_problems(MODULE, [{**row, "so_sha256": "zzz", "evidence": {"raw_dir": str(ev)}}])
    assert any("so_sha256" in p for p in probs)
    assert flow.manual_pass_problems(MODULE, [{**row, "so_sha256": "abc", "evidence": str(ev)}]) == []
    assert flow.manual_pass_problems(MODULE, [{**row, "result": "fail"}]) == []
    results = tmp_path / "r.json"
    results.write_text('[{"case_id": "C1", "players": 4, "result": "pass", "so": "x.so", "so_sha256": "abc",'
                       ' "formal_so": true, "live_run": true}]', encoding="utf-8")
    assert cli.main(["record", "--module", MODULE, "--stage", "OP-NJ-DRAW", "--results", str(results)]) == 2
    assert "拒收" in capsys.readouterr().err
