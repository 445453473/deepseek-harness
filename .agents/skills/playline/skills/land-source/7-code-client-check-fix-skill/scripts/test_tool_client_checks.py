# -*- coding: utf-8 -*-
"""新增 land-source 检查器的最小回归测试。"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _fixture(tmp_path: Path, body: str):
    client = tmp_path / "client"
    script = client / "assets/42320/script"
    script.mkdir(parents=True)
    target = script / "Foo.ts"
    target.write_text(body, encoding="utf-8")
    mod = tmp_path / "42324"
    (mod / "blueprint/runtime").mkdir(parents=True)
    (mod / "land-source/runtime").mkdir(parents=True)
    (mod / "change.yaml").write_text(
        "game_info:\n  game_id: '42324'\n  client_res_id: '42320'\n"
        "project_info:\n  client_code_root: '%s'\n" % client, encoding="utf-8")
    plan = {
        "version": 2,
        "entries": [{
            "file": "assets/42320/script/Foo.ts",
            "symbol_plans": {"Foo.bar": {"action": "edit", "events": ["Evt.A"]}},
        }],
    }
    (mod / "land-source/runtime/client_action_plan.json").write_text(
        json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    return mod, target


def test_assertion_checker_token_and_event(tmp_path):
    tool = _load("tool-client-assertion-check")
    mod, _ = _fixture(tmp_path, "export class Foo {\n  @gf.listen(Evt.A)\n  bar(): void { hello(); }\n}\n")
    assertions = mod / "blueprint/runtime/client_assertions.yaml"
    assertions.write_text(
        "version: 1\nassertions:\n"
        "- id: CA-1\n  kind: token_contains\n  target: Foo.bar\n  expect: hello\n"
        "- id: CA-2\n  kind: event_listen\n  target: Foo.bar\n  expect: Evt.A\n",
        encoding="utf-8")
    findings, summary = tool.check(mod, assertions, mod / "land-source/runtime/client_action_plan.json")
    assert summary["assertions"] == 2
    assert not [f for f in findings if f.get("blocking")]


def test_assertion_checker_reports_missing_token(tmp_path):
    tool = _load("tool-client-assertion-check")
    mod, _ = _fixture(tmp_path, "export class Foo {\n  bar(): void {}\n}\n")
    assertions = mod / "blueprint/runtime/client_assertions.yaml"
    assertions.write_text(
        "version: 1\nassertions:\n"
        "- id: CA-1\n  kind: token_contains\n  target: Foo.bar\n  expect: missingToken\n",
        encoding="utf-8")
    findings, _ = tool.check(mod, assertions, mod / "land-source/runtime/client_action_plan.json")
    assert any(f.get("id") == "CA-1" and f.get("blocking") for f in findings)


def test_assertion_builder_reads_change_set_and_manual_assertions(tmp_path, monkeypatch):
    path = HERE.parents[3] / "blueprint/client/7-blueprint-client-check-skill/scripts/tool-client-build-assertions.py"
    spec = importlib.util.spec_from_file_location("client_assertion_builder", path)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    mod, _ = _fixture(tmp_path, "")
    runtime = mod / "blueprint/runtime"
    (runtime / "client_change_set.yaml").write_text(
        "code_assertions:\n- id: CA-stage\n", encoding="utf-8-sig")
    (runtime / "client_assertions.yaml").write_text(
        "assertions:\n- id: CA-manual\n  manual: true\n", encoding="utf-8-sig")
    monkeypatch.setattr(tool.S, "collect_code_assertions", lambda _: [{"id": "CA-stage"}])
    data, gaps = tool.build(mod)
    assert not gaps
    assert {item["id"] for item in data["assertions"]} == {"CA-stage", "CA-manual"}


def test_assertion_checker_reads_bom_yaml(tmp_path):
    tool = _load("tool-client-assertion-check")
    mod, _ = _fixture(tmp_path, "export class Foo {\n  bar(): void {}\n}\n")
    assertions = mod / "blueprint/runtime/client_assertions.yaml"
    assertions.write_text(
        "version: 1\nassertions:\n- id: CA-bom\n  kind: symbol_exists\n  target: Foo.bar\n",
        encoding="utf-8-sig")
    _, summary = tool.check(mod, assertions, mod / "land-source/runtime/client_action_plan.json")
    assert summary["assertions"] == 1


def test_dup_checker_allows_same_event_on_different_methods(tmp_path):
    tool = _load("tool-dup-symbol-check")
    mod, _ = _fixture(
        tmp_path,
        "export class Foo {\n  @gf.listen(Evt.A)\n  a(): void {}\n  @gf.listen(Evt.A)\n  b(): void {}\n}\n",
    )
    findings, _ = tool.check(module_dir=mod, plan_path=mod / "land-source/runtime/client_action_plan.json")
    assert not [f for f in findings if f.get("kind") == "DUP_04"]


def test_dup_checker_accepts_stacked_listen_merge_mode(tmp_path):
    tool = _load("tool-dup-symbol-check")
    mod, _ = _fixture(
        tmp_path,
        "export class Foo {\n  @gf.listen(Evt.A)\n  a(): void {}\n  @gf.listen(Evt.B)\n  a(): void {}\n}\n",
    )
    plan_path = mod / "land-source/runtime/client_action_plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    plan["entries"][0]["symbol_plans"]["Foo.a"] = {
        "action": "edit", "merge_mode": "stacked-listen", "events": ["Evt.A", "Evt.B"]}
    plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    findings, _ = tool.check(module_dir=mod, plan_path=plan_path)
    row = next(f for f in findings if f.get("symbol") == "Foo.a")
    assert row["kind"] == "DUP_02_merge_candidate"
    assert row["blocking"] is False


def test_dup_checker_flags_same_method_duplicate_event(tmp_path):
    tool = _load("tool-dup-symbol-check")
    mod, _ = _fixture(
        tmp_path,
        "export class Foo {\n  @gf.listen(Evt.A)\n  @gf.listen(Evt.A)\n  a(): void {}\n}\n",
    )
    findings, _ = tool.check(module_dir=mod, plan_path=mod / "land-source/runtime/client_action_plan.json")
    assert any(f.get("kind") == "DUP_04" and f.get("blocking") for f in findings)


def test_check_fix_flags_nullable_container_field_write(tmp_path):
    """可空容器逐字段写必须报 NULL_01；整对象赋值不报。"""
    tool = _load("tool-check-fix")
    script = tmp_path / "script"
    data = script / "data"
    cmd = script / "protocol/gameCmd"
    data.mkdir(parents=True)
    cmd.mkdir(parents=True)
    (data / "DemoGameData.ts").write_text(
        "export class DemoGameData {\n"
        "    public followBankerChip: IFollowBankerChip | null = null;\n"
        "    public init(): void { this.followBankerChip = null; }\n"
        "}\n",
        encoding="utf-8",
    )
    (cmd / "DemoCmd.ts").write_text(
        "export class DemoCmd {\n"
        "    dealData(gameData: any, data: any): void {\n"
        "        gameData.followBankerChip.seat = data.seat;\n"
        "        gameData.followBankerChip = { seat: data.seat, chips: [], sum: 0 };\n"
        "    }\n"
        "}\n",
        encoding="utf-8",
    )
    results = tool.scan_dir(script)
    findings = results.get("NULL_01", [])
    assert len(findings) == 1
    assert findings[0]["line"] == 3
