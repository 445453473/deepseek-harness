# -*- coding: utf-8 -*-
"""tool-client-action 单元测试。"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def load_action_tool():
    spec = importlib.util.spec_from_file_location("tool_client_action", HERE / "tool-client-action.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


IDENT = {
    "client_res_id": "42320",
    "client_bundle": "assets/42320",
    "client_code_root": "",
    "baseline_client_ref": "test",
}


def write_scope(tmp_path: Path, action: str, file: str, owner: str = "基座(play_key/client_res_id)"):
    text = (
        "features: []\n"
        "modules:\n"
        "  define:\n"
        "    - 归属键: %s\n"
        "      基座落点: %s#Foo\n"
        "      新玩法落点: ''\n"
        "      守卫: ''\n"
        "      代码动作: %s\n"
        "      cells: [Foo]\n"
        "      section: '1.'\n"
        "      doc: define\n" % (owner, file, action)
    )
    (tmp_path / "blueprint" / "runtime").mkdir(parents=True, exist_ok=True)
    (tmp_path / "blueprint" / "runtime" / "client_scope.yaml").write_text(text, encoding="utf-8")


def test_norm_file():
    tool = load_action_tool()
    ident = {"client_bundle": "assets/42320"}
    assert tool.norm_file("assets/42320#script/data/A.ts#x", ident) == "assets/42320/script/data/A.ts"
    assert tool.norm_file("script/data/A.ts", ident) == "assets/42320/script/data/A.ts"
    assert tool.norm_file("data/A.ts", ident) == "assets/42320/script/data/A.ts"


def test_plan_merges_file_actions(tmp_path, monkeypatch):
    tool = load_action_tool()
    ident = {**IDENT, "client_code_root": str(tmp_path / "client")}
    monkeypatch.setattr(tool.L, "identity", lambda mod: ident)
    runtime = tmp_path / "blueprint" / "runtime"
    runtime.mkdir(parents=True)
    (runtime / "client_baseline_index.json").write_text(json.dumps({
        "files": {"assets/42320/script/data/A.ts": {}},
        "symbols": {},
    }), encoding="utf-8")
    (runtime / "client_scope.yaml").write_text(
        "features: []\n"
        "modules:\n"
        "  define:\n"
        "    - 归属键: 基座(play_key/client_res_id)\n"
        "      基座落点: assets/42320#script/data/A.ts#Foo\n"
        "      新玩法落点: ''\n"
        "      守卫: ''\n"
        "      代码动作: no-change\n"
        "      cells: [Foo]\n"
        "      section: '1.'\n"
        "      doc: define\n"
        "    - 归属键: 新玩法(game_key/game_id)\n"
        "      基座落点: ''\n"
        "      新玩法落点: assets/42320#script/data/A.ts#Bar\n"
        "      守卫: 'GameID === 42332'\n"
        "      代码动作: edit\n"
        "      cells: [Bar]\n"
        "      section: '2.'\n"
        "      doc: define\n",
        encoding="utf-8",
    )
    plan, errors = tool.build_plan(tmp_path)
    entries = {e["file"]: e for e in plan["entries"]}
    assert entries["assets/42320/script/data/A.ts"]["action"] == "edit"
    assert not errors


def test_snapshot_and_reuse_verify(tmp_path, monkeypatch):
    tool = load_action_tool()
    bundle = tmp_path / "client" / "assets" / "42320"
    script = bundle / "script" / "data"
    script.mkdir(parents=True)
    target = script / "A.ts"
    target.write_text("export class Foo {\n  public x: number = 0;\n  init(): void {}\n}\n", encoding="utf-8")

    ident = {**IDENT, "client_code_root": str(tmp_path / "client")}
    monkeypatch.setattr(tool.L, "identity", lambda mod: ident)
    write_scope(tmp_path, "no-change", "assets/42320/script/data/A.ts")

    (tmp_path / "land-source" / "runtime").mkdir(parents=True, exist_ok=True)
    (tmp_path / "land-source" / "runtime" / "client_pre_code_snapshot.json").write_text(
        json.dumps({"files": {
            "script/data/A.ts": {
                "sha256": tool.sha256(target),
                "symbols": ["Foo", "x", "init"],
            }
        }}), encoding="utf-8")

    assert tool.verify(tmp_path) == []

    target.write_text("export class Foo {\n  public x: number = 1;\n  init(): void {}\n}\n", encoding="utf-8")
    violations = tool.verify(tmp_path)
    assert any(v["kind"] == "reuse_modified" for v in violations)


def test_edit_symbol_lost(tmp_path, monkeypatch):
    tool = load_action_tool()
    bundle = tmp_path / "client" / "assets" / "42320"
    script = bundle / "script" / "data"
    script.mkdir(parents=True)
    target = script / "A.ts"
    target.write_text("export class Foo {\n  public x: number = 0;\n  init(): void {}\n}\n", encoding="utf-8")
    ident = {**IDENT, "client_code_root": str(tmp_path / "client")}
    monkeypatch.setattr(tool.L, "identity", lambda mod: ident)
    write_scope(tmp_path, "edit", "assets/42320/script/data/A.ts",
                owner="基座+新玩法")
    (tmp_path / "blueprint" / "runtime" / "client_baseline_index.json").write_text(
        json.dumps({"files": {"assets/42320/script/data/A.ts": {}}, "symbols": {}}),
        encoding="utf-8")
    (tmp_path / "land-source" / "runtime").mkdir(parents=True, exist_ok=True)
    (tmp_path / "land-source" / "runtime" / "client_pre_code_snapshot.json").write_text(
        json.dumps({"files": {
            "script/data/A.ts": {
                "sha256": "old",
                "symbols": ["Foo", "x", "init", "legacy"],
            }
        }}), encoding="utf-8")
    violations = tool.verify(tmp_path)
    assert any(v["kind"] == "baseline_symbol_lost" for v in violations)


def _write_v2_fixture(tmp_path: Path, tool, body: str, method_defs: list[dict],
                      changes: list[dict], merge_mode: str = ""):
    bundle = tmp_path / "client" / "assets" / "42320"
    script = bundle / "script" / "data"
    script.mkdir(parents=True)
    target = script / "A.ts"
    target.write_text(body, encoding="utf-8")
    ident = {**IDENT, "client_code_root": str(tmp_path / "client")}
    runtime = tmp_path / "blueprint" / "runtime"
    runtime.mkdir(parents=True)
    (runtime / "client_baseline_index.json").write_text(
        json.dumps({"files": {"assets/42320/script/data/A.ts": {}}, "symbols": {}}),
        encoding="utf-8")
    (runtime / "client_scope.yaml").write_text(
        "features: []\n"
        "modules:\n"
        "  define:\n"
        "    - 归属键: 基座+新玩法\n"
        "      基座落点: assets/42320#script/data/A.ts#Foo.init\n"
        "      新玩法落点: ''\n"
        "      守卫: GameID === 42332\n"
        "      代码动作: edit\n"
        "      当前状态: baseline\n"
        "      变更类型: modify\n"
        "      状态: active\n"
        "      合并策略: %s\n"
        "      监听事件: []\n"
        "      断言: []\n"
        "      cells: [Foo.init]\n"
        "      section: '1.'\n" % merge_mode,
        encoding="utf-8")
    (runtime / "client_change_set.yaml").write_text(
        "version: 3\nchanges:\n" + "".join(
            "- doc: client-define\n"
            "  atom: AT-ST-002-001\n"
            "  stage: ST-002\n"
            "  fp: FP-ST-002-001\n"
            "  target: assets/42320#script/data/A.ts#Foo.init\n"
            "  action: edit\n"
            "  current_state: baseline\n"
            "  change: modify\n"
            "  how: %s\n"
            "  status: active\n"
            "  code_assertion_ids: []\n"
            "  depends_on: []\n"
            "  blocked_by: []\n"
            "  merge_mode: %s\n"
            "  events: []\n" % (c, merge_mode)
            for c in changes),
        encoding="utf-8")
    (tmp_path / "land-source" / "runtime").mkdir(parents=True)
    (tmp_path / "land-source" / "runtime" / "client_pre_code_snapshot.json").write_text(
        json.dumps({"version": 2, "files": {"script/data/A.ts": {
            "sha256": tool.sha256(target), "symbols": ["Foo", "init"],
            "method_defs": method_defs, "field_defs": [], "listeners": [],
            "registrations": [],
        }}}), encoding="utf-8")
    monkeypatch_ident = ident
    return ident, monkeypatch_ident


def test_build_plan_v2_merges_how_and_anchor(tmp_path, monkeypatch):
    tool = load_action_tool()
    body = "export class Foo {\n  init(): void {}\n}\n"
    method_defs = [{"class": "Foo", "name": "init", "start_line": 2,
                    "end_line": 2, "body_hash": "old", "events": []}]
    ident, _ = _write_v2_fixture(tmp_path, tool, body, method_defs, ["第一段", "第二段"])
    monkeypatch.setattr(tool.L, "identity", lambda mod: ident)
    plan, errors = tool.build_plan_v2(tmp_path)
    assert not errors, errors
    entry = next(e for e in plan["entries"] if e["file"].endswith("A.ts"))
    sp = entry["symbol_plans"]["Foo.init"]
    assert sp["how_union"] == ["第一段", "第二段"]
    assert len(sp["occurrences_before"]) == 1
    assert sp["anchor"]["line"] == 2
    assert entry["atom_how"]["AT-ST-002-001"] == ["第一段", "第二段"]


def test_build_plan_v2_requires_merge_for_duplicate_method(tmp_path, monkeypatch):
    tool = load_action_tool()
    body = "export class Foo {\n  init(): void {}\n  init(): void {}\n}\n"
    method_defs = [
        {"class": "Foo", "name": "init", "start_line": 2, "end_line": 2, "body_hash": "a", "events": []},
        {"class": "Foo", "name": "init", "start_line": 3, "end_line": 3, "body_hash": "b", "events": []},
    ]
    ident, _ = _write_v2_fixture(tmp_path, tool, body, method_defs, ["第一段"])
    monkeypatch.setattr(tool.L, "identity", lambda mod: ident)
    plan, errors = tool.build_plan_v2(tmp_path)
    assert any(e["kind"] == "symbol_merge_decision_required" for e in errors)


def test_plan_slice_brief_without_docs(tmp_path, monkeypatch):
    tool = load_action_tool()
    monkeypatch.setattr(tool.L, "module_dir", lambda path: tmp_path)
    runtime = tmp_path / "land-source" / "runtime"
    runtime.mkdir(parents=True)
    plan = {
        "version": 3,
        "identity": {"client_res_id": "42320", "client_bundle": "assets/42320"},
        "entries": [{
            "file": "assets/42320/script/layer/A.ts",
            "action": "edit",
            "docs": ["client-interaction:stage:AT-ST-001-001:f1:interaction"],
            "symbols": ["A.b"],
            "guard": "",
            "symbol_plans": {"A.b": {"action": "edit", "change": "modify",
                                     "how_union": ["x"], "events": []}},
        }],
        "errors": [],
    }
    (runtime / "client_action_plan.json").write_text(
        json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    args = SimpleNamespace(module_dir=str(tmp_path), for_skill="interaction",
                           slice_only=True, brief=True)
    assert tool.cmd_plan(args) == 0
    out = json.loads((runtime / "client_action_plan.interaction.json").read_text(encoding="utf-8"))
    entry = out["entries"][0]
    assert "docs" not in entry
    assert "symbols" not in entry and "symbol_actions" not in entry
    assert entry["symbol_plans"]["A.b"]["how_union"] == ["x"]


def test_verify_v2_detects_listener_and_body_loss(tmp_path, monkeypatch):
    tool = load_action_tool()
    body = "export class Foo {\n  init(): void { changed(); }\n}\n"
    method_defs = [{"class": "Foo", "name": "init", "start_line": 2,
                    "end_line": 2, "body_hash": "old", "events": ["Evt.A"]}]
    ident, _ = _write_v2_fixture(tmp_path, tool, body, method_defs, ["改实现"])
    cs_path = tmp_path / "blueprint/runtime/client_change_set.yaml"
    cs_path.write_text(cs_path.read_text(encoding="utf-8").replace("change: modify", "change: add"), encoding="utf-8")
    snap_path = tmp_path / "land-source/runtime/client_pre_code_snapshot.json"
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    snap["files"]["script/data/A.ts"]["sha256"] = "old"
    snap_path.write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(tool.L, "identity", lambda mod: ident)
    violations = tool.verify_v2(tmp_path)
    kinds = {v["kind"] for v in violations}
    assert "baseline_listener_lost" in kinds
    assert "baseline_method_modified" in kinds


def test_build_plan_v2_all_blocked_is_no_change(tmp_path, monkeypatch):
    tool = load_action_tool()
    body = "export class Foo {\n  init(): void {}\n}\n"
    method_defs = [{"class": "Foo", "name": "init", "start_line": 2,
                    "end_line": 2, "body_hash": "old", "events": []}]
    ident, _ = _write_v2_fixture(tmp_path, tool, body, method_defs, ["缺口"])
    cs_path = tmp_path / "blueprint/runtime/client_change_set.yaml"
    text = cs_path.read_text(encoding="utf-8")
    text = text.replace("status: active", "status: blocked")
    text = text.replace("blocked_by: []", "blocked_by:\n  - contract")
    cs_path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(tool.L, "identity", lambda mod: ident)
    plan, errors = tool.build_plan_v2(tmp_path)
    assert not errors, errors
    entry = next(e for e in plan["entries"] if e["file"].endswith("A.ts"))
    sp = entry["symbol_plans"]["Foo.init"]
    assert sp["status"] == "blocked"
    assert sp["action"] == "no-change"


def test_verify_v2_detects_blocked_symbol_modified(tmp_path, monkeypatch):
    tool = load_action_tool()
    body = "export class Foo {\n  init(): void { changed(); }\n}\n"
    method_defs = [{"class": "Foo", "name": "init", "start_line": 2,
                    "end_line": 2, "body_hash": "old", "events": []}]
    ident, _ = _write_v2_fixture(tmp_path, tool, body, method_defs, ["缺口"])
    cs_path = tmp_path / "blueprint/runtime/client_change_set.yaml"
    text = cs_path.read_text(encoding="utf-8")
    text = text.replace("status: active", "status: blocked")
    text = text.replace("blocked_by: []", "blocked_by:\n  - contract")
    cs_path.write_text(text, encoding="utf-8")
    snap_path = tmp_path / "land-source/runtime/client_pre_code_snapshot.json"
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    snap["files"]["script/data/A.ts"]["sha256"] = "old"
    snap_path.write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(tool.L, "identity", lambda mod: ident)
    violations = tool.verify_v2(tmp_path)
    assert "blocked_symbol_modified" in {v["kind"] for v in violations}


def test_prewrite_allows_blocked_existing_play_script(tmp_path, monkeypatch):
    tool = load_action_tool()
    body = "export class Foo {\n  init(): void {}\n}\n"
    method_defs = [{"class": "Foo", "name": "init", "start_line": 2,
                    "end_line": 2, "body_hash": "old", "events": []}]
    ident, _ = _write_v2_fixture(tmp_path, tool, body, method_defs, ["缺口"])
    (tmp_path / "land-source/runtime").mkdir(parents=True, exist_ok=True)
    plan = {"source": {}, "entries": [{
        "file": "assets/42320/script/data/A.ts",
        "symbol_plans": {"Foo.init": {"status": "blocked", "action": "edit"}},
    }]}
    monkeypatch.setattr(tool, "build_plan_v2", lambda mod, strict_facts=False: (plan, []))
    monkeypatch.setattr(tool, "_plan_source_current", lambda mod, plan: [])
    monkeypatch.setattr(tool.L, "identity", lambda mod: ident)
    args = SimpleNamespace(
        module_dir=str(tmp_path),
        file="assets/42320/script/data/A.ts",
        symbol="Foo.init",
        op="edit",
    )
    assert tool.cmd_prewrite(args) == 0
    log = json.loads((tmp_path / "land-source/runtime/client_prewrite_log.json").read_text(encoding="utf-8"))
    assert log["records"][-1]["allowed"] is True


def _prewrite_plan(symbol="Foo.init", action="edit"):
    return {"source": {}, "entries": [{
        "file": "assets/42320/script/data/A.ts",
        "symbol_plans": {symbol: {"status": "active", "action": action, "change_id": "chg-1"}},
    }]}


def _run_prewrite(tmp_path, tool, ident, monkeypatch, for_skill, symbol="Foo.init", planned="Foo.init",
                  file="assets/42320/script/data/A.ts", op="edit"):
    monkeypatch.setattr(tool, "build_plan_v2", lambda mod, strict_facts=False: (_prewrite_plan(planned), []))
    monkeypatch.setattr(tool, "_plan_source_current", lambda mod, plan: [])
    monkeypatch.setattr(tool.L, "identity", lambda mod: ident)
    return tool.cmd_prewrite(SimpleNamespace(
        module_dir=str(tmp_path),
        file=file,
        symbol=symbol,
        op=op,
        for_skill=for_skill,
    ))


def test_prewrite_regression_allows_generated_snapshot_drift(tmp_path, monkeypatch):
    tool = load_action_tool()
    body = "export class Foo {\n  init(): void { generated(); }\n}\n"
    method_defs = [{"class": "Foo", "name": "init", "start_line": 2,
                    "end_line": 2, "body_hash": "old", "events": []}]
    ident, _ = _write_v2_fixture(tmp_path, tool, body, method_defs, ["改实现"])
    snap_path = tmp_path / "land-source/runtime/client_pre_code_snapshot.json"
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    snap["files"]["script/data/A.ts"]["sha256"] = "pre-code"
    snap_path.write_text(json.dumps(snap), encoding="utf-8")
    assert _run_prewrite(tmp_path, tool, ident, monkeypatch, "req-regression") == 0
    log = json.loads((tmp_path / "land-source/runtime/client_prewrite_log.json").read_text(encoding="utf-8"))
    row = log["records"][-1]
    assert row["allowed"] is True
    assert row["reason"] == "ok"


def test_prewrite_allows_snapshot_drift_on_existing_play_script(tmp_path, monkeypatch):
    tool = load_action_tool()
    body = "export class Foo {\n  init(): void { generated(); }\n}\n"
    method_defs = [{"class": "Foo", "name": "init", "start_line": 2,
                    "end_line": 2, "body_hash": "old", "events": []}]
    ident, _ = _write_v2_fixture(tmp_path, tool, body, method_defs, ["改实现"])
    snap_path = tmp_path / "land-source/runtime/client_pre_code_snapshot.json"
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    snap["files"]["script/data/A.ts"]["sha256"] = "pre-code"
    snap_path.write_text(json.dumps(snap), encoding="utf-8")
    assert _run_prewrite(tmp_path, tool, ident, monkeypatch, "") == 0
    log = json.loads((tmp_path / "land-source/runtime/client_prewrite_log.json").read_text(encoding="utf-8"))
    assert log["records"][-1]["allowed"] is True


def test_prewrite_allows_undeclared_existing_play_script(tmp_path, monkeypatch):
    tool = load_action_tool()
    body = "export class Foo {\n  init(): void {}\n}\n"
    method_defs = [{"class": "Foo", "name": "init", "start_line": 2,
                    "end_line": 2, "body_hash": "old", "events": []}]
    ident, _ = _write_v2_fixture(tmp_path, tool, body, method_defs, ["改实现"])
    assert _run_prewrite(
        tmp_path, tool, ident, monkeypatch, "", symbol="Foo.other", planned="Foo.init") == 0
    log = json.loads((tmp_path / "land-source/runtime/client_prewrite_log.json").read_text(encoding="utf-8"))
    assert log["records"][-1]["allowed"] is True


def test_prewrite_regression_allows_file_absent_from_snapshot(tmp_path, monkeypatch):
    tool = load_action_tool()
    body = "export class Foo {\n  init(): void {}\n}\n"
    method_defs = [{"class": "Foo", "name": "init", "start_line": 2,
                    "end_line": 2, "body_hash": "old", "events": []}]
    ident, _ = _write_v2_fixture(tmp_path, tool, body, method_defs, ["改实现"])
    snap_path = tmp_path / "land-source/runtime/client_pre_code_snapshot.json"
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    snap["files"] = {}
    snap_path.write_text(json.dumps(snap), encoding="utf-8")
    assert _run_prewrite(tmp_path, tool, ident, monkeypatch, "req-regression") == 0
    log = json.loads((tmp_path / "land-source/runtime/client_prewrite_log.json").read_text(encoding="utf-8"))
    assert log["records"][-1]["reason"] == "ok"


def test_prewrite_regression_allows_undeclared_symbol(tmp_path, monkeypatch):
    tool = load_action_tool()
    body = "export class Foo {\n  init(): void {}\n}\n"
    method_defs = [{"class": "Foo", "name": "init", "start_line": 2,
                    "end_line": 2, "body_hash": "old", "events": []}]
    ident, _ = _write_v2_fixture(tmp_path, tool, body, method_defs, ["改实现"])
    assert _run_prewrite(
        tmp_path, tool, ident, monkeypatch, "req-regression", symbol="Foo.other", planned="Foo.init") == 0
    log = json.loads((tmp_path / "land-source/runtime/client_prewrite_log.json").read_text(encoding="utf-8"))
    assert log["records"][-1]["allowed"] is True


def test_prewrite_regression_denies_outside_play_script(tmp_path, monkeypatch):
    tool = load_action_tool()
    body = "export class Foo {\n  init(): void {}\n}\n"
    method_defs = [{"class": "Foo", "name": "init", "start_line": 2,
                    "end_line": 2, "body_hash": "old", "events": []}]
    ident, _ = _write_v2_fixture(tmp_path, tool, body, method_defs, ["改实现"])
    assert _run_prewrite(
        tmp_path, tool, ident, monkeypatch, "req-regression",
        file="assets/scripts/common/config/RuleFjxj.ts", symbol="DefaultConfigFJXJ") == 1
    log = json.loads((tmp_path / "land-source/runtime/client_prewrite_log.json").read_text(encoding="utf-8"))
    assert log["records"][-1]["reason"] == "outside_play_script"


def _guard_ident(tmp_path):
    return {
        "client_res_id": "42320",
        "client_bundle": "assets/42320",
        "client_code_root": str(tmp_path / "client"),
        "play_key": "Foo",
    }


def _method_def(name, start, end, body_hash):
    return {"class": "Foo", "name": name, "start_line": start, "end_line": end,
            "body_hash": body_hash, "events": []}


def test_guard_define_only_accepts_generic_is_game_const():
    tool = load_action_tool()
    before = {"consts": {"GameID": {"value": "42332"}}, "interfaces": {}, "enums": {}, "functions": {}}
    after = {"consts": {"GameID": {"value": "42332"}, "IsFooGame": {"value": "GameID === 42332"}},
             "interfaces": {}, "enums": {}, "functions": {}}
    assert tool._guard_define_only(before, after)
    after["consts"]["UNRELATED"] = {"value": "1"}
    assert not tool._guard_define_only(before, after)

    # 同文件函数体被改也不能算守卫收敛
    after_fn = {"consts": {"GameID": {"value": "42332"}, "IsFooGame": {"value": "GameID === 42332"}},
                "interfaces": {}, "enums": {}, "functions": {"f": {"body_hash": "new"}}}
    before_fn = {"consts": {"GameID": {"value": "42332"}},
                 "interfaces": {}, "enums": {}, "functions": {"f": {"body_hash": "old"}}}
    assert not tool._guard_define_only(before_fn, after_fn)


def test_guard_only_file_change_accepts_guard_method_and_rejects_other_change(tmp_path):
    tool = load_action_tool()
    ident = _guard_ident(tmp_path)
    rel = "script/layer/A.ts"
    path = tmp_path / "client" / "assets" / "42320" / rel
    path.parent.mkdir(parents=True)
    path.write_text(
        "export class Foo {\n"
        "  guard(): void { if (IsFooGame) { return; } }\n"
        "  other(): void { keep(); }\n"
        "}\n",
        encoding="utf-8",
    )
    consts_before = {"FOO_GAME_ID": {"value": "42332"}}
    consts_after = {}
    fields = [{"class": "Foo", "name": "x", "type": "number", "default": "0", "optional": False}]
    before = {
        "method_defs": [_method_def("guard", 2, 2, "old-guard"),
                        _method_def("other", 3, 3, "same-other")],
        "field_defs": fields,
        "consts": consts_before, "interfaces": {}, "enums": {}, "functions": {},
    }
    after = {
        "method_defs": [_method_def("guard", 2, 2, "new-guard"),
                        _method_def("other", 3, 3, "same-other")],
        "field_defs": fields,
        "consts": consts_after, "interfaces": {}, "enums": {}, "functions": {},
    }
    assert tool._guard_only_file_change(before, after, rel, ident)

    # 同文件里另一个方法被改且不含守卫 token：必须拒绝
    after["method_defs"][1]["body_hash"] = "new-other"
    assert not tool._guard_only_file_change(before, after, rel, ident)


def test_guard_only_file_change_rejects_added_game_id_const(tmp_path):
    tool = load_action_tool()
    ident = _guard_ident(tmp_path)
    rel = "script/layer/A.ts"
    path = tmp_path / "client" / "assets" / "42320" / rel
    path.parent.mkdir(parents=True)
    path.write_text("export class Foo {\n  init(): void {}\n}\n", encoding="utf-8")
    before = {"method_defs": [_method_def("init", 2, 2, "same")],
              "consts": {}, "field_defs": [], "interfaces": {}, "enums": {}, "functions": {}}
    after = {"method_defs": [_method_def("init", 2, 2, "same")],
             "consts": {"FOO_GAME_ID": {"value": "42332"}},
             "field_defs": [], "interfaces": {}, "enums": {}, "functions": {}}
    assert not tool._guard_only_file_change(before, after, rel, ident)


def test_guard_method_refactor_only_checks_requested_method(tmp_path):
    tool = load_action_tool()
    ident = _guard_ident(tmp_path)
    rel = "script/layer/A.ts"
    path = tmp_path / "client" / "assets" / "42320" / rel
    path.parent.mkdir(parents=True)
    path.write_text(
        "export class Foo {\n"
        "  guard(): void { if (IsFooGame) { return; } }\n"
        "  unrelated(): void { changed(); }\n"
        "}\n",
        encoding="utf-8",
    )
    before = {
        "method_defs": [_method_def("guard", 2, 2, "old-guard"),
                        _method_def("unrelated", 3, 3, "old-other")],
        "consts": {"FOO_GAME_ID": {"value": "42332"}},
    }
    after = {
        "method_defs": [_method_def("guard", 2, 2, "new-guard"),
                        _method_def("unrelated", 3, 3, "new-other")],
        "consts": {},
    }
    assert tool._guard_method_refactor(rel, before, after, ident, {("Foo", "guard")})
    assert not tool._guard_method_refactor(rel, before, after, ident, {("Foo", "unrelated")})


def _write_add_member_fixture(tmp_path: Path, tool, snapshot_members: list[str]):
    bundle = tmp_path / "client" / "assets" / "42320"
    script = bundle / "script" / "data"
    script.mkdir(parents=True)
    target = script / "A.ts"
    target.write_text('export const M: { [k: number]: string } = {\n    [1]: "x",\n};\n', encoding="utf-8")
    ident = {**IDENT, "client_code_root": str(tmp_path / "client")}
    runtime = tmp_path / "blueprint" / "runtime"
    runtime.mkdir(parents=True)
    (runtime / "client_baseline_index.json").write_text(
        json.dumps({"files": {"assets/42320/script/data/A.ts": {}}, "symbols": {}}),
        encoding="utf-8")
    (runtime / "client_scope.yaml").write_text(
        "features: []\n"
        "modules:\n"
        "  define:\n"
        "    - 归属键: 新玩法\n"
        "      基座落点: ''\n"
        "      新玩法落点: assets/42320#script/data/A.ts#M.1\n"
        "      守卫: ''\n"
        "      代码动作: edit\n"
        "      当前状态: extension\n"
        "      变更类型: add\n"
        "      状态: active\n"
        "      合并策略: ''\n"
        "      监听事件: []\n"
        "      断言: []\n"
        "      cells: [M.1]\n"
        "      section: '1.'\n"
        "      doc: define\n",
        encoding="utf-8")
    (runtime / "client_change_set.yaml").write_text(
        "version: 4\nchanges:\n"
        "- doc: client-define\n"
        "  atom: AT-ST-002-001\n"
        "  stage: ST-002\n"
        "  fp: ''\n"
        "  target: assets/42320#script/data/A.ts#M.1\n"
        "  action: edit\n"
        "  current_state: extension\n"
        "  change: add\n"
        "  how: 新增成员\n"
        "  status: active\n"
        "  code_assertion_ids: []\n"
        "  depends_on: []\n"
        "  blocked_by: []\n"
        "  merge_mode: ''\n"
        "  events: []\n",
        encoding="utf-8")
    (tmp_path / "land-source" / "runtime").mkdir(parents=True)
    (tmp_path / "land-source" / "runtime" / "client_pre_code_snapshot.json").write_text(
        json.dumps({"version": 2, "files": {"script/data/A.ts": {
            "sha256": tool.sha256(target), "symbols": ["M"],
            "consts": {"M": {"members": snapshot_members, "values": ["x"] * len(snapshot_members)}},
            "method_defs": [], "field_defs": [], "listeners": [], "registrations": [],
        }}}), encoding="utf-8")
    return ident


def test_plan_add_member_written_after_snapshot_not_error(tmp_path, monkeypatch):
    tool = load_action_tool()
    ident = _write_add_member_fixture(tmp_path, tool, [])
    monkeypatch.setattr(tool.L, "identity", lambda mod: ident)
    plan, errors = tool.build_plan_v2(tmp_path)
    assert not errors, errors
    entry = next(e for e in plan["entries"] if e["file"].endswith("A.ts"))
    assert entry["symbol_plans"]["M.1"]["change"] == "add"


def test_plan_add_member_existed_before_snapshot_still_error(tmp_path, monkeypatch):
    tool = load_action_tool()
    ident = _write_add_member_fixture(tmp_path, tool, ["1"])
    monkeypatch.setattr(tool.L, "identity", lambda mod: ident)
    snapshot = json.loads(
        (tmp_path / "land-source/runtime/client_pre_code_snapshot.json").read_text(encoding="utf-8")
    )["files"]
    assert tool._symbol_in_snapshot(snapshot, "script/data/A.ts", "M.1") is True
    assert tool._symbol_in_snapshot(snapshot, "script/data/A.ts", "M.2") is False


def test_cmd_module_doc_supplements_missing_symbols(tmp_path, monkeypatch):
    """详设标了新增/修改、变更集没有的 Cmd，补进 plan；沿用的不补。"""
    tool = load_action_tool()
    ident = {
        "client_res_id": "42320",
        "client_bundle": "assets/42320",
        "client_code_root": str(tmp_path / "client"),
        "play_key": "YunNan",
    }
    ctrl_rel = "script/control/YunNanController.ts"
    ctrl = tmp_path / "client" / "assets" / "42320" / ctrl_rel
    ctrl.parent.mkdir(parents=True)
    ctrl.write_text(
        "export class YunNanController {\n"
        "  resultViewName(): void {}\n"
        "  initOtherXYListen(): void {}\n"
        "  initRecoverListen(): void {}\n"
        "}\n",
        encoding="utf-8")
    runtime = tmp_path / "blueprint" / "runtime"
    runtime.mkdir(parents=True)
    (runtime / "client_baseline_index.json").write_text(
        json.dumps({"files": {}, "symbols": {}}), encoding="utf-8")
    (runtime / "client_scope.yaml").write_text(
        "features: []\nmodules:\n  cmd:\n"
        "    - 归属键: 新玩法\n"
        "      基座落点: assets/42320#script/control/YunNanController.ts#YunNanController.resultViewName\n"
        "      新玩法落点: ''\n"
        "      守卫: ''\n"
        "      代码动作: edit\n"
        "      当前状态: baseline\n"
        "      变更类型: modify\n"
        "      cells: [YunNanController.resultViewName]\n"
        "      section: '2.'\n",
        encoding="utf-8")
    (runtime / "client_change_set.yaml").write_text(
        "version: 4\nchanges:\n"
        "- doc: client-cmd\n  atom: R-1\n  stage: ST-001\n  target: assets/42320#script/control/YunNanController.ts#YunNanController.resultViewName\n"
        "  action: edit\n  current_state: baseline\n  change: modify\n  how: 沿用结算入口\n"
        "  status: active\n  code_assertion_ids: []\n  events: []\n",
        encoding="utf-8")
    design = tmp_path / "blueprint" / "client"
    design.mkdir(parents=True)
    (design / "M-client-cmd.md").write_text(
        "### 2.2.1 局内 Cmd 注册清单\n\n"
        "| ID | 注册方法 | Cmd 类 | 注册语句 | 动作 |\n| --- | --- | --- | --- | --- |\n"
        "| a | `initOtherXYListen` | `YunNanGameConfigCmd` | `this.addXYCmd(new YunNanGameConfigCmd(this));` | 沿用 |\n"
        "| b | `initOtherXYListen` | `YunNanTailFlipRecCmd` | `this.addXYCmd(new YunNanTailFlipRecCmd(this));` | 新增 |\n\n"
        "### 2.2.2 重连 Cmd 注册清单\n\n"
        "| ID | 注册方法 | Cmd 类 | 注册语句 | 动作 |\n| --- | --- | --- | --- | --- |\n"
        "| c | `initRecoverListen` | `YunNanMsgRelinkSceneCmd` | `this.addRecoverCmd(new YunNanMsgRelinkSceneCmd(this));` | 修改 |\n\n"
        "### 2.3 新增发包方法\n\n"
        "| ID | 方法 | 说明 | 来源 |\n| --- | --- | --- | --- |\n"
        "| d | `sendTailFlip(seat, askid, mah)` | 提交补牌 | proto |\n",
        encoding="utf-8")
    (design / "M-client-protocol.md").write_text(
        "### 4.1 局内 Cmd 清单\n\n"
        "| ID | 文件 | 类名 | xyid | 消息 | 职责 | 来源 |\n| --- | --- | --- | --- | --- | --- | --- |\n"
        "| p | `YunNanTailFlipRecCmd.ts` | `YunNanTailFlipRecCmd` | X | `MsgTailFlipRec` | 写候选 | h |\n\n"
        "### 4.2 重连 Cmd 清单\n\n"
        "| ID | 文件 | 类名 | xyid | states | 字段来源 | 来源 |\n| --- | --- | --- | --- | --- | --- | --- |\n"
        "| r | `YunNanMsgRelinkSceneCmd.ts` | `YunNanMsgRelinkSceneCmd` | Y | 全部 | §7 | h |\n",
        encoding="utf-8")
    (tmp_path / "land-source" / "runtime").mkdir(parents=True)
    (tmp_path / "land-source" / "runtime" / "client_pre_code_snapshot.json").write_text(
        json.dumps({"files": {ctrl_rel: {
            "sha256": tool.sha256(ctrl),
            "symbols": ["YunNanController"],
            "method_defs": [
                {"class": "YunNanController", "name": "initOtherXYListen"},
                {"class": "YunNanController", "name": "initRecoverListen"},
                {"class": "YunNanController", "name": "resultViewName"},
            ],
        }}}), encoding="utf-8")
    monkeypatch.setattr(tool.L, "identity", lambda mod: ident)
    plan, errors = tool.build_plan_v2(tmp_path)
    assert not errors, errors
    by_file = {e["file"]: e for e in plan["entries"]}
    ctrl_entry = by_file["assets/42320/script/control/YunNanController.ts"]
    listen = ctrl_entry["symbol_plans"]["YunNanController.initOtherXYListen"]
    assert listen["from_module_doc"] is True
    assert listen["action"] == "edit"
    assert listen["change"] == "override-baseline"
    assert "YunNanTailFlipRecCmd" in "".join(listen["how_union"])
    assert "YunNanGameConfigCmd" not in "".join(listen["how_union"])
    send = ctrl_entry["symbol_plans"]["YunNanController.sendTailFlip"]
    assert send["action"] == "edit"
    assert send["change"] == "add"
    tail = by_file["assets/42320/script/protocol/gameCmd/YunNanTailFlipRecCmd.ts"]["symbol_plans"]["YunNanTailFlipRecCmd.dealData"]
    assert tail["action"] == "create"
    assert tail["from_module_doc"] is True
    relink = by_file["assets/42320/script/protocol/recoverCmd/YunNanMsgRelinkSceneCmd.ts"]["symbol_plans"]["YunNanMsgRelinkSceneCmd.dealData"]
    assert relink["action"] == "create"
    assert "YunNanGameConfigCmd.dealData" not in {
        symbol for entry in plan["entries"] for symbol in entry["symbol_plans"]
    }
    assert any("YunNanTailFlipRecCmd.dealData" in item for item in plan["module_doc_supplements"])


def _fake_facts(*_args, **_kwargs):
    return {"version": 1, "files": {}}


def _protocol_handoff_tree(tmp_path: Path, tool, monkeypatch, *, handoff: bool, business_create: bool):
    """协议步已经落盘 ynmjong_protocol.ts，并删掉 common_protocol.ts。

    handoff=True 表示第 0 步输入快照还在：当时没有新协议文件，模板还在。
    """
    ident = {**IDENT, "client_code_root": str(tmp_path / "client")}
    monkeypatch.setattr(tool.L, "identity", lambda mod: ident)
    monkeypatch.setattr(tool.M, "extract_facts", _fake_facts)
    bundle = tmp_path / "client" / "assets" / "42320"
    protocol = bundle / "script" / "protocol"
    config = bundle / "script" / "config"
    data = bundle / "script" / "data"
    protocol.mkdir(parents=True)
    config.mkdir(parents=True)
    proto = protocol / "ynmjong_protocol.ts"
    proto.write_text(
        "export enum YNMJONG_XYID {\n  YNMJONG_PIG_S = 1,\n}\n"
        "export class MsgGameConfig {\n"
        "  static encode(): void {}\n"
        "  static decode(): void {}\n"
        "}\n",
        encoding="utf-8",
    )
    define = config / "GameDefine.ts"
    define.write_text("export class GameDefine {\n  init(): void {}\n}\n", encoding="utf-8")
    files = {
        "assets/42320/script/config/GameDefine.ts": {},
    }
    if business_create:
        data.mkdir(parents=True)
        beaten = data / "B.ts"
        beaten.write_text("export class Foo {\n  init(): void {}\n}\n", encoding="utf-8")
        files["assets/42320/script/data/B.ts"] = {}
    runtime = tmp_path / "blueprint" / "runtime"
    runtime.mkdir(parents=True)
    (runtime / "client_baseline_index.json").write_text(
        json.dumps({"files": files, "symbols": {}}), encoding="utf-8")
    scope_rows = [
        ("protocol", "create", "assets/42320#script/protocol/ynmjong_protocol.ts#YNMJONG_XYID.YNMJONG_PIG_S"),
        ("protocol", "create", "assets/42320#script/protocol/ynmjong_protocol.ts#MissingSym"),
        ("protocol", "edit", "assets/42320#script/protocol/common_protocol.ts#MsgGameConfig.encode"),
        ("protocol", "edit", "assets/42320#script/protocol/common_protocol.ts#MsgGameConfig.extraField"),
        ("define", "edit", "assets/42320#script/config/GameDefine.ts#GameDefine.init"),
    ]
    changes = [
        ("ynmjong_protocol.ts#YNMJONG_XYID.YNMJONG_PIG_S", "create", "add", "编译养猪协议"),
        ("ynmjong_protocol.ts#MissingSym", "create", "add", "协议里还没有的符号"),
        ("common_protocol.ts#MsgGameConfig.encode", "edit", "override-baseline", "配置消息编码"),
        ("common_protocol.ts#MsgGameConfig.extraField", "edit", "add", "协议尚未编译的字段"),
        ("../config/GameDefine.ts#GameDefine.init", "edit", "modify", "玩法常量"),
    ]
    if business_create:
        scope_rows.append(("data", "create", "assets/42320#script/data/B.ts#Foo"))
        changes.append(("../data/B.ts#Foo", "create", "add", "业务新文件"))
    grouped: dict[str, list] = {}
    for doc, action, target in scope_rows:
        grouped.setdefault(doc, []).append((action, target))
    scope = ["features: []", "modules:"]
    for doc, rows in grouped.items():
        scope.append("  %s:" % doc)
        for action, target in rows:
            scope += [
                "    - 归属键: 新玩法(game_key/game_id)",
                "      基座落点: ''",
                "      新玩法落点: %s" % target,
                "      守卫: ''",
                "      代码动作: %s" % action,
                "      cells: [%s]" % target.rsplit("#", 1)[-1],
                "      section: '1.'",
            ]
    (runtime / "client_scope.yaml").write_text("\n".join(scope) + "\n", encoding="utf-8")
    change_lines = ["version: 3", "changes:"]
    for target, action, change, how in changes:
        change_lines += [
            "- doc: client-protocol",
            "  atom: AT-1",
            "  stage: ST-001",
            "  fp: FP-1",
            "  target: assets/42320#script/protocol/%s" % target,
            "  action: %s" % action,
            "  current_state: baseline",
            "  change: %s" % change,
            "  how: %s" % how,
            "  status: active",
            "  merge_mode: ''",
            "  events: []",
        ]
    # 上面的 target 前缀对 config/data 会拼错，按行改掉。
    text = "\n".join(change_lines) + "\n"
    text = text.replace(
        "assets/42320#script/protocol/../config/", "assets/42320#script/config/")
    text = text.replace(
        "assets/42320#script/protocol/../data/", "assets/42320#script/data/")
    (runtime / "client_change_set.yaml").write_text(text, encoding="utf-8")
    code_runtime = tmp_path / "land-source" / "runtime"
    code_runtime.mkdir(parents=True)
    snap = {
        "script/protocol/ynmjong_protocol.ts": {
            "sha256": tool.sha256(proto),
            "symbols": ["YNMJONG_XYID", "YNMJONG_PIG_S", "MsgGameConfig", "encode", "decode"],
        },
        "script/config/GameDefine.ts": {
            "sha256": tool.sha256(define),
            "symbols": ["GameDefine", "init"],
        },
    }
    if business_create:
        snap["script/data/B.ts"] = {
            "sha256": tool.sha256(data / "B.ts"),
            "symbols": ["Foo", "init"],
        }
    (code_runtime / "client_pre_code_snapshot.json").write_text(
        json.dumps({"version": 2, "files": snap}), encoding="utf-8")
    if handoff:
        (code_runtime / "client_input_snapshot.json").write_text(json.dumps({
            "version": 3,
            "files": {
                "script/protocol/common_protocol.ts": {
                    "sha256": "baseline-template",
                    "symbols": ["MsgGameConfig", "encode", "decode", "createBaseMsgGameConfig"],
                },
                "script/config/GameDefine.ts": {
                    "sha256": tool.sha256(define),
                    "symbols": ["GameDefine", "init"],
                },
            },
        }), encoding="utf-8")
    return ident


def test_input_snapshot_keeps_finished_protocol_create(tmp_path, monkeypatch):
    tool = load_action_tool()
    _protocol_handoff_tree(tmp_path, tool, monkeypatch, handoff=True, business_create=True)
    plan, errors = tool.build_plan_v2(tmp_path)
    kinds = {e["kind"] for e in errors}
    assert "create_exists" not in kinds
    assert "edit_missing" not in kinds
    assert "symbol_already_exists" not in kinds
    by_file = {e["file"]: e for e in plan["entries"]}
    proto = by_file["assets/42320/script/protocol/ynmjong_protocol.ts"]["symbol_plans"]
    assert proto["YNMJONG_XYID.YNMJONG_PIG_S"]["action"] == "create"
    assert by_file["assets/42320/script/protocol/common_protocol.ts"]["symbol_plans"]["MsgGameConfig.encode"]["action"] == "edit"
    assert by_file["assets/42320/script/config/GameDefine.ts"]["symbol_plans"]["GameDefine.init"]["action"] == "edit"
    assert by_file["assets/42320/script/data/B.ts"]["symbol_plans"]["Foo"]["action"] == "edit"


def test_protocol_handoff_absent_still_reports_stale_protocol_actions(tmp_path, monkeypatch):
    tool = load_action_tool()
    _protocol_handoff_tree(tmp_path, tool, monkeypatch, handoff=False, business_create=False)
    plan, errors = tool.build_plan_v2(tmp_path)
    kinds = {e["kind"] for e in errors}
    assert "create_exists" not in kinds
    assert "edit_missing" not in kinds
    by_file = {e["file"]: e for e in plan["entries"]}
    assert by_file["assets/42320/script/protocol/ynmjong_protocol.ts"]["symbol_plans"]["YNMJONG_XYID.YNMJONG_PIG_S"]["action"] == "create"
    assert by_file["assets/42320/script/protocol/common_protocol.ts"]["symbol_plans"]["MsgGameConfig.extraField"]["action"] == "create"


def test_design_check_without_snapshot_coerces_create_to_edit(tmp_path, monkeypatch):
    tool = load_action_tool()
    bundle = tmp_path / "client" / "assets" / "42320"
    define = bundle / "script" / "config" / "GameDefine.ts"
    define.parent.mkdir(parents=True)
    define.write_text("export const FooFanSkinMap = {};\n", encoding="utf-8")
    ident = {**IDENT, "client_code_root": str(tmp_path / "client")}
    monkeypatch.setattr(tool.L, "identity", lambda mod: ident)
    runtime = tmp_path / "blueprint" / "runtime"
    runtime.mkdir(parents=True)
    (runtime / "client_baseline_index.json").write_text(
        json.dumps({"files": {}, "symbols": {}}), encoding="utf-8")
    (runtime / "client_scope.yaml").write_text(
        "features: []\n"
        "modules:\n"
        "  define:\n"
        "    - 归属键: 新玩法(game_key/game_id)\n"
        "      基座落点: ''\n"
        "      新玩法落点: assets/42320/script/config/GameDefine.ts#FooFanSkinMap\n"
        "      守卫: ''\n"
        "      代码动作: create\n"
        "      cells: [FooFanSkinMap]\n"
        "      section: '1.'\n"
        "      doc: define\n",
        encoding="utf-8",
    )
    (runtime / "client_change_set.yaml").write_text(
        "version: 4\n"
        "changes:\n"
        "- doc: client-define\n"
        "  atom: A-FAN-01\n"
        "  target: assets/42320/script/config/GameDefine.ts#FooFanSkinMap\n"
        "  target_ref:\n"
        "    file: assets/42320/script/config/GameDefine.ts\n"
        "    symbol: FooFanSkinMap\n"
        "  action: create\n"
        "  change: add\n"
        "  current_state: absent\n"
        "  how: 新增对照表\n"
        "  status: active\n",
        encoding="utf-8",
    )
    files = tool.design_snapshot_files(tmp_path, {})
    assert "script/config/GameDefine.ts" in files
    plan, errors = tool.build_plan_v2(tmp_path)
    assert "create_exists" not in {e["kind"] for e in errors}
    entry = {e["file"]: e for e in plan["entries"]}["assets/42320/script/config/GameDefine.ts"]
    assert entry["symbol_plans"]["FooFanSkinMap"]["action"] == "edit"


def test_prewrite_allows_define_after_protocol_handoff(tmp_path, monkeypatch):
    tool = load_action_tool()
    ident = _protocol_handoff_tree(tmp_path, tool, monkeypatch, handoff=True, business_create=False)
    monkeypatch.setattr(tool.L, "module_dir", lambda path: tmp_path)
    args = SimpleNamespace(
        module_dir=str(tmp_path),
        file="assets/42320/script/config/GameDefine.ts",
        symbol="GameDefine.init",
        op="edit",
        for_skill="",
    )
    assert tool.cmd_prewrite(args) == 0
    assert ident["client_res_id"] == "42320"
