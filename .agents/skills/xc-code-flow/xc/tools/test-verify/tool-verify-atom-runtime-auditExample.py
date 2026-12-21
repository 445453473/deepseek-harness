#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""原子需求运行时审计自检（无框架、无真实工程依赖）。

运行：py -3 xc/tools/test-verify/tool-verify-atom-runtime-auditExample.py

覆盖：passed / failed(正向缺失) / failed(反向命中) / not_covered /
not_observable / not_applicable / inconclusive / 配置错误 / 场景卡缺失。
"""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("atom_audit", HERE / "tool-verify-atom-runtime-audit.py")
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def setup(root: Path) -> Path:
    module = root / "42272"
    write(module / "1-spec" / "runtime" / "spec_items.json", json.dumps({
        "items": [
            {"id": "AT-1", "title": "骰子加庄"},
            {"id": "AT-2", "title": "客户端标签"},
            {"id": "AT-3", "title": "无代码项"},
        ]
    }, ensure_ascii=False))
    write(module / "3-design" / "runtime" / "bindings.yaml", yaml.safe_dump({
        "atoms": {
            "AT-1": {"units": ["UNIT-S-CHIP"], "registry": ["MSG-A"]},
            "AT-2": {"units": ["UNIT-C-VIEW"], "registry": []},
            "AT-3": {"units": [], "registry": [], "no_code": "纯 UI 文案"},
        }
    }, allow_unicode=True))
    write(module / "6-test-verify" / "runtime" / "verify_plan.json", json.dumps({
        "module": "42272", "lane": "both", "effective_lanes": ["server", "client"],
        "paths": {
            "server_code_root": str(root / "srv"),
            "client_project_root": str(root / "cli"),
        },
    }))
    verify = module / "runtime" / "gates" / "server" / "verify"
    write(verify / "docker-logs-1.log",
          "[chip] dice 5+5\n[chip] plus one\n[flow] settle ok\n")
    write(verify / "server-selftest-result.json", json.dumps({
        "type": "server_selftest", "status": "pass",
        "phases": [{"phase": "开局", "hit": True, "evidence": "发牌"}],
    }, ensure_ascii=False))
    write(verify / "server-runtime-result.json", json.dumps({
        "type": "server_runtime", "status": "pass",
        "steps": [{"name": "docker_logs", "status": "pass"}],
    }, ensure_ascii=False))
    return module


def card(**kw) -> dict:
    base = {
        "mode": "runtime", "lane": "server", "owner_unit": "UNIT-S-CHIP",
        "scenario": "dice high",
        "prerequisites": {"all": [{"kind": "selftest_phase", "phase": "开局", "hit": True}]},
        "expected": {"all": [{"kind": "docker_regex", "pattern": "plus one"}]},
        "repair_targets": [],
    }
    base.update(kw)
    return base


def run(module: Path, cards: dict) -> dict:
    write(module / "3-design" / "runtime" / "atom_runtime_cards.yaml",
          yaml.safe_dump({"version": 1, "atoms": cards}, allow_unicode=True))
    out = module / "runtime" / "gates" / "atom-runtime"
    rc = MOD.main(["--module-dir", str(module), "--out-dir", str(out)])
    data = json.loads((out / "atom-runtime-result.json").read_text(encoding="utf-8"))
    data["_rc"] = rc
    return data


def by_id(data: dict) -> dict:
    return {row["atom_id"]: row for row in data["atoms"]}


def test_pass_covered_with_evidence() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        module = setup(Path(tmp))
        data = run(module, {"AT-1": card()})
        assert data["status"] == "pass", data
        assert by_id(data)["AT-1"]["status"] == "passed", by_id(data)


def test_failed_when_expected_missing() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        module = setup(Path(tmp))
        data = run(module, {"AT-1": card(expected={"all": [
            {"kind": "docker_regex", "pattern": "plus two"}]})})
        assert data["status"] == "fail" and data["_rc"] == 0, data
        assert by_id(data)["AT-1"]["status"] == "failed", by_id(data)


def test_gate_flag_returns_nonzero_on_failed() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        module = setup(Path(tmp))
        write(module / "3-design" / "runtime" / "atom_runtime_cards.yaml", yaml.safe_dump({
            "version": 1, "atoms": {"AT-1": card(expected={"all": [
                {"kind": "docker_regex", "pattern": "plus two"}]})}}, allow_unicode=True))
        rc = MOD.main(["--module-dir", str(module), "--gate"])
        assert rc == 1, rc


def test_failed_when_negative_hits() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        module = setup(Path(tmp))
        data = run(module, {"AT-1": card(negative={"any": [
            {"kind": "docker_regex", "pattern": "plus one"}]})})
        assert by_id(data)["AT-1"]["status"] == "failed", by_id(data)
        assert "反向证据" in by_id(data)["AT-1"]["reason"], by_id(data)


def test_not_covered_when_prerequisite_missing() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        module = setup(Path(tmp))
        data = run(module, {"AT-1": card(prerequisites={"all": [
            {"kind": "selftest_phase", "phase": "杠牌", "hit": True}]})})
        assert by_id(data)["AT-1"]["status"] == "not_covered", by_id(data)
        assert data["stats"]["not_covered"] == 1, data


def test_not_observable_without_ui_probe() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        module = setup(Path(tmp))
        data = run(module, {"AT-2": card(mode="ui", lane="client", owner_unit="UNIT-C-VIEW",
                                         scenario="reconnect",
                                         prerequisites={"all": []},
                                         expected={"all": [
                                             {"kind": "ui_probe", "selector": "zhuang_label"}]})})
        assert by_id(data)["AT-2"]["status"] == "inconclusive", by_id(data)


def test_not_applicable_for_no_code() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        module = setup(Path(tmp))
        data = run(module, {"AT-3": card(mode="no_code")})
        assert by_id(data)["AT-3"]["status"] == "not_applicable", by_id(data)


def test_config_error_unknown_atom() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        module = setup(Path(tmp))
        data = run(module, {"AT-999": card()})
        assert data["status"] == "error" and data["_rc"] == 2, data
        assert any("spec_items" in e for e in data["config_errors"]), data


def test_config_error_repair_target_outside_roots() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        module = setup(Path(tmp))
        data = run(module, {"AT-1": card(repair_targets=["/etc/passwd"])})
        assert data["status"] == "error", data
        assert any("越界" in e for e in data["config_errors"]), data


def test_missing_cards_is_skip_not_failure() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        module = setup(Path(tmp))
        out = module / "runtime" / "gates" / "atom-runtime"
        rc = MOD.main(["--module-dir", str(module), "--out-dir", str(out)])
        data = json.loads((out / "atom-runtime-result.json").read_text(encoding="utf-8"))
        assert rc == 0 and data["status"] == "skip", data
        assert data["cards_present"] is False, data


def test_old_result_is_excluded_by_since() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        module = setup(Path(tmp))
        result = module / "runtime" / "gates" / "server" / "verify" / "server-runtime-result.json"
        import os
        os.utime(result, (1, 1))
        out = module / "runtime" / "gates" / "atom-runtime"
        MOD.main(["--module-dir", str(module), "--out-dir", str(out), "--since", "2"])
        data = json.loads((out / "atom-runtime-result.json").read_text(encoding="utf-8"))
        assert data["evidence_count"] >= 1, data
        # 旧 result 不应参与证据；docker/selftest fixture 仍可参与。
        assert not any("server-runtime-result.json" in e["path"] for e in MOD.EvidenceBundle(
            module, json.loads((module / "6-test-verify/runtime/verify_plan.json").read_text()), 2
        ).entries), "old result leaked"


def test_evidence_jsonl_and_report_written() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        module = setup(Path(tmp))
        run(module, {"AT-1": card()})
        out = module / "runtime" / "gates" / "atom-runtime"
        assert (out / "atom-evidence.jsonl").is_file()
        assert (out / "scenario-coverage.json").is_file()
        report = (module / MOD.REPORT_NAME).read_text(encoding="utf-8")
        assert "原子需求运行时校对与修复报告" in report
        assert "AT-1" in report


def test_lane_filter_skips_other_lane() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        module = setup(Path(tmp))
        write(module / "6-test-verify" / "runtime" / "verify_plan.json", json.dumps({
            "module": "42272", "lane": "server", "effective_lanes": ["server"],
            "paths": {"server_code_root": str(module.parent / "srv")},
        }))
        data = run(module, {"AT-2": card(mode="ui", lane="client")})
        assert data["status"] == "skip", data
        assert data["atoms"] == [], data


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in tests:
        fn()
        print("OK %s" % fn.__name__)
    print("全部通过：%d 项" % len(tests))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
