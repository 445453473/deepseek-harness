# -*- coding: utf-8 -*-
"""tool-verify-atom-runtime-audit 的行为测试。

覆盖三点：
1. evidence_refs 按证据类型归集到真实证据文件（而非 bundle 前 5 条）
2. 同 pattern + flags 的正则判定只扫一次全文（结果缓存）
3. 状态机回归：passed / failed / not_covered / 配置错误 exit 2
"""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parent / "tool-verify-atom-runtime-audit.py"
_spec = importlib.util.spec_from_file_location("tool_verify_atom_runtime_audit", _SCRIPT)
audit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(audit)


SPEC_ITEMS = {
    "items": [
        {"id": "AT-ST-001-001", "title": "开局骰子加一"},
        {"id": "AT-ST-001-002", "title": "结算分项下发"},
        {"id": "AT-ST-001-003", "title": "跟庄首出次数"},
    ]
}

BINDINGS = {
    "atoms": {
        "AT-ST-001-001": {"units": ["UNIT-S-CHIP"]},
        "AT-ST-001-002": {"units": ["UNIT-S-CHIP"]},
        "AT-ST-001-003": {"units": ["UNIT-S-CHIP"]},
    }
}

CARDS = """
version: 1
atoms:
  AT-ST-001-001:
    mode: runtime
    lane: server
    owner_unit: UNIT-S-CHIP
    scenario: opening dice high
    prerequisites:
      all:
        - kind: selftest_phase
          phase: 开局
          hit: true
    expected:
      all:
        - kind: docker_regex
          pattern: 'plus one'
  AT-ST-001-002:
    mode: runtime
    lane: server
    owner_unit: UNIT-S-CHIP
    scenario: settle items
    expected:
      all:
        - kind: docker_regex
          pattern: 'plus one'
        - kind: docker_regex
          pattern: 'never appears'
  AT-ST-001-003:
    mode: runtime
    lane: server
    owner_unit: UNIT-S-CHIP
    scenario: follow banker count
    prerequisites:
      all:
        - kind: selftest_phase
          phase: 不存在的阶段
          hit: true
    expected:
      all:
        - kind: docker_regex
          pattern: 'follow count'
"""

DOCKER_LOG = "2026-11-20 INFO game plus one happened\n2026-11-20 INFO round end\n"

SELFTEST_RESULT = {
    "steps": [{"name": "bot-smoke", "status": "pass"}],
    "phases": [{"phase": "开局", "hit": True}],
}

RUNTIME_RESULT = {"steps": [{"name": "collect", "status": "pass"}]}


def _build_module(root: Path) -> Path:
    (root / "brief" / "runtime").mkdir(parents=True)
    (root / "blueprint" / "runtime").mkdir(parents=True)
    (root / "accept-build" / "runtime").mkdir(parents=True)
    verify_dir = root / "runtime" / "gates" / "server" / "verify"
    verify_dir.mkdir(parents=True)
    (root / "brief" / "runtime" / "spec_items.json").write_text(
        json.dumps(SPEC_ITEMS, ensure_ascii=False), encoding="utf-8")
    (root / "blueprint" / "runtime" / "bindings.yaml").write_text(
        json.dumps(BINDINGS, ensure_ascii=False), encoding="utf-8")
    (root / "blueprint" / "runtime" / "atom_runtime_cards.yaml").write_text(CARDS, encoding="utf-8")
    (root / "accept-build" / "runtime" / "verify_plan.json").write_text(json.dumps({
        "module": "audit-selfcheck",
        "module_dir": str(root),
        "lane": "both",
        "effective_lanes": ["server", "client"],
        "paths": {"server_code_root": str(root / "fake-server"),
                  "client_project_root": str(root / "fake-client")},
    }, ensure_ascii=False), encoding="utf-8")
    (verify_dir / "docker-logs-1.log").write_text(DOCKER_LOG, encoding="utf-8")
    (verify_dir / "server-selftest-result.json").write_text(
        json.dumps(SELFTEST_RESULT, ensure_ascii=False), encoding="utf-8")
    (verify_dir / "server-runtime-result.json").write_text(
        json.dumps(RUNTIME_RESULT, ensure_ascii=False), encoding="utf-8")
    return root


class AtomRuntimeAuditTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.module_dir = _build_module(Path(self._tmp.name))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run(self, extra: list[str]) -> tuple[int, dict]:
        code = audit.main(["--module-dir", str(self.module_dir), "--json"] + extra)
        result = json.loads(
            (self.module_dir / "runtime" / "gates" / "atom-runtime" / "atom-runtime-result.json")
            .read_text(encoding="utf-8"))
        return code, result

    def test_正常判定与证据引用(self) -> None:
        code, result = self._run([])
        self.assertEqual(0, code, result.get("config_errors"))
        by_id = {row["atom_id"]: row for row in result["atoms"]}
        self.assertEqual("passed", by_id["AT-ST-001-001"]["status"])
        self.assertEqual("failed", by_id["AT-ST-001-002"]["status"])
        self.assertEqual("not_covered", by_id["AT-ST-001-003"]["status"])

        # evidence_refs 指向真实证据：docker_logs 登记 + selftest result 登记
        refs = set(by_id["AT-ST-001-001"]["evidence_refs"])
        docker_ids = {e["id"] for e in audit.EvidenceBundle(self.module_dir, {}, 0.0).entries
                      if e["kind"] == "docker_logs"}
        self.assertTrue(docker_ids and docker_ids <= refs, refs)
        self.assertNotEqual(
            [e["id"] for e in audit.EvidenceBundle(self.module_dir, {}, 0.0).entries][:5],
            sorted(refs), "refs 不应等于 bundle 前 5 条")

        # 失败 AT 的 refs 含 docker_logs；not_covered 的 refs 只含其前置（selftest result）
        self.assertTrue(by_id["AT-ST-001-002"]["evidence_refs"])
        covered_refs = set(by_id["AT-ST-001-003"]["evidence_refs"])
        selftest_ids = {e["id"] for e in audit.EvidenceBundle(self.module_dir, {}, 0.0).entries
                        if e["kind"] == "result" and e.get("detail") == "server-selftest"}
        # not_covered 只评定了前置（selftest result），refs 不含 docker 日志
        self.assertEqual(selftest_ids, covered_refs)

    def test_同_pattern只扫一次(self) -> None:
        calls: list[tuple[str, str]] = []
        original = audit._regex_hit

        def spy(pattern: str, text: str, flags: str = "") -> tuple[bool, str]:
            calls.append((pattern, flags))
            return original(pattern, text, flags)

        audit._regex_hit = spy
        try:
            code, result = self._run([])
            self.assertEqual(0, code)
        finally:
            audit._regex_hit = original
        # 'plus one' 被两张卡共用，只能出现一次
        plus_one = [c for c in calls if c[0] == "plus one"]
        self.assertEqual(1, len(plus_one), calls)
        self.assertEqual(2, len(calls), calls)  # plus one + never appears

    def test_配置错误退出码2(self) -> None:
        # 配置错误是整轮属性，单独造一份带错卡的场景卡
        bad_cards = CARDS + """
  AT-ST-001-004:
    mode: runtime
    lane: server
    owner_unit: UNIT-S-WRONG
    scenario: bad owner
    expected:
      all:
        - kind: docker_regex
          pattern: 'anything'
"""
        (self.module_dir / "blueprint" / "runtime" / "atom_runtime_cards.yaml").write_text(
            bad_cards, encoding="utf-8")
        code, result = self._run([])
        self.assertEqual(2, code)
        self.assertEqual("error", result["status"])
        self.assertTrue(result["config_errors"], "应报告至少一条配置错误")

    def test_缺场景卡skip(self) -> None:
        (self.module_dir / "blueprint" / "runtime" / "atom_runtime_cards.yaml").unlink()
        code, result = self._run([])
        self.assertEqual(0, code)
        self.assertEqual("skip", result["status"])


if __name__ == "__main__":
    unittest.main()
