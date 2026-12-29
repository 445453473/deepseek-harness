#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Contract Kernel 回归：AST facts 的符号/赋值/事件不变量。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import client_code_model as M

REPO_ROOT = Path(__file__).resolve().parents[2]
REAL_CLIENT = REPO_ROOT / "xcodeDev/game/client"

TS = r'''
export class C {
    field: number;
    onA(): void { this.field = data.value; }
    readOnly(): void { const x = gameData.foo.bar ?? []; }
    onB(): void { gameData.xsFlow.restrictFroms = data.restrict_froms.map((s) => s); }
    build(): void { const obj = { seat: data.seat, sum: data.sum }; gameData.obj = obj; }
    @gf.listen(Evt.A)
    @gf.listen(Evt.B)
    onStacked(): void {}
    @gf.listen(Evt.A)
    @gf.listen(Evt.A)
    onDup(): void {}
}

export const enum E { A, B }
enum Auto { X, Y }
interface I { xsFlow: number; }
const CMap = { [2401]: "a", [2402]: "b" };
'''


@pytest.fixture()
def facts(tmp_path):
    if not (REAL_CLIENT / "node_modules/typescript").is_dir():
        pytest.skip("client typescript 不存在")
    root = tmp_path / "client"
    root.mkdir()
    os.symlink(REAL_CLIENT / "node_modules", root / "node_modules", target_is_directory=True)
    rel = "assets/42320/script/fixture.ts"
    path = root / rel
    path.parent.mkdir(parents=True)
    path.write_text(TS, encoding="utf-8")
    return M.extract_facts(root, [rel], out_path=tmp_path / "facts.json")


def test_const_enum_auto_enum_and_const_members(facts):
    rel = "assets/42320/script/fixture.ts"
    assert M.resolve_symbol(facts, "E.A", rel)["status"] == "known"
    assert M.resolve_symbol(facts, "Auto.X", rel)["status"] == "known"
    assert M.resolve_symbol(facts, "CMap.2401", rel)["status"] == "known"
    assert M.resolve_symbol(facts, "CMap.9999", rel)["status"] == "missing"
    assert M.resolve_symbol(facts, "NoSuchClass.x", rel)["status"] == "unknown"


def test_interface_field(facts):
    rel = "assets/42320/script/fixture.ts"
    assert M.resolve_symbol(facts, "I.xsFlow", rel)["status"] == "known"


def test_stacked_and_duplicate_events_keep_multiset(facts):
    rel = "assets/42320/script/fixture.ts"
    stacked = M.event_bindings(facts, "C", "onStacked", rel)
    assert [x["event"] for x in stacked] == ["Evt.A", "Evt.B"]
    dup = M.event_bindings(facts, "C", "onDup", rel)
    assert [x["event"] for x in dup] == ["Evt.A", "Evt.A"]


def test_nested_map_assignment_and_read_not_write(facts):
    rel = "assets/42320/script/fixture.ts"
    writes = M.assignments(facts, rel, lhs_prefix="gameData.xsFlow.restrictFroms")
    assert len(writes) == 1
    assert writes[0]["op"] == "="
    assert writes[0]["transform"] == "map"
    assert writes[0]["rhs_sources"] == ["data.restrict_froms"]
    reads = M.assignments(facts, rel, lhs_prefix="gameData.foo.bar")
    assert reads == []


def test_local_object_initializer_is_visible(facts):
    rel = "assets/42320/script/fixture.ts"
    vars_ = M.variables(facts, rel, container="C.build")
    assert any(v["name"] == "obj" and "data.seat" in v["rhs_sources"] for v in vars_)
