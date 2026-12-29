#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""runtime acceptance 回归：P0 交集、static summary、record/enforce、stale。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import client_runtime_acceptance_lib as R


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def fixture(tmp_path: Path) -> Path:
    mod = tmp_path / "42332"
    write(mod / "change.yaml", "game_info:\n  game_id: '42332'\n  client_res_id: '42320'\n  game_name: 'test'\n  game_key: 'test'\n  play_key: 'Test'\n")
    write(mod / "blueprint/runtime/client_change_set.yaml", """
version: 4
module: '42332'
changes:
  - atom: AT-ST-001-001
    change_id: chg-1
    code_assertion_ids: [CA-1]
  - atom: AT-ST-001-002
    change_id: chg-2
    code_assertion_ids: [CA-2]
  - atom: AT-ST-001-003
    change_id: chg-3
    code_assertion_ids: [CA-3]
""")
    write(mod / "blueprint/runtime/client_assertions.yaml", """
version: 2
assertions:
  - id: CA-1
    kind: symbol_exists
    target: A.b
  - id: CA-2
    kind: symbol_exists
    target: A.c
  - id: CA-3
    kind: symbol_exists
    target: A.d
""")
    write(mod / "land-source/runtime/client_assertion_check.json", json.dumps({"findings": []}))
    write(mod / "blueprint/runtime/client_runtime_acceptance.yaml", """
version: 1
module: '42332'
source: {}
policy: {mode: record, required_priority: [P0], allow_static_only: true}
scenes: [{id: SC-001, scene: loading-quick}]
items:
  - id: RA-AT-ST-001-001
    atom: AT-ST-001-001
    priority: P0
    assertion_ids: [CA-1]
    scene: SC-001
    static_status: NOT_CHECKED
    runtime_status: NOT_RUN
  - id: RA-AT-ST-001-002
    atom: AT-ST-001-002
    priority: P0
    assertion_ids: [CA-2]
    scene: SC-001
    static_status: NOT_CHECKED
    runtime_status: NOT_RUN
""")
    return mod


def test_p0_intersection(tmp_path):
    mod = fixture(tmp_path)
    atoms, refs = R.p0_atoms(mod)
    assert atoms == []
    assert refs == []


def test_static_summary_record_and_enforce(tmp_path):
    mod = fixture(tmp_path)
    data, gaps = R.summarize(mod, phase="code", mode="record")
    assert gaps == []
    assert data["summary"]["static_pass"] == 0
    assert data["summary"]["status"] == "record"
    assert data["summary"]["not_run"] == 2
    _data, gaps = R.summarize(mod, phase="verify", mode="enforce")
    assert any(g["kind"] == "runtime_acceptance_p0_not_run" for g in gaps)


def test_record_runtime_pass(tmp_path):
    mod = fixture(tmp_path)
    R.record(mod, "RA-AT-ST-001-001", "RUNTIME_PASS", ["note.md"], "observed")
    R.record(mod, "RA-AT-ST-001-002", "RUNTIME_PASS", ["note.md"], "observed")
    data, gaps = R.summarize(mod, phase="verify", mode="enforce")
    assert gaps == []
    assert data["summary"]["runtime_pass"] == 2
    assert data["summary"]["p0_coverage"] == 1.0


def test_stale_after_change_set(tmp_path):
    mod = fixture(tmp_path)
    write(mod / "blueprint/runtime/client_runtime_acceptance.yaml", """
version: 1
module: '42332'
source: {change_set_sha256: deadbeef}
items:
  - id: RA-AT-ST-001-001
    atom: AT-ST-001-001
    priority: P0
    assertion_ids: [CA-1]
    scene: SC-001
  - id: RA-AT-ST-001-002
    atom: AT-ST-001-002
    priority: P0
    assertion_ids: [CA-2]
    scene: SC-001
""")
    gaps = R.validate(mod, phase="design")
    assert any(g["kind"] == "runtime_acceptance_stale" for g in gaps)
