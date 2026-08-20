# -*- coding: utf-8 -*-
"""Failing-first tests for principle-check pipeline probes."""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).with_name("tpl-pc-script-run.py")
    spec = importlib.util.spec_from_file_location("tpl_pc_script_run", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class Pipe04BundleTests(unittest.TestCase):
    def test_missing_spec_check_bundle_is_p1(self):
        import tempfile

        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            (
                repo
                / ".xflow"
                / "xc"
                / "knowledge"
                / "template"
                / "game-mahjong"
                / "spec-check"
            ).mkdir(parents=True)
            mod = _load()
            findings = mod.probe_pipe_04(repo, "game-mahjong")
            self.assertTrue(
                any(f["code"] == "PC-PIPE-04" and f["level"] == "P1" for f in findings)
            )

    def test_present_bundle_no_finding(self):
        import tempfile

        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            d = (
                repo
                / ".xflow"
                / "xc"
                / "knowledge"
                / "template"
                / "game-mahjong"
                / "spec-check"
            )
            d.mkdir(parents=True)
            (d / "bundle.yaml").write_text("version: 1\n", encoding="utf-8")
            mod = _load()
            findings = mod.probe_pipe_04(repo, "game-mahjong")
            self.assertFalse(any(f["code"] == "PC-PIPE-04" for f in findings))


class Pipe03SizeTests(unittest.TestCase):
    def test_oversize_short_card_is_p1(self):
        import tempfile

        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            mahs = (
                repo
                / ".xflow"
                / "xc"
                / "knowledge"
                / "frameworks"
                / "server"
                / "game-mahjong"
                / "base"
                / "mahs"
            )
            mahs.mkdir(parents=True)
            (mahs / "fw-mah-demo-short.md").write_text("x\n" * 101, encoding="utf-8")
            mod = _load()
            findings = mod.probe_pipe_03(repo)
            self.assertTrue(
                any(
                    f["code"] == "PC-PIPE-03"
                    and f["level"] == "P1"
                    and "short" in f["where"]
                    for f in findings
                )
            )

    def test_short_card_at_budget_not_flagged(self):
        import tempfile

        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            mahs = (
                repo
                / ".xflow"
                / "xc"
                / "knowledge"
                / "frameworks"
                / "server"
                / "game-mahjong"
                / "base"
                / "mahs"
            )
            mahs.mkdir(parents=True)
            (mahs / "fw-mah-demo-short.md").write_text("x\n" * 100, encoding="utf-8")
            (mahs / "fw-mah-demo-full.md").write_text("y\n" * 500, encoding="utf-8")
            mod = _load()
            findings = mod.probe_pipe_03(repo)
            self.assertFalse(any(f["code"] == "PC-PIPE-03" for f in findings))

    def test_oversize_skill_is_p2(self):
        import tempfile

        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            skill = repo / "skills" / "foo-skill"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("x\n" * 401, encoding="utf-8")
            mod = _load()
            findings = mod.probe_pipe_03(repo)
            self.assertTrue(
                any(f["code"] == "PC-PIPE-03" and f["level"] == "P2" for f in findings)
            )


class Pipe02BoundaryTests(unittest.TestCase):
    def test_zero_legacy_and_suspect_is_silent(self):
        mod = _load()
        findings = mod.probe_pipe_02(
            Path("."),
            {"leak": 0, "leak_legacy": 0, "suspect": 0},
        )
        self.assertEqual(findings, [])


class Art04PhaseTests(unittest.TestCase):
    def test_clarified_gap_not_flagged(self):
        mod = _load()
        findings = mod.probe_art_04("clarified", {"CFG-001"}, set())
        self.assertEqual(findings, [])

    def test_architected_gap_is_p1(self):
        mod = _load()
        findings = mod.probe_art_04("architected", {"CFG-001"}, set())
        self.assertTrue(
            any(f["code"] == "PC-ART-04" and f["level"] == "P1" for f in findings)
        )

    def test_detailed_gap_is_p1(self):
        mod = _load()
        findings = mod.probe_art_04("detailed", {"CFG-001"}, set())
        self.assertTrue(
            any(f["code"] == "PC-ART-04" and f["level"] == "P1" for f in findings)
        )

    def test_tasked_gap_is_p0(self):
        mod = _load()
        findings = mod.probe_art_04("tasked", {"CFG-001"}, set())
        self.assertTrue(
            any(f["code"] == "PC-ART-04" and f["level"] == "P0" for f in findings)
        )

    def test_tasked_complete_silent(self):
        mod = _load()
        findings = mod.probe_art_04("tasked", {"CFG-001"}, {"CFG-001"})
        self.assertEqual(findings, [])


class ExpectPhaseTests(unittest.TestCase):
    def test_expect_architected_missing_hld_is_p0(self):
        import tempfile

        with tempfile.TemporaryDirectory() as raw:
            xtemp = Path(raw)
            (xtemp / "change.yaml").write_text("phase: checked\n", encoding="utf-8")
            mod_dir = xtemp / "demo"
            mod_dir.mkdir()
            (mod_dir / "spec_index.md").write_text("| `CFG-001` |\n", encoding="utf-8")
            pc = _load()
            findings = pc._findings_artifact(mod_dir, expect_phase="architected")
            self.assertTrue(
                any(
                    f["code"] == "PC-ART-01" and f["level"] == "P0" and "hld" in f["where"]
                    for f in findings
                )
            )


class Art07PendingTests(unittest.TestCase):
    def test_gold_field_pending_in_index_not_flagged(self):
        mod = _load()
        index = "| `CFG-001` | 金币场官方固定（待确认） |"
        report = "| 待确认 🔴 数 | 0 |\n| 待答复编号/定位 | 无 |"
        findings = mod.probe_art_07(index, report)
        self.assertEqual(findings, [])

    def test_report_claims_zero_but_still_has_unanswered(self):
        mod = _load()
        index = ""
        report = "| 待确认 🔴 数 | 0 |\n| 待答复编号/定位 | CFG-007 |"
        findings = mod.probe_art_07(index, report)
        self.assertTrue(any(f["code"] == "PC-ART-07" for f in findings))


class Art06StaleUnfrozenTests(unittest.TestCase):
    def test_unfrozen_claim_stale_when_window_id_in_hld(self):
        mod = _load()
        findings = mod.probe_art_06(
            "`CFG-077` 未进 HLD\n",
            "冻结表含 `CFG-077`\n",
        )
        self.assertTrue(any(f["code"] == "PC-ART-06" for f in findings))

    def test_unfrozen_claim_silent_when_id_absent_from_hld(self):
        mod = _load()
        findings = mod.probe_art_06(
            "`CFG-077` 未进 HLD\n",
            "冻结表含 `CFG-001`\n",
        )
        self.assertEqual(findings, [])


class LogicOutExemptTests(unittest.TestCase):
    def test_ruozuo_mapai_is_exempt(self):
        mod = _load()
        index = (
            "| `FLOW-001` | 开局 4 人入座并洗牌码牌成牌墙；随后进入定庄 |"
            " `SRC-02.2-R01` |\n"
        )
        self.assertEqual(mod.logic_out_flow_ids(index), {"FLOW-001"})

    def test_dingzhuang_flow002_not_exempt(self):
        mod = _load()
        index = (
            "| `FLOW-002` | 首局定庄方式可配置：随机庄 / 房主庄（见 CFG-005）；"
            "庄家确定后进入发牌阶段 | `SRC-02.4-R01` |\n"
        )
        self.assertEqual(mod.logic_out_flow_ids(index), set())

    def test_ready_start_is_exempt(self):
        mod = _load()
        index = "| `FLOW-009` | 准备开始（非 OnGameStart Logic） | `SRC-x` |\n"
        self.assertEqual(mod.logic_out_flow_ids(index), {"FLOW-009"})


class LayerCoverageTests(unittest.TestCase):
    def test_tasked_design_gap_is_p1_not_p0(self):
        mod = _load()
        findings = mod.probe_art_08_design(
            "tasked",
            {"CFG-001", "BASE-006"},
            {"CFG-001"},
            set(),
        )
        self.assertTrue(
            any(f["code"] == "PC-ART-08" and f["level"] == "P1" for f in findings)
        )
        self.assertFalse(any(f["level"] == "P0" for f in findings))

    def test_clarified_design_gap_silent(self):
        mod = _load()
        findings = mod.probe_art_08_design(
            "clarified", {"CFG-001"}, set(), set()
        )
        self.assertEqual(findings, [])

    def test_tasked_task_cov_gap_is_p0(self):
        mod = _load()
        findings = mod.probe_art_09_task_cov(
            "tasked",
            {"FLOW-002", "FLOW-003"},
            {"FLOW-003"},
            set(),
        )
        self.assertTrue(
            any(f["code"] == "PC-ART-09" and f["level"] == "P0" for f in findings)
        )

    def test_task_cov_semantic_exempt_silent(self):
        mod = _load()
        findings = mod.probe_art_09_task_cov(
            "tasked",
            {"FLOW-001", "FLOW-003"},
            {"FLOW-003"},
            {"FLOW-001"},
        )
        self.assertEqual(findings, [])

    def test_coverage_field_ignores_body_mention(self):
        mod = _load()
        text = (
            "- [ ] T031 P0 foo `a.cpp`\n"
            "  完成标准: 定庄 FLOW-002 见 CFG-005\n"
            "  覆盖: FLOW-003\n"
        )
        self.assertEqual(mod.coverage_field_ids(text), {"FLOW-003"})


if __name__ == "__main__":
    unittest.main()
