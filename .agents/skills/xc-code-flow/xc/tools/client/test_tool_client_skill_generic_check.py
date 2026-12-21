#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""generic checker v2 回归：动态 deny / profile allow / 示例 / 覆盖。"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
_spec = importlib.util.spec_from_file_location(
    "generic_check", Path(__file__).resolve().parent / "tool-client-skill-generic-check.py")
G = importlib.util.module_from_spec(_spec)
sys.modules["generic_check"] = G
_spec.loader.exec_module(G)


def run(tmp_path, text, *extra):
    skill = tmp_path / "skill"
    skill.mkdir()
    path = skill / "rules.md"
    path.write_text(text, encoding="utf-8")
    out = tmp_path / "out.md"
    jout = tmp_path / "out.json"
    rc = G.main(["--module-dir", str(ROOT / "xtemp/42332"),
                 "--root", str(skill), "--fail-on", "P0",
                 "--out", str(out), "--json-out", str(jout)] + list(extra))
    data = json.loads(jout.read_text(encoding="utf-8")) if jout.is_file() else {}
    return rc, data


def test_dynamic_deny_and_profile_allow(tmp_path):
    rc, data = run(tmp_path, "\n".join([
        "`BaseMahController` 和 `SC_PLAYER_LOCAL_SEAT_MAP3` 是 profile 契约。",
        "`{PlayKey}MahGameState.JOKER` 是占位符。",
        "`XxxGameData` 是合成名。",
        "`HuFanId2String.2401` 是番型 ID。",
        "`_newXsFlow` 是玩法符号。",
        "`创房面板` 是玩法词。",
    ]))
    assert rc == 1
    tokens = {f["token"] for f in data["findings"] if not f["waived"]}
    assert "2401" in tokens
    assert "_newXsFlow" in tokens
    assert "创房面板" in tokens
    assert "BaseMahController" not in tokens
    assert "SC_PLAYER_LOCAL_SEAT_MAP3" not in tokens


def test_generic_ok_waiver(tmp_path):
    rc, data = run(tmp_path, "`创房面板` generic-ok: 历史示例\n")
    assert rc == 0
    assert data["findings"][0]["waived"] is True
    assert data["findings"][0]["waiver_reason"] == "历史示例"


def test_coverage_incomplete(tmp_path):
    rc = G.main(["--module-dir", str(ROOT / "xtemp/42332"),
                 "--root", str(tmp_path / "missing"), "--strict-coverage",
                 "--out", str(tmp_path / "out.md"), "--json-out", str(tmp_path / "out.json")])
    assert rc == 3
    data = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert data["coverage"]["ok"] is False
