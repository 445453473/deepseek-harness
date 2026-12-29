# -*- coding: utf-8 -*-
"""契约测试：语义 P0 一律阻断。"""
from __future__ import annotations

import importlib.util
import unittest
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace

import yaml

SCRIPT = Path(__file__).resolve().parent / "tool-common-analysis.py"
SPEC = importlib.util.spec_from_file_location("tool_common_analysis", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class P0GateTest(unittest.TestCase):
    def test_semantic_review_is_bound_to_findings_and_explicit_dispositions(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            findings = root / "findings.json"
            manifest = root / "run_manifest.yaml"
            findings.write_text(json.dumps({"findings": [{"id": "F-001"}],
                                            "unknowns": [{"shard": "a", "item": "问题"}]}), encoding="utf-8")
            self.assertTrue(MODULE.semantic_review_issues(findings, manifest, "run-1"))
            import yaml
            record = {"semantic_review": {"findings_sha256": MODULE.file_sha256(findings), "reviewer": "reviewer", "run_id": "run-1",
                      "items": [{"ref": "F-001", "status": "accepted", "evidence": "a.md:1", "decision": "依据已核实"},
                                {"ref": "unknown:0", "status": "blocked", "evidence": "b.md:2", "decision": "待确认"}]}}
            manifest.write_text(yaml.safe_dump(record), encoding="utf-8")
            self.assertTrue(MODULE.semantic_review_issues(findings, manifest, "run-1"))
            record["semantic_review"]["items"][1]["status"] = "accepted"
            record["semantic_review"]["items"][1]["decision"] = "依据已核实"
            manifest.write_text(yaml.safe_dump(record), encoding="utf-8")
            self.assertEqual(MODULE.semantic_review_issues(findings, manifest, "run-1"), [])
            record["semantic_review"]["items"][1]["decision"] = "按 needs_input 放行，不得臆造"
            manifest.write_text(yaml.safe_dump(record), encoding="utf-8")
            self.assertTrue(any("不能标 accepted" in item for item in MODULE.semantic_review_issues(findings, manifest, "run-1")))
            record["semantic_review"]["items"][1]["decision"] = "依据已核实"
            manifest.write_text(yaml.safe_dump(record), encoding="utf-8")
            self.assertTrue(MODULE.semantic_review_issues(findings, manifest, "run-2"))
            findings.write_text(findings.read_text(encoding="utf-8") + " ", encoding="utf-8")
            self.assertTrue(MODULE.semantic_review_issues(findings, manifest, "run-1"))

    def test_accepted_review_rejects_open_gap_and_unapplied_deletion(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = root / "module"
            arch = module / "contract"
            arch.mkdir(parents=True)
            (arch / "hld_flow.md").write_text("多家可碰时按座位号最小够牌者；同级两家都确认时如何裁决原文未写（缺口）\n", encoding="utf-8")
            (arch / "hld_proto.md").write_text("占位\n| `V-INFO-01` | 1285 | MsgVsPlayerInfo |\n", encoding="utf-8")
            findings = module / "findings.json"
            manifest = module / "run_manifest.yaml"
            plan = module / "fix_plan.md"
            findings.write_text(json.dumps({"findings": [{"id": "F-001"}, {"id": "F-006"}], "unknowns": []}), encoding="utf-8")
            plan.write_text("| ID | 原子 | 严重度 | 分片 | 证据 | 建议 |\n| F-006 | V-INFO-01 | P2 | proto | contract/hld_proto.md:2 | 从 1285 行删除 V-INFO-01 |\n", encoding="utf-8")
            review = {"semantic_review": {"findings_sha256": MODULE.file_sha256(findings), "reviewer": "reviewer", "run_id": "run-1",
                      "items": [
                          {"ref": "F-001", "status": "accepted", "evidence": "contract/hld_flow.md:1", "decision": "缺口已留下"},
                          {"ref": "F-006", "status": "accepted", "evidence": "contract/hld_proto.md:2", "decision": "1285 仍挂这张卡"},
                      ]}}
            manifest.write_text(yaml.safe_dump(review, allow_unicode=True), encoding="utf-8")
            problems = MODULE.semantic_review_issues(findings, manifest, "run-1", module_dir=module, fix_plan_path=plan)
            self.assertTrue(any("依据行仍登记缺口" in item and "F-001" in item for item in problems))
            self.assertTrue(any("修复清单要求删除" in item and "F-006" in item for item in problems))
            (arch / "hld_flow.md").write_text("同级竞争只登记缺口已删除的臆造句\n", encoding="utf-8")
            (arch / "hld_proto.md").write_text("占位\n| `R-OTHER-01` | 1281 | MsgGameConfig |\n", encoding="utf-8")
            review["semantic_review"]["items"][0]["decision"] = "臆造句已从该行删除"
            review["semantic_review"]["items"][1]["decision"] = "V-INFO-01 已不在 1285"
            manifest.write_text(yaml.safe_dump(review, allow_unicode=True), encoding="utf-8")
            self.assertEqual(MODULE.semantic_review_issues(findings, manifest, "run-1", module_dir=module, fix_plan_path=plan), [])

    def test_review_rejects_empty_evidence_or_decision(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            findings = root / "findings.json"
            manifest = root / "run_manifest.yaml"
            findings.write_text(json.dumps({"findings": [{"id": "F-1"}], "unknowns": []}), encoding="utf-8")
            import yaml
            manifest.write_text(yaml.safe_dump({"semantic_review": {"run_id": "r", "findings_sha256": MODULE.file_sha256(findings),
                "reviewer": "a", "items": [{"ref": "F-1", "status": "accepted", "evidence": "", "decision": ""}]}}), encoding="utf-8")
            self.assertTrue(MODULE.semantic_review_issues(findings, manifest, "r"))
    def _run(self, findings, allow_p0=False):
        issues: list[str] = []
        notes: list[str] = []
        MODULE.apply_p0_gate(findings, issues, notes, allow_p0)
        return issues, notes

    def test_missing_review_blocks_without_p0(self):
        blocking, notes = MODULE.review_gate(["语义裁定项未核对：F-001"], [{"id": "F-001", "severity": "P1"}])
        self.assertEqual(blocking, ["语义裁定项未核对：F-001"])
        self.assertEqual(notes, [])
        blocking, notes = MODULE.review_gate(["语义裁定项未核对：F-001"], [{"id": "F-001", "severity": "P0"}])
        self.assertEqual(blocking, ["语义裁定项未核对：F-001"])
        self.assertEqual(notes, [])

    def test_p0_blocks_by_default(self):
        issues, notes = self._run([{"id": "F-1", "severity": "P0"}])
        self.assertEqual(len(issues), 1)
        self.assertIn("F-1", issues[0])
        self.assertEqual(notes, [])

    def test_p1_p2_do_not_block(self):
        issues, notes = self._run([
            {"id": "F-1", "severity": "P1"},
            {"id": "F-2", "severity": "P2"},
        ])
        self.assertEqual(issues, [])
        self.assertEqual(notes, [])

    def test_allow_p0_debug_only_downgrades_to_note(self):
        issues, notes = self._run([{"id": "F-1", "severity": "P0"}], allow_p0=True)
        self.assertEqual(issues, [])
        self.assertIn("F-1", notes[0])
        self.assertIn("禁止收口", notes[0])


class MergeDedupTest(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for name in ("SPCE", "CHANGE"):
            override = patch.object(MODULE, name, Path(temp.name) / name)
            override.start()
            self.addCleanup(override.stop)

    def _merge(self, root, rows, shard_transform=None, finding_transform=None, allow_p0=False, before_merge=None, gate=True, semantic_review=False, before_check=None, strict_p0=False):
        project = root / "module"
        stage = project / "contract"
        stage.mkdir(parents=True)
        modules = []
        for shard in rows:
            (stage / (shard + ".md")).write_text("依据\n", encoding="utf-8")
            modules.append({"id": shard, "files": ["contract/" + shard + ".md"]})
        config = root / "config.yaml"
        config.write_text(yaml.safe_dump({"stages": {"contract": {
            "stage_dir": "contract", "shards": {"kind": "modules", "modules": modules},
            "checklist": ["核对"], "semantic_review": semantic_review}}}), encoding="utf-8")
        args = SimpleNamespace(stage="contract", module_dir=str(project), config=str(config),
                               layer_config="", code_root="", scope="full", gate=gate, allow_p0=allow_p0, strict_p0=strict_p0)
        self.assertEqual(MODULE.prepare(args), 0)
        runtime = stage / "runtime/analysis"
        units = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
        for unit in units["shards"]:
            shard = unit["id"]
            payload = {"shard": shard, "stage": "contract", "inputs_hash": unit["inputs_hash"],
                       "checked": ["核对"], "unknowns": [], "findings": rows[shard]}
            text = json.dumps(payload, ensure_ascii=False)
            if shard_transform:
                text = shard_transform(text)
            (runtime / "shards" / (shard + ".json")).write_text(text, encoding="utf-8")
        if before_merge:
            before_merge(runtime)
        merge_rc = MODULE.merge(args)
        findings_path = runtime / "findings.json"
        payload = json.loads(findings_path.read_text(encoding="utf-8"))
        if finding_transform:
            findings_path.write_text(finding_transform(json.dumps(payload, ensure_ascii=False)), encoding="utf-8")
        if before_check:
            before_check(project, findings_path)
        return payload, merge_rc, MODULE.check(args), (runtime / "check.md").read_text(encoding="utf-8")

    def test_mixed_generation_after_interrupted_report_or_plan_is_blocked(self):
        from unittest.mock import patch

        old = {"kind": "design", "severity": "P1", "evidence": "a.md:1",
               "detail": "旧问题", "fixable": True, "suggest": "旧修复"}
        for target in ("report.md", "fix_plan.md"):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as d:
                root = Path(d)

                def interrupt(project, _findings):
                    runtime = project / "contract/runtime/analysis"
                    shard = runtime / "shards/a.json"
                    data = json.loads(shard.read_text(encoding="utf-8"))
                    data["findings"][0].update(severity="P2", detail="新问题", suggest="新修复")
                    shard.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                    args = SimpleNamespace(stage="contract", module_dir=str(project), config=str(root / "config.yaml"),
                                           layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
                    original = MODULE.os.replace
                    interrupted = []

                    def fail_before_write(source, destination):
                        if Path(destination).name == target:
                            interrupted.append(target)
                            raise OSError("模拟中断")
                        return original(source, destination)

                    with patch.object(MODULE.os, "replace", fail_before_write):
                        with self.assertRaises(OSError):
                            MODULE.merge(args)
                    self.assertEqual(interrupted, [target])
                    self.assertNotEqual(MODULE.check(args), 0)

                self._merge(root, {"a": [old]}, before_check=interrupt)

    def test_interrupted_merge_after_top_level_units_change_blocks_old_findings(self):
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)

            def interrupt(project, findings):
                runtime = project / "contract/runtime/analysis"
                path = runtime / "units.yaml"
                units = yaml.safe_load(path.read_text(encoding="utf-8"))
                units["high_risk_only"] = not units["high_risk_only"]
                path.write_text(yaml.safe_dump(units, allow_unicode=True, sort_keys=False), encoding="utf-8")
                old_findings = findings.read_bytes()
                args = SimpleNamespace(stage="contract", module_dir=str(project), config=str(root / "config.yaml"),
                                       layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
                original = MODULE.os.replace

                def fail_before_report(source, destination):
                    if Path(destination).name == "report.md":
                        raise OSError("模拟中断")
                    return original(source, destination)

                with patch.object(MODULE.os, "replace", fail_before_report):
                    with self.assertRaises(OSError):
                        MODULE.merge(args)
                self.assertEqual(findings.read_bytes(), old_findings)
                self.assertNotEqual(MODULE.check(args), 0)
                self.assertIn("同代摘要", (runtime / "check.md").read_text(encoding="utf-8"))

            self._merge(root, {"a": []}, before_check=interrupt)

    def test_unchanged_generation_survives_interrupted_publication_and_retry(self):
        from unittest.mock import patch

        for name in ("units.yaml", "findings.json", "report.md", "fix_plan.md"):
            for after_write in (False, True):
                with self.subTest(name=name, after_write=after_write), tempfile.TemporaryDirectory() as d:
                    root = Path(d)

                    def interrupt(project, _findings):
                        args = SimpleNamespace(stage="contract", module_dir=str(project), config=str(root / "config.yaml"),
                                               layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
                        original = MODULE.os.replace
                        failed = False

                        def fail_once(source, destination):
                            nonlocal failed
                            if Path(destination).name == name and not failed:
                                failed = True
                                if after_write:
                                    original(source, destination)
                                raise OSError("模拟写入失败")
                            return original(source, destination)

                        with patch.object(MODULE.os, "replace", fail_once):
                            with self.assertRaises(OSError):
                                MODULE.merge(args)
                        self.assertTrue(failed)
                        self.assertEqual(MODULE.check(args), 0)
                        self.assertEqual(MODULE.merge(args), 0)
                        self.assertEqual(MODULE.check(args), 0)

                    _, _, rc, _ = self._merge(root, {"a": []}, before_check=interrupt)
                    self.assertEqual(rc, 0)

    def test_merge_does_not_overwrite_report_with_unknown_ownership(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            original = "用户保存的报告\n".encode("utf-8")

            def before_check(project, _findings):
                report = project / "contract/runtime/analysis/report.md"
                report.write_bytes(original)
                args = SimpleNamespace(stage="contract", module_dir=str(project), config=str(root / "config.yaml"),
                                       layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
                try:
                    rc = MODULE.merge(args)
                except (OSError, ValueError):
                    rc = 1
                self.assertEqual(report.read_bytes(), original)
                self.assertNotEqual(rc, 0)
                self.assertNotEqual(MODULE.check(args), 0)

            self._merge(root, {"a": []}, before_check=before_check)

    def test_check_rejects_modified_report_or_fix_plan(self):
        for name in ("report.md", "fix_plan.md"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as d:
                def tamper(project, _findings):
                    path = project / "contract/runtime/analysis" / name
                    path.write_text("用户替换的内容\n", encoding="utf-8")

                _, _, rc, _ = self._merge(Path(d), {"a": []}, before_check=tamper)
                self.assertNotEqual(rc, 0)

    def test_old_report_or_fix_plan_cannot_follow_new_findings(self):
        old = {"kind": "design", "severity": "P1", "evidence": "a.md:1",
               "detail": "旧问题", "fixable": True, "suggest": "旧修复"}
        for target in ("report.md", "fix_plan.md"):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as d:
                root = Path(d)

                def replace_with_old(project, findings):
                    runtime = findings.parent
                    old_bytes = (runtime / target).read_bytes()
                    shard = runtime / "shards/a.json"
                    data = json.loads(shard.read_text(encoding="utf-8"))
                    data["findings"][0].update(severity="P2", detail="新问题", suggest="新修复")
                    shard.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                    args = SimpleNamespace(stage="contract", module_dir=str(project), config=str(root / "config.yaml"),
                                           layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
                    self.assertEqual(MODULE.merge(args), 0)
                    self.assertNotEqual((runtime / target).read_bytes(), old_bytes)
                    (runtime / target).write_bytes(old_bytes)
                    self.assertNotEqual(MODULE.check(args), 0)

                self._merge(root, {"a": [old]}, before_check=replace_with_old)

    def test_legacy_without_digest_blocks_until_reports_are_moved(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)

            def legacy(project, findings):
                data = json.loads(findings.read_text(encoding="utf-8"))
                del data["output_sha256"]
                findings.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                before = findings.read_bytes()
                args = SimpleNamespace(stage="contract", module_dir=str(project), config=str(root / "config.yaml"),
                                       layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
                self.assertNotEqual(MODULE.check(args), 0)
                self.assertEqual(findings.read_bytes(), before)
                check = (project / "contract/runtime/analysis/check.md").read_text(encoding="utf-8")
                self.assertIn("先备份", check)
                self.assertNotEqual(MODULE.merge(args), 0)
                self.assertEqual(findings.read_bytes(), before)
                for name in ("findings.json", "report.md", "fix_plan.md"):
                    (findings.parent / name).rename(root / ("backup-" + name))
                self.assertEqual(MODULE.merge(args), 0)
                self.assertEqual(MODULE.check(args), 0)

            self._merge(root, {"a": []}, before_check=legacy)

    def test_merge_preserves_unknown_formal_outputs(self):
        for name in ("findings.json", "report.md", "fix_plan.md"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as d:
                root = Path(d)

                def preexisting(runtime):
                    (runtime / name).write_text("未知用户内容", encoding="utf-8")
                    before = {p: p.read_bytes() for p in (runtime / "units.yaml", runtime / name)}
                    args = SimpleNamespace(stage="contract", module_dir=str(root / "module"),
                                           config=str(root / "config.yaml"), layer_config="", code_root="", scope="full")
                    self.assertNotEqual(MODULE.merge(args), 0)
                    self.assertEqual({p: p.read_bytes() for p in before}, before)
                    (runtime / name).rename(root / ("backup-" + name))

                self._merge(root, {"a": []}, before_merge=preexisting)

    def test_merge_regenerates_tool_state_units_and_keeps_report_protection(self):
        # 方案 A：units/findings 是工具状态，可由 merge 重新生成；用户报告 report.md 才是保护对象。
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)

            def tamper(project, findings):
                runtime = findings.parent
                units = runtime / "units.yaml"
                units.write_bytes(units.read_bytes() + b"\n")
                args = SimpleNamespace(stage="contract", module_dir=str(project), config=str(root / "config.yaml"),
                                       layer_config="", code_root="", scope="full")
                self.assertEqual(MODULE.merge(args), 0)
                record = json.loads((runtime / "findings.json").read_text(encoding="utf-8"))["output_sha256"]
                self.assertEqual(record["units"], MODULE.file_sha256(runtime / "units.yaml"))
                self.assertEqual(MODULE.check(args), 0)

            self._merge(root, {"a": []}, before_check=tamper)

    def test_check_rejects_changed_report_configuration(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)

            def change_config(_project, _findings):
                config = root / "config.yaml"
                data = yaml.safe_load(config.read_text(encoding="utf-8"))
                data["stages"]["contract"]["report_title"] = "变更的判据"
                config.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")

            _, _, rc, report = self._merge(root, {"a": []}, before_check=change_config)
            self.assertNotEqual(rc, 0)
            self.assertIn("配置", report)

    def test_prepare_preserves_user_report_when_inputs_change(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            user_content = "用户保存的分析报告\n"

            def prepare_again(project, _findings):
                report = project / "contract/runtime/analysis/report.md"
                report.write_text(user_content, encoding="utf-8")
                (project / "contract/a.md").write_text("输入已变化\n", encoding="utf-8")
                args = SimpleNamespace(stage="contract", module_dir=str(project), config=str(root / "config.yaml"),
                                       layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
                MODULE.prepare(args)
                self.assertTrue(report.is_file())
                self.assertEqual(report.read_text(encoding="utf-8"), user_content)

            self._merge(root, {"a": []}, before_check=prepare_again)

    def test_prepare_preserves_all_existing_outputs_and_unknown_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)

            def prepare_again(project, _findings):
                runtime = project / "contract/runtime/analysis"
                contents = {name: ("用户内容：" + name).encode("utf-8")
                            for name in ("report.md", "findings.json", "fix_plan.md", "check.md", "自留.txt")}
                for name, data in contents.items():
                    (runtime / name).write_bytes(data)
                (project / "contract/a.md").write_text("输入已变化\n", encoding="utf-8")
                args = SimpleNamespace(stage="contract", module_dir=str(project), config=str(root / "config.yaml"),
                                       layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
                self.assertEqual(MODULE.prepare(args), 0)
                for name, data in contents.items():
                    self.assertEqual((runtime / name).read_bytes(), data)
                self.assertNotEqual(MODULE.check(args), 0)

            self._merge(root, {"a": []}, before_check=prepare_again)

    def test_prepare_preserves_old_reports_but_stale_shard_still_blocks(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)

            def prepare_again(project, _findings):
                runtime = project / "contract/runtime/analysis"
                names = ("report.md", "findings.json", "fix_plan.md")
                before = {name: (runtime / name).read_bytes() for name in names}
                (project / "contract/a.md").write_text("输入已变化\n", encoding="utf-8")
                args = SimpleNamespace(stage="contract", module_dir=str(project), config=str(root / "config.yaml"),
                                       layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
                self.assertEqual(MODULE.prepare(args), 0)
                self.assertEqual({name: (runtime / name).read_bytes() for name in names}, before)
                self.assertNotEqual(MODULE.check(args), 0)

            self._merge(root, {"a": []}, before_check=prepare_again)

    def test_permission_failure_before_publication_preserves_trusted_old_commit(self):
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)

            def interrupt(project, _findings):
                args = SimpleNamespace(stage="contract", module_dir=str(project), config=str(root / "config.yaml"),
                                       layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
                runtime = project / "contract/runtime/analysis"
                before = {name: (runtime / name).read_bytes() for name in ("units.yaml", "findings.json", "report.md", "fix_plan.md")}
                with patch.object(MODULE.tempfile, "NamedTemporaryFile", side_effect=PermissionError("模拟拒绝写入")):
                    with self.assertRaises(PermissionError):
                        MODULE.merge(args)
                self.assertEqual({name: (runtime / name).read_bytes() for name in before}, before)
                self.assertEqual(MODULE.check(args), 0)

            self._merge(root, {"a": []}, before_check=interrupt)

    def test_process_crash_after_unchanged_units_keeps_trusted_old_commit(self):
        import os
        import subprocess
        import sys

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)

            def crash(project, _findings):
                script = """
import importlib.util, os, pathlib, sys
from types import SimpleNamespace
script, project, config, temp = sys.argv[1:]
sys.path.insert(0, str(pathlib.Path(script).parent))
spec = importlib.util.spec_from_file_location('analysis_child', script)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.SPCE = pathlib.Path(temp) / 'no-spce'
module.CHANGE = pathlib.Path(temp) / 'no-change'
original = os.replace
def crash_after_units(source, destination):
    result = original(source, destination)
    if pathlib.Path(destination).name == 'units.yaml':
        os._exit(91)
    return result
os.replace = crash_after_units
module.merge(SimpleNamespace(stage='contract', module_dir=project, config=config,
    layer_config='', code_root='', scope='full', gate=True, allow_p0=False))
"""
                env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
                result = subprocess.run([sys.executable, "-c", script, str(SCRIPT), str(project),
                                         str(root / "config.yaml"), str(root)], env=env,
                                        capture_output=True, timeout=30)
                self.assertEqual(result.returncode, 91, result.stderr.decode(errors="replace"))
                args = SimpleNamespace(stage="contract", module_dir=str(project), config=str(root / "config.yaml"),
                                       layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
                self.assertEqual(MODULE.check(args), 0)

            self._merge(root, {"a": []}, before_check=crash)

    def test_foreign_report_present_at_merge_is_refused_and_preserved(self):
        # 方案 A：merge 进入时若 report 已是外部内容，必须拒绝覆盖并保留。
        # 已知边界：非协作进程恰好在最后一次检查与 os.replace 之间写入的瞬时窗口，
        # 跨平台文件系统无法原子保证，不在本方案承诺范围内。
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            user_content = "并发用户报告\n"

            def before_check(project, _findings):
                args = SimpleNamespace(stage="contract", module_dir=str(project), config=str(root / "config.yaml"),
                                       layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
                report = project / "contract/runtime/analysis/report.md"
                report.write_text(user_content, encoding="utf-8")
                try:
                    rc = MODULE.merge(args)
                except (OSError, ValueError):
                    rc = 1
                self.assertEqual(report.read_text(encoding="utf-8"), user_content)
                self.assertNotEqual(rc, 0)
                self.assertNotEqual(MODULE.check(args), 0)

            self._merge(root, {"a": []}, before_check=before_check)

    def test_duplicate_severity_order_and_source_evidence(self):
        for first, second in (("P1", "P0"), ("P0", "P1"), ("P2", "P1")):
            for across_shards in (False, True):
                with self.subTest(first=first, second=second, across_shards=across_shards), tempfile.TemporaryDirectory() as d:
                    one = {"atom_id": "A", "kind": "design", "severity": first,
                           "evidence": ["common.md:1", "first.md:2"], "detail": "问题", "suggest": "方案甲"}
                    two = {"atom_id": "A", "kind": "design", "severity": second,
                           "evidence": ["common.md:1", "second.md:3"], "detail": "问题", "suggest": "方案甲"}
                    rows = {"a": [one], "b": [two]} if across_shards else {"a": [one, two]}
                    payload, merge_rc, rc, check = self._merge(Path(d), rows)
                    self.assertEqual(len(payload["findings"]), 1)
                    finding = payload["findings"][0]
                    expected = "P0" if "P0" in (first, second) else "P1"
                    self.assertEqual(finding["severity"], expected)
                    self.assertEqual(payload["summary"][expected.lower()], 1)
                    self.assertEqual(set(finding["evidence_all"]), {"common.md:1", "first.md:2", "second.md:3"})
                    self.assertEqual([s["finding"] for s in finding["sources"]], [one, two])
                    self.assertEqual([s["shard"] for s in finding["sources"]], ["a", "b" if across_shards else "a"])
                    self.assertEqual(merge_rc, 1 if expected == "P0" else 0)
                    self.assertEqual(rc, 1 if expected == "P0" else 0)
                    if expected == "P0":
                        self.assertIn("仍有 P0", check)

    def test_different_existing_keys_are_not_combined(self):
        with tempfile.TemporaryDirectory() as d:
            base = {"atom_id": "A", "kind": "design", "severity": "P1",
                    "evidence": "common.md:1", "detail": "问题"}
            rows = {"a": [base, dict(base, atom_id="B"), dict(base, kind="code"),
                          dict(base, evidence="common.md:2"), dict(base, detail="另一问题")]}
            payload, merge_rc, rc, _ = self._merge(Path(d), rows)
            self.assertEqual(len(payload["findings"]), 5)
            self.assertEqual(merge_rc, 0)
            self.assertEqual(rc, 0)

    def test_invalid_or_conflicting_severity_blocks_without_downgrade(self):
        base = {"kind": "design", "evidence": "common.md:1", "detail": "问题"}
        for severity in ("p0", "P9", "", None, 0):
            for raw in (dict(base, severity=severity), dict(base, severity=severity, priority="P1")):
                with self.subTest(raw=raw), tempfile.TemporaryDirectory() as d:
                    payload, merge_rc, rc, check = self._merge(Path(d), {"a": [raw]})
                    self.assertNotEqual(merge_rc, 0)
                    self.assertNotEqual(rc, 0)
                    self.assertIn("severity", check)
                    self.assertNotEqual(payload["summary"]["p2"], 1)
        with tempfile.TemporaryDirectory() as d:
            _, merge_rc, rc, check = self._merge(Path(d), {"a": [base]})
            self.assertNotEqual(merge_rc, 0)
            self.assertNotEqual(rc, 0)
            self.assertIn("severity", check)
        with tempfile.TemporaryDirectory() as d:
            _, merge_rc, rc, check = self._merge(Path(d), {"a": [dict(base, severity="P0", priority="P1")]})
            self.assertNotEqual(merge_rc, 0)
            self.assertNotEqual(rc, 0)
            self.assertIn("severity", check)

    def test_legal_severity_aliases_and_matching_priority(self):
        for raw, expected in (({"severity": "P1"}, "P1"), ({"priority": "high"}, "P1"),
                              ({"severity": "P1", "priority": "major"}, "P1"),
                              ({"severity": "P3"}, "P2")):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as d:
                finding = dict(raw, kind="design", evidence="common.md:1", detail="问题")
                payload, merge_rc, rc, _ = self._merge(Path(d), {"a": [finding]})
                self.assertEqual((merge_rc, rc, payload["findings"][0]["severity"]), (0, 0, expected))

    def test_conflicting_fix_decisions_are_not_dispatched(self):
        base = {"kind": "design", "severity": "P1", "evidence": "common.md:1", "detail": "问题"}
        for changes, field in (([{"fixable": True}, {"fixable": False}], "fixable"),):
            for reverse in (False, True):
                with self.subTest(field=field, reverse=reverse), tempfile.TemporaryDirectory() as d:
                    decisions = list(reversed(changes)) if reverse else changes
                    rows = {"a": [dict(base, **item) for item in decisions]}
                    payload, merge_rc, rc, check = self._merge(Path(d), rows)
                    finding = payload["findings"][0]
                    self.assertFalse(finding["fixable"])
                    self.assertEqual(finding["suggest"], "")
                    self.assertIn(field, finding["conflicts"])
                    self.assertEqual([x["finding"] for x in finding["sources"]], rows["a"])
                    self.assertNotEqual(merge_rc, 0)
                    self.assertNotEqual(rc, 0)
                    self.assertIn("冲突", check)
                    self.assertEqual(MODULE.fix_group_lines([finding]), [])

    def test_duplicate_json_keys_are_rejected_in_shards_and_findings(self):
        base = {"kind": "design", "severity": "P1", "evidence": "common.md:1", "detail": "问题"}
        duplicate = lambda text: text.replace('"severity": "P1"', '"severity": "P0", "severity": "P1"', 1)
        for target in ("shard", "findings"):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as d:
                kwargs = {"shard_transform" if target == "shard" else "finding_transform": duplicate}
                _, merge_rc, rc, check = self._merge(Path(d), {"a": [base]}, **kwargs)
                if target == "shard":
                    self.assertNotEqual(merge_rc, 0)
                self.assertNotEqual(rc, 0)
                self.assertIn("重复", check)

    def test_shard_structure_rejects_duplicate_keys_even_when_values_match(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            subject = root / "source.md"
            subject.write_text("依据", encoding="utf-8")
            unit = {"id": "a", "inputs": [str(subject)], "shard_inputs": [str(subject)]}
            unit["inputs_hash"] = MODULE.current_inputs_hash(root, unit, ["核对"])
            raw = {"shard": "a", "stage": "contract", "inputs_hash": unit["inputs_hash"],
                   "checked": ["核对"], "unknowns": [], "findings": [
                       {"kind": "design", "severity": "P0", "evidence": "source.md:1", "detail": "问题"}]}
            path = root / "a.json"
            path.write_text(json.dumps(raw).replace('"severity": "P0"',
                                                   '"severity": "P0", "severity": "P0"'), encoding="utf-8")
            _, issues = MODULE.shard_structure_issues(root, path, unit, "contract", ["核对"])
            self.assertTrue(any("重复" in issue for issue in issues))

    def test_targeted_review_rejects_duplicate_keys_in_previous_shard(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            project = root / "module"
            runtime = project / "contract/runtime/analysis"
            stale = runtime / "shards/_stale"
            stale.mkdir(parents=True)
            (project / "change.yaml").write_text("{}\n", encoding="utf-8")
            previous = stale / "a.json"
            previous.write_text('{"shard":"a","stage":"contract","findings":[{"severity":"P0","severity":"P1"}]}', encoding="utf-8")
            (runtime / "units.yaml").write_text(yaml.safe_dump({"shards": [{"id": "a", "previous_output": str(previous)}],
                                                                 "stale": ["a"]}), encoding="utf-8")
            config = root / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"contract": {"stage_dir": "contract"}}}), encoding="utf-8")
            args = SimpleNamespace(stage="contract", module_dir=str(project), config=str(config), shard="a",
                                   plan=str(root / "missing-plan.json"), review=str(root / "missing-review.json"))
            from contextlib import redirect_stdout
            from io import StringIO
            output = StringIO()
            with redirect_stdout(output):
                self.assertNotEqual(MODULE.targeted(args), 0)
            self.assertIn("重复", output.getvalue())

    def test_targeted_review_rejects_duplicate_severity_in_new_findings(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            runtime = root / "module/contract/runtime/analysis"
            stale = runtime / "shards/_stale"
            stale.mkdir(parents=True)
            (root / "module/change.yaml").write_text("{}\n", encoding="utf-8")
            previous = stale / "a.json"
            previous.write_text('{"shard":"a","stage":"contract","findings":[]}', encoding="utf-8")
            (runtime / "units.yaml").write_text(yaml.safe_dump({"shards": [{"id": "a", "previous_output": str(previous)}],
                                                                 "stale": ["a"]}), encoding="utf-8")
            config = root / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"contract": {"stage_dir": "contract"}}}), encoding="utf-8")
            plan = root / "plan.json"
            plan.write_text('{}', encoding="utf-8")
            review = root / "review.json"
            review.write_text('{"new_findings":[{"severity":"P0","severity":"P1"}]}', encoding="utf-8")
            args = SimpleNamespace(stage="contract", module_dir=str(root / "module"), config=str(config), shard="a",
                                   plan=str(plan), review=str(review))
            from contextlib import redirect_stdout
            from io import StringIO
            output = StringIO()
            with redirect_stdout(output):
                self.assertNotEqual(MODULE.targeted(args), 0)
            self.assertIn("重复", output.getvalue())

    def test_three_sources_conflict_with_p0_remains_blocked(self):
        base = {"kind": "design", "evidence": "common.md:1", "detail": "问题", "fixable": True}
        rows = {"a": [dict(base, severity="P1", suggest="甲")],
                "b": [dict(base, severity="P0", suggest="乙")],
                "c": [dict(base, severity="P2", suggest="甲")]}
        with tempfile.TemporaryDirectory() as d:
            payload, merge_rc, rc, check = self._merge(Path(d), rows)
            finding = payload["findings"][0]
            self.assertEqual(finding["severity"], "P0")
            self.assertNotIn("pending_review", finding)
            self.assertTrue(finding["fixable"])
            self.assertEqual(len(finding["sources"]), 3)
            self.assertNotEqual(merge_rc, 0)
            self.assertNotEqual(rc, 0)
            self.assertIn("P0", check)

    def test_check_rejects_old_merge_that_lost_p0(self):
        base = {"kind": "design", "severity": "P0", "evidence": "common.md:1", "detail": "问题"}
        with tempfile.TemporaryDirectory() as d:
            _, merge_rc, rc, check = self._merge(Path(d), {"a": [base]},
                finding_transform=lambda text: text.replace('"severity": "P0"', '"severity": "P1"'))
            self.assertNotEqual(merge_rc, 0)
            self.assertNotEqual(rc, 0)
            self.assertIn("P0", check)
        with tempfile.TemporaryDirectory() as d:
            _, _, rc, _ = self._merge(Path(d), {"a": [base]}, allow_p0=True,
                finding_transform=lambda text: text.replace('"severity": "P0"', '"severity": "P1"'))
            self.assertNotEqual(rc, 0)

    def test_check_rejects_old_merge_that_hid_fix_conflict(self):
        base = {"kind": "design", "severity": "P1", "evidence": "common.md:1", "detail": "问题"}
        with tempfile.TemporaryDirectory() as d:
            def old_payload(text):
                payload = json.loads(text)
                payload["issues"] = []
                payload["findings"][0]["fixable"] = True
                payload["findings"][0]["suggest"] = "方案甲"
                payload["findings"][0].pop("conflicts", None)
                return json.dumps(payload, ensure_ascii=False)
            _, _, rc, check = self._merge(Path(d), {"a": [dict(base, fixable=True, suggest="方案甲"),
                                                               dict(base, fixable=True, suggest="方案乙")]},
                                         finding_transform=old_payload)
            self.assertNotEqual(rc, 0)
            self.assertIn("findings", check)

    def test_extra_file_cannot_impersonate_known_shard(self):
        base = {"kind": "design", "severity": "P1", "evidence": "common.md:1", "detail": "问题"}
        def add_extra(runtime):
            data = json.loads((runtime / "shards/a.json").read_text(encoding="utf-8"))
            data["findings"][0]["severity"] = "P0"
            (runtime / "shards/extra.json").write_text(json.dumps(data), encoding="utf-8")
        with tempfile.TemporaryDirectory() as d:
            _, merge_rc, check_rc, report = self._merge(Path(d), {"a": [base]}, before_merge=add_extra)
            self.assertNotEqual(merge_rc, 0)
            self.assertNotEqual(check_rc, 0)
            self.assertIn("extra.json", report)

    def test_snapshot_rejects_duplicate_keys_without_rewriting_plan(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            runtime = root / "module/contract/runtime/analysis"
            runtime.mkdir(parents=True)
            (root / "module/change.yaml").write_text("{}\n", encoding="utf-8")
            subject = root / "module/contract/source.md"
            subject.write_text("依据", encoding="utf-8")
            unit = {"id": "a", "inputs": [str(subject)], "shard_inputs": [str(subject)]}
            (runtime / "units.yaml").write_text(yaml.safe_dump({"shards": [unit], "checklist": [], "scope": "full"}), encoding="utf-8")
            config = root / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"contract": {"stage_dir": "contract"}}}), encoding="utf-8")
            plan = root / "plan.json"
            original = '{"candidate_files": ["%s"], "decision": "甲", "decision": "乙"}' % subject.as_posix()
            plan.write_text(original, encoding="utf-8")
            args = SimpleNamespace(stage="contract", module_dir=str(root / "module"), config=str(config), shard="a", plan=str(plan))
            from contextlib import redirect_stdout
            from io import StringIO
            output = StringIO()
            with redirect_stdout(output):
                rc = MODULE.targeted_snapshot(args)
            self.assertNotEqual(rc, 0)
            self.assertIn("重复", output.getvalue())
            self.assertEqual(plan.read_text(encoding="utf-8"), original)

    def test_malformed_shard_schema_fails_and_keeps_source(self):
        rows = {"a": [{"kind": "design", "severity": "p0", "evidence": "common.md:1", "detail": "问题"}]}
        for field, value in (("findings", [None, {"severity": "P0", "detail": "问题"}]), ("findings", {}),
                             ("findings", 42), ("unknowns", 42)):
            with self.subTest(field=field, value=value), tempfile.TemporaryDirectory() as d:
                def transform(text):
                    data = json.loads(text)
                    data[field] = value
                    return json.dumps(data)
                root = Path(d)
                _, merge_rc, rc, report = self._merge(root, rows, shard_transform=transform)
                self.assertNotEqual(merge_rc, 0)
                self.assertNotEqual(rc, 0)
                self.assertIn(field, report)
                shard = root / "module/contract/runtime/analysis/shards/a.json"
                self.assertEqual(json.loads(shard.read_text(encoding="utf-8"))[field], value)

    def test_malformed_report_schema_returns_fail(self):
        base = {"kind": "design", "severity": "P0", "evidence": "common.md:1", "detail": "问题"}
        for field, value in (("findings", [None]), ("findings", [{"severity": "P0"}]), ("findings", {}), ("summary", []), ("issues", 42),
                             ("summary", {"unknowns_open": "invalid"})):
            with self.subTest(field=field, value=value), tempfile.TemporaryDirectory() as d:
                def alter(text):
                    data = json.loads(text)
                    data[field] = value
                    return json.dumps(data)
                _, _, rc, report = self._merge(Path(d), {"a": [base]}, finding_transform=alter)
                self.assertNotEqual(rc, 0)
                self.assertIn(field, report)

    def test_check_compares_full_finding_and_sources(self):
        base = {"kind": "design", "severity": "P1", "evidence": "common.md:1", "detail": "问题", "suggest": "甲"}
        for change in ("missing", "severity", "sources", "evidence_all", "suggest", "extra"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as d:
                def alter(text):
                    data = json.loads(text)
                    finding = data["findings"][0]
                    if change == "missing": data["findings"] = []
                    elif change == "severity": finding["severity"] = "P2"
                    elif change == "sources": finding["sources"] = []
                    elif change == "evidence_all": finding["evidence_all"] = []
                    elif change == "suggest": finding["suggest"] = "乙"
                    else: data["findings"].append(dict(finding, detail="多余"))
                    return json.dumps(data, ensure_ascii=False)
                _, _, rc, report = self._merge(Path(d), {"a": [base]}, finding_transform=alter)
                self.assertNotEqual(rc, 0)
                self.assertIn("findings", report)

    def test_nonfixable_suggestions_do_not_create_repair_conflict(self):
        base = {"kind": "design", "severity": "P1", "evidence": "common.md:1", "detail": "问题", "fixable": False}
        with tempfile.TemporaryDirectory() as d:
            payload, merge_rc, check_rc, _ = self._merge(Path(d), {"a": [dict(base, suggest="甲"), dict(base, suggest="乙")]})
            self.assertEqual((merge_rc, check_rc), (0, 0))
            self.assertFalse(payload["findings"][0]["fixable"])
            self.assertEqual(len(payload["findings"][0]["sources"]), 2)

    def test_invalid_severity_report_keeps_original_shard(self):
        raw = {"severity": "p0", "kind": "design", "evidence": "common.md:1", "detail": "原始问题"}
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            payload, merge_rc, rc, report = self._merge(root, {"a": [raw]})
            shard = root / "module/contract/runtime/analysis/shards/a.json"
            self.assertEqual(json.loads(shard.read_text(encoding="utf-8"))["findings"], [raw])
            self.assertNotEqual(merge_rc, 0)
            self.assertNotEqual(rc, 0)
            self.assertIn("p0", report)
            self.assertTrue(any("p0" in item for item in payload["issues"]))

    def test_plan_and_report_non_object_schemas_fail_cleanly(self):
        base = {"severity": "P1", "detail": "问题", "evidence": "a.md:1"}
        with tempfile.TemporaryDirectory() as d:
            _, _, rc, report = self._merge(Path(d), {"a": [base]}, finding_transform=lambda _: "[]")
            self.assertNotEqual(rc, 0)
            self.assertIn("顶层", report)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            runtime = root / "module/contract/runtime/analysis"
            runtime.mkdir(parents=True)
            (runtime / "units.yaml").write_text(yaml.safe_dump({"shards": [{"id": "a"}]}), encoding="utf-8")
            config = root / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"contract": {"stage_dir": "contract"}}}), encoding="utf-8")
            plan = root / "plan.json"
            plan.write_text('[]', encoding="utf-8")
            args = SimpleNamespace(stage="contract", module_dir=str(root / "module"), config=str(config), shard="a", plan=str(plan))
            self.assertNotEqual(MODULE.targeted_snapshot(args), 0)
            self.assertEqual(plan.read_text(encoding="utf-8"), '[]')

    def test_unexpected_nested_shard_schema_fails_cleanly(self):
        base = {"severity": "P0", "detail": "问题", "evidence": "a.md:1"}
        for field in ("dependency_regions", "dependency_files"):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as d:
                def alter(text):
                    data = json.loads(text)
                    data[field] = 42
                    return json.dumps(data)
                _, merge_rc, rc, report = self._merge(Path(d), {"a": [base]}, shard_transform=alter)
                self.assertNotEqual(merge_rc, 0)
                self.assertNotEqual(rc, 0)
                self.assertIn(field, report)

    def test_malformed_targeted_plan_and_review_fail_cleanly(self):
        from contextlib import redirect_stdout
        from io import StringIO
        for bad_field in ("previous", "plan", "review"):
            with self.subTest(field=bad_field), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                runtime = root / "module/contract/runtime/analysis"
                stale = runtime / "shards/_stale"
                stale.mkdir(parents=True)
                (root / "module/change.yaml").write_text("{}\n", encoding="utf-8")
                previous = stale / "a.json"
                previous.write_text('[]' if bad_field == "previous" else '{"shard":"a","stage":"contract","findings":[]}', encoding="utf-8")
                (runtime / "units.yaml").write_text(yaml.safe_dump({"shards": [{"id": "a", "previous_output": str(previous)}], "stale": ["a"]}), encoding="utf-8")
                config = root / "config.yaml"
                config.write_text(yaml.safe_dump({"stages": {"contract": {"stage_dir": "contract"}}}), encoding="utf-8")
                plan, review = root / "plan.json", root / "review.json"
                plan.write_text('[]' if bad_field == "plan" else '{}', encoding="utf-8")
                review.write_text('[]' if bad_field == "review" else '{}', encoding="utf-8")
                args = SimpleNamespace(stage="contract", module_dir=str(root / "module"), config=str(config), shard="a", plan=str(plan), review=str(review))
                output = StringIO()
                with redirect_stdout(output):
                    self.assertNotEqual(MODULE.targeted(args), 0)
                self.assertIn("对象", output.getvalue())

    def test_reverse_units_order_same_finding_sources_and_evidence(self):
        base = {"kind": "design", "severity": "P1", "detail": "问题", "fixable": True, "suggest": "修复"}
        rows = {"z": [dict(base, evidence=["common.md:1", "z.md:2"])],
                "a": [dict(base, evidence=["common.md:1", "a.md:3"])]}
        with tempfile.TemporaryDirectory() as d:
            payload, merge_rc, check_rc, report = self._merge(Path(d), rows)
            self.assertEqual((merge_rc, check_rc), (0, 0), report)
            finding = payload["findings"][0]
            self.assertEqual([x["shard"] for x in finding["sources"]], ["a", "z"])
            self.assertEqual(finding["evidence_all"], ["common.md:1", "a.md:3", "z.md:2"])

    def test_different_suggestions_are_pending_not_semantic_conflict(self):
        base = {"kind": "design", "severity": "P1", "detail": "问题", "evidence": "a.md:1", "fixable": True}
        with tempfile.TemporaryDirectory() as d:
            payload, merge_rc, check_rc, report = self._merge(Path(d), {"a": [dict(base, suggest="修复甲"), dict(base, suggest="修复乙")]})
            finding = payload["findings"][0]
            self.assertNotIn("suggest", finding.get("conflicts", []))
            self.assertNotIn("pending_review", finding)
            self.assertTrue(finding["fixable"])
            self.assertEqual(finding["suggest"], "")
            self.assertEqual([x["finding"]["suggest"] for x in finding["sources"]], ["修复甲", "修复乙"])
            self.assertEqual(merge_rc, 0)
            self.assertEqual(check_rc, 0)

    def test_report_summary_and_unknowns_must_match_shards(self):
        raw = {"severity": "P1", "kind": "design", "detail": "问题", "evidence": "a.md:1"}
        for field in ("p0", "p1", "p2", "open_p0", "total", "shards", "reported_shards", "unknowns_total", "unknowns_open", "source_files_total", "source_files_checked", "source_map_total", "source_map_covered", "unknowns"):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as d:
                def add_unknown(text):
                    data = json.loads(text)
                    data["unknowns"] = [{"item": "待核对", "disposition": "needs_input", "reason": "缺事实"}]
                    return json.dumps(data, ensure_ascii=False)
                def alter(text):
                    data = json.loads(text)
                    if field == "unknowns": data["unknowns"] = []
                    else: data["summary"][field] = 999
                    return json.dumps(data, ensure_ascii=False)
                _, _, rc, report = self._merge(Path(d), {"a": [raw]}, shard_transform=add_unknown, finding_transform=alter)
                self.assertNotEqual(rc, 0)
                self.assertIn("unknowns" if field == "unknowns" else "summary", report)

    def test_malformed_shard_unknowns_and_report_issues_rejected(self):
        raw = {"severity": "P1", "detail": "问题", "evidence": "a.md:1"}
        for unknown in (42, {"item": "问题", "disposition": "invented", "reason": "依据"}):
            with self.subTest(unknown=unknown), tempfile.TemporaryDirectory() as d:
                def alter(text):
                    data = json.loads(text)
                    data["unknowns"] = [unknown]
                    return json.dumps(data, ensure_ascii=False)
                _, merge_rc, rc, report = self._merge(Path(d), {"a": [raw]}, shard_transform=alter)
                self.assertNotEqual(merge_rc, 0)
                self.assertNotEqual(rc, 0)
                self.assertIn("unknown", report)
        with tempfile.TemporaryDirectory() as d:
            def alter_report(text):
                data = json.loads(text)
                data["issues"] = [None]
                return json.dumps(data)
            _, _, rc, report = self._merge(Path(d), {"a": [raw]}, finding_transform=alter_report)
            self.assertNotEqual(rc, 0)
            self.assertIn("issues", report)

    def test_empty_unknown_text_is_not_accepted(self):
        raw = {"severity": "P1", "detail": "问题", "evidence": "a.md:1"}
        for unknown in ("", "   ", {}):
            with self.subTest(unknown=unknown), tempfile.TemporaryDirectory() as d:
                def alter(text):
                    data = json.loads(text)
                    data["unknowns"] = [unknown]
                    return json.dumps(data, ensure_ascii=False)
                _, merge_rc, rc, report = self._merge(Path(d), {"a": [raw]}, shard_transform=alter)
                self.assertNotEqual(merge_rc, 0)
                self.assertNotEqual(rc, 0)
                self.assertIn("unknown", report)

    def test_invalid_report_cannot_succeed_without_gate_flag(self):
        raw = {"severity": "P1", "detail": "问题", "evidence": "a.md:1"}
        with tempfile.TemporaryDirectory() as d:
            def alter(text):
                data = json.loads(text)
                data["summary"]["p1"] = 0
                return json.dumps(data)
            _, _, rc, report = self._merge(Path(d), {"a": [raw]}, finding_transform=alter, gate=False)
            self.assertNotEqual(rc, 0)
            self.assertIn("summary", report)

    def test_empty_units_cannot_make_empty_report_pass(self):
        raw = {"severity": "P1", "detail": "问题", "evidence": "a.md:1"}
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            def alter(text):
                runtime = root / "module/contract/runtime/analysis"
                (runtime / "units.yaml").write_text('{}', encoding="utf-8")
                data = json.loads(text)
                data["findings"] = []
                data["summary"].update(total=0, p1=0, shards=0, reported_shards=0)
                data["merge_hash"] = MODULE.compute_merge_hash([], runtime / "shards")
                return json.dumps(data)
            _, _, rc, report = self._merge(root, {"a": [raw]}, finding_transform=alter)
            self.assertNotEqual(rc, 0)
            self.assertIn("分片清单", report)

    def test_pending_suggestions_resolve_only_with_bound_semantic_review(self):
        raw = {"kind": "design", "severity": "P1", "detail": "问题", "evidence": "a.md:1", "fixable": True}
        rows = {"a": [dict(raw, suggest="甲"), dict(raw, suggest="乙")]}
        def receipt(project, findings_path, *, variant="valid"):
            start = project / "runtime/stage_runs/contract.start.json"
            start.parent.mkdir(parents=True)
            start.write_text(json.dumps({"run_id": "run-1"}), encoding="utf-8")
            review = {"run_id": "run-1", "findings_sha256": MODULE.file_sha256(findings_path), "reviewer": "审查者",
                      "items": [{"ref": "F-001", "status": "accepted", "evidence": "a.md:1", "decision": "已核对两份建议"}]}
            if variant == "hash": review["findings_sha256"] = "old"
            if variant == "run": review["run_id"] = "old"
            if variant == "evidence": review["items"][0]["evidence"] = ""
            if variant == "decision": review["items"][0]["decision"] = ""
            if variant == "ref": review["items"][0]["ref"] = "F-999"
            manifest = project / "contract/runtime/run_manifest.yaml"
            manifest.write_text(yaml.safe_dump({"semantic_review": review}, allow_unicode=True), encoding="utf-8")
        for variant in ("valid", "hash", "run", "evidence", "decision", "ref", "missing"):
            with self.subTest(variant=variant), tempfile.TemporaryDirectory() as d:
                cb = None if variant == "missing" else lambda p, f: receipt(p, f, variant=variant)
                payload, merge_rc, check_rc, report = self._merge(Path(d), rows, semantic_review=True, before_check=cb)
                self.assertEqual(merge_rc, 0)
                self.assertEqual(check_rc, 0 if variant == "valid" else 1, report)
                self.assertTrue(payload["findings"][0]["fixable"])
        with tempfile.TemporaryDirectory() as d:
            _, _, check_rc, report = self._merge(Path(d), rows, before_check=lambda p, f: receipt(p, f))
            self.assertEqual(check_rc, 0)
        with tempfile.TemporaryDirectory() as d:
            p0_rows = {"a": [dict(rows["a"][0], severity="P0"), rows["a"][1]]}
            _, _, check_rc, report = self._merge(Path(d), p0_rows, semantic_review=True, before_check=lambda p, f: receipt(p, f))
            self.assertNotEqual(check_rc, 0)
            self.assertIn("P0", report)
        with tempfile.TemporaryDirectory() as d:
            p0_rows = {"a": [dict(rows["a"][0], severity="P0"), rows["a"][1]]}
            _, _, check_rc, report = self._merge(Path(d), p0_rows, semantic_review=True, allow_p0=True, before_check=lambda p, f: receipt(p, f))
            self.assertEqual(check_rc, 0)
            self.assertIn("P0", report)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self._merge(root, rows, semantic_review=True, before_check=lambda p, f: receipt(p, f))
            args = SimpleNamespace(stage="contract", module_dir=str(root / "module"), config=str(root / "config.yaml"),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
            self.assertEqual(MODULE.merge(args), 0)
            fix_plan = (root / "module/contract/runtime/analysis/fix_plan.md").read_text(encoding="utf-8")
            self.assertIn("F-001", fix_plan)
            self.assertIn("sources", fix_plan)
            self.assertNotIn("无可修项", fix_plan)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            def malformed(p, findings_path):
                receipt(p, findings_path)
                start = p / "runtime/stage_runs/contract.start.json"
                start.write_text('{"run_id":"run-1","run_id":"run-2"}', encoding="utf-8")
            _, _, rc, report = self._merge(root, rows, semantic_review=True, before_check=malformed)
            self.assertNotEqual(rc, 0)
            self.assertIn("重复", report)

    def test_pending_review_does_not_suppress_unrelated_report_issues(self):
        raw = {"severity": "P1", "kind": "design", "detail": "问题", "evidence": "a.md:1", "fixable": True}
        rows = {"a": [dict(raw, suggest="甲"), dict(raw, suggest="乙")]}
        def alter(text):
            data = json.loads(text)
            data["issues"].append("同键修复建议不同，待裁定：额外错误")
            return json.dumps(data, ensure_ascii=False)
        def review(project, findings_path):
            start = project / "runtime/stage_runs/contract.start.json"
            start.parent.mkdir(parents=True)
            start.write_text('{"run_id":"r"}', encoding="utf-8")
            data = {"run_id": "r", "findings_sha256": MODULE.file_sha256(findings_path), "reviewer": "审查者",
                    "items": [{"ref": "F-001", "status": "accepted", "evidence": "a.md:1", "decision": "已核对"}]}
            (project / "contract/runtime/run_manifest.yaml").write_text(yaml.safe_dump({"semantic_review": data}, allow_unicode=True), encoding="utf-8")
        with tempfile.TemporaryDirectory() as d:
            _, _, rc, report = self._merge(Path(d), rows, finding_transform=alter, semantic_review=True, before_check=review)
            self.assertNotEqual(rc, 0)
            self.assertIn("额外错误", report)

    def test_invalid_finding_fields_block_before_normalization(self):
        base = {"kind": "design", "severity": "P1", "detail": "问题", "evidence": "a.md:1"}
        cases = (("kind", "typo"), ("type", "typo"), ("fixable", "maybe"), ("fixable", 3),
                 ("evidence", "无效依据"), ("evidence", ["a.md:1", 42]), ("evidence", None), ("suggest", {"x": 1}))
        for field, value in cases:
            with self.subTest(field=field, value=value), tempfile.TemporaryDirectory() as d:
                raw = dict(base, **{field: value})
                if field == "type": raw.pop("kind")
                root = Path(d)
                payload, merge_rc, check_rc, report = self._merge(root, {"a": [raw]})
                self.assertNotEqual(merge_rc, 0)
                self.assertNotEqual(check_rc, 0)
                self.assertIn(field, report)
                self.assertEqual(payload["findings"], [])
                source = root / "module/contract/runtime/analysis/shards/a.json"
                self.assertEqual(json.loads(source.read_text(encoding="utf-8"))["findings"], [raw])
        raw = {"severity": "P0", "kind": "bad", "detail": "问题", "evidence": "a.md:1"}
        with tempfile.TemporaryDirectory() as d:
            _, merge_rc, check_rc, report = self._merge(Path(d), {"a": [raw]}, allow_p0=True)
            self.assertNotEqual(merge_rc, 0)
            self.assertNotEqual(check_rc, 0)
            self.assertIn("kind", report)

    def test_conflicting_kind_alias_and_invalid_unknown_fields_fail(self):
        base = {"kind": "design", "type": "code", "severity": "P1", "detail": "问题", "evidence": "a.md:1"}
        with tempfile.TemporaryDirectory() as d:
            _, merge_rc, rc, report = self._merge(Path(d), {"a": [base]})
            self.assertNotEqual(merge_rc, 0)
            self.assertNotEqual(rc, 0)
            self.assertIn("kind", report)
        for field, value in (("reason", {"x": 1}), ("item", 0), ("disposition", None)):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as d:
                def alter(text):
                    data = json.loads(text)
                    unknown = {"item": "待核对", "disposition": "accepted", "reason": "依据"}
                    unknown[field] = value
                    data["unknowns"] = [unknown]
                    return json.dumps(data, ensure_ascii=False)
                payload, merge_rc, rc, report = self._merge(Path(d), {"a": [{"severity": "P1", "detail": "问题"}]}, shard_transform=alter)
                self.assertNotEqual(merge_rc, 0)
                self.assertNotEqual(rc, 0)
                self.assertIn("unknown", report)
                self.assertEqual(payload["unknowns"], [])

    def test_legal_aliases_remain_supported(self):
        for fixable in (True, False, "true", "false", "yes", "no", "1", "0", "y", "n"):
            with self.subTest(fixable=fixable), tempfile.TemporaryDirectory() as d:
                raw = {"type": "design", "priority": "high", "desc": "问题", "evidence": ["a.md:1", "b.md#Symbol"], "fixable": fixable}
                _, merge_rc, check_rc, report = self._merge(Path(d), {"a": [raw]})
                self.assertEqual((merge_rc, check_rc), (0, 0), report)

    def test_semantic_review_malformed_schema_returns_failure(self):
        raw = {"severity": "P1", "detail": "问题", "evidence": "a.md:1"}
        for field, value in (("findings", [None]), ("unknowns", 42)):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as d:
                def alter(text):
                    data = json.loads(text)
                    data[field] = value
                    return json.dumps(data)
                _, _, rc, report = self._merge(Path(d), {"a": [raw]}, semantic_review=True, finding_transform=alter)
                self.assertNotEqual(rc, 0)
                self.assertIn(field, report)
        for review in ([1], {"items": [None]}, {"items": {"bad": 1}}, {"items": [{"ref": {}, "status": "accepted"}]}):
            with self.subTest(review=review), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                findings = root / "findings.json"
                findings.write_text(json.dumps({"findings": [{"id": "F-001"}], "unknowns": []}), encoding="utf-8")
                manifest = root / "manifest.yaml"
                manifest.write_text(yaml.safe_dump({"semantic_review": review}), encoding="utf-8")
                self.assertTrue(MODULE.semantic_review_issues(findings, manifest, "run-1"))

    def test_semantic_review_rejects_duplicate_yaml_keys(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            findings = root / "findings.json"
            findings.write_text(json.dumps({"findings": [{"id": "F-001"}], "unknowns": []}), encoding="utf-8")
            manifest = root / "manifest.yaml"
            text = ("semantic_review:\n  run_id: r\n  findings_sha256: %s\n  reviewer: reviewer\n"
                    "  items:\n    - ref: F-001\n      status: blocked\n      status: accepted\n"
                    "      evidence: a.md:1\n      decision: 已核对\n") % MODULE.file_sha256(findings)
            manifest.write_text(text, encoding="utf-8")
            self.assertTrue(MODULE.semantic_review_issues(findings, manifest, "r"))
            manifest.write_text("semantic_review: {}\nsemantic_review: {}\n", encoding="utf-8")
            self.assertTrue(MODULE.semantic_review_issues(findings, manifest, "r"))

    def test_debug_p0_is_explicit_and_other_failures_still_block(self):
        raw = {"severity": "P0", "kind": "design", "detail": "问题", "evidence": "a.md:1"}
        with tempfile.TemporaryDirectory() as d:
            _, merge_rc, check_rc, report = self._merge(Path(d), {"a": [raw]}, allow_p0=True)
            self.assertNotEqual(merge_rc, 0)
            self.assertEqual(check_rc, 0)
            self.assertIn("仅调试，禁止收口", report)
        with tempfile.TemporaryDirectory() as d:
            def malformed(text):
                data = json.loads(text)
                data["summary"]["p0"] = 0
                return json.dumps(data)
            _, _, check_rc, report = self._merge(Path(d), {"a": [raw]}, allow_p0=True, finding_transform=malformed)
            self.assertNotEqual(check_rc, 0)
            self.assertIn("summary.p0", report)

    def test_resolved_suggestion_difference_retains_repair_intent(self):
        raw = {"severity": "P1", "kind": "design", "detail": "问题", "evidence": "a.md:1", "fixable": True}
        with tempfile.TemporaryDirectory() as d:
            payload, _, _, _ = self._merge(Path(d), {"a": [dict(raw, suggest="甲"), dict(raw, suggest="乙")]})
            finding = payload["findings"][0]
            self.assertNotIn("repair_required", finding)
            self.assertTrue(finding["fixable"])
            self.assertEqual([item["finding"]["suggest"] for item in finding["sources"]], ["甲", "乙"])

    def test_different_suggestions_do_not_block_or_choose_one(self):
        base = {"severity": "P1", "kind": "design", "detail": "问题", "evidence": "a.md:1", "fixable": True}
        for enabled in (False, True):
            with self.subTest(enabled=enabled), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                def receipt(project, findings):
                    start = project / "runtime/stage_runs/contract.start.json"
                    start.parent.mkdir(parents=True)
                    start.write_text('{"run_id":"r"}', encoding="utf-8")
                    review = {"run_id": "r", "findings_sha256": MODULE.file_sha256(findings), "reviewer": "人",
                              "items": [{"ref": "F-001", "status": "accepted", "decision": "已核对", "evidence": "a.md:1"}]}
                    (project / "contract/runtime/run_manifest.yaml").write_text(yaml.safe_dump({"semantic_review": review}, allow_unicode=True), encoding="utf-8")
                payload, merge_rc, rc, report = self._merge(root, {"a": [dict(base, suggest="甲"), dict(base, suggest="乙")]},
                    semantic_review=enabled, before_check=receipt if enabled else None)
                finding = payload["findings"][0]
                self.assertEqual((merge_rc, rc), (0, 0), report)
                self.assertNotIn("pending_review", finding)
                self.assertNotIn("repair_required", finding)
                self.assertTrue(finding["fixable"])
                self.assertEqual(finding["suggest"], "")
                self.assertEqual([s["finding"]["suggest"] for s in finding["sources"]], ["甲", "乙"])
                plan = (root / "module/contract/runtime/analysis/fix_plan.md").read_text(encoding="utf-8")
                self.assertIn("sources", plan)
                self.assertIn("F-001", plan)

    def test_fixable_conflict_is_safe_and_can_resolve_by_updating_source(self):
        base = {"severity": "P1", "kind": "design", "detail": "问题", "evidence": "a.md:1"}
        rows = {"a": [dict(base, fixable=True, suggest="甲"), dict(base, fixable=False, suggest="乙")]}
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            payload, merge_rc, rc, report = self._merge(root, rows)
            self.assertNotEqual(merge_rc, 0)
            self.assertNotEqual(rc, 0)
            self.assertFalse(payload["findings"][0]["fixable"])
            self.assertIn("人工", report)
            self.assertEqual([s["finding"] for s in payload["findings"][0]["sources"]], rows["a"])
            self.assertEqual(MODULE.fix_group_lines(payload["findings"]), [])
            shard = root / "module/contract/runtime/analysis/shards/a.json"
            data = json.loads(shard.read_text(encoding="utf-8"))
            data["findings"][1]["fixable"] = True
            shard.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            args = SimpleNamespace(stage="contract", module_dir=str(root / "module"), config=str(root / "config.yaml"),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False, strict_p0=False)
            self.assertEqual(MODULE.merge(args), 0)
            self.assertEqual(MODULE.check(args), 0)

    def test_strict_p0_overrides_allow_in_real_check(self):
        raw = {"severity": "P0", "kind": "design", "detail": "问题", "evidence": "a.md:1"}
        for strict in (False, True):
            with self.subTest(strict=strict), tempfile.TemporaryDirectory() as d:
                _, _, rc, report = self._merge(Path(d), {"a": [raw]}, allow_p0=True, strict_p0=strict)
                self.assertEqual(rc, 1 if strict else 0, report)
                self.assertIn("P0", report)


class AnalysisReportIntegrityTest(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for name in ("SPCE", "CHANGE"):
            override = patch.object(MODULE, name, Path(temp.name) / name)
            override.start()
            self.addCleanup(override.stop)

    def test_sample_p0_scope_change_is_blocked_and_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            _, runtime, args = self.setup_code(Path(d))
            output = runtime / "shards/a.json"
            sample = json.loads(output.read_text(encoding="utf-8"))
            sample["findings"] = [{"kind": "code", "severity": "P0", "evidence": "未落", "detail": "历史问题"}]
            output.write_text(json.dumps(sample, ensure_ascii=False), encoding="utf-8")
            args.scope = "full"
            before = output.read_bytes()
            (Path(d) / "code/src/game_demo/x.cpp").write_text("源码变化", encoding="utf-8")
            self.assertNotEqual(MODULE.prepare(args), 0)
            self.assertEqual(output.read_bytes(), before)

    def test_first_full_does_not_require_stage_run_record(self):
        with tempfile.TemporaryDirectory() as d:
            project, runtime, args = self.setup_code(Path(d))
            (runtime / "units.yaml").unlink()
            (runtime / "shards/a.json").unlink()
            args.scope = "full"
            self.assertEqual(MODULE.prepare(args), 0)

    def test_full_targeted_review_without_new_receipt_contract(self):
        with tempfile.TemporaryDirectory() as d:
            project, runtime, args = self.setup_code(Path(d))
            output = runtime / "shards/a.json"
            (runtime / "units.yaml").unlink()
            output.unlink()
            args.scope = "full"
            self.assertEqual(MODULE.prepare(args), 0)
            unit = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))["shards"][0]
            subject = project / "land-source/input.md"
            source = Path(d) / "code/src/game_demo/x.cpp"
            finding = {"kind": "code", "severity": "P1", "evidence": str(subject) + ":1", "detail": "待核实"}
            result = {"shard": "a", "stage": "land-source", "inputs_hash": unit["inputs_hash"], "checked": ["核对"],
                      "unknowns": [], "findings": [finding], "checked_files": [str(source)],
                      "source_map": [{"file": str(source), "status": "mapped", "dd_refs": ["blueprint/server/dd_data.md#Fixture"]}]}
            output.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(MODULE.merge(args), 0)
            self.assertEqual(MODULE.prepare(args), 0)
            args.shard = "a"
            self.assertEqual(MODULE.select_targeted(args), 0)
            unit = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))["shards"][0]
            args.plan, args.review = str(project / "plan.json"), str(project / "review.json")
            plan = {"scope": "核实", "symbols": ["接口"], "repairs": [{"requirement_id": "R-IF-01", "interface": "接口"}],
                    "candidate_files": [str(subject)], "finding_indexes": [0], "unknown_indexes": [],
                    "previous_sha256": MODULE.file_sha256(Path(unit["previous_output"]))}
            Path(args.plan).write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(MODULE.targeted_snapshot(args), 0)
            plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
            review = {"plan_sha256": MODULE.file_sha256(Path(args.plan)), "inputs_hash": plan["inputs_hash"],
                      "finding_decisions": [{"index": 0, "status": "resolved", "evidence": str(subject) + ":1"}],
                      "unknown_decisions": []}
            Path(args.review).write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(MODULE.targeted(args), 0)
            self.assertEqual(MODULE.merge(args), 0)
            args.gate = True
            self.assertEqual(MODULE.check(args), 0)

    def setup_code(self, root):
        project = root / "module"
        stage = project / "land-source"
        stage.mkdir(parents=True)
        (stage / "input.md").write_text("依据", encoding="utf-8")
        code = root / "code/src/game_demo"
        code.mkdir(parents=True)
        source = code / "x.cpp"
        source.write_text("source", encoding="utf-8")
        design = project / "blueprint/server/dd_data.md"
        design.parent.mkdir(parents=True)
        design.write_text("### Fixture\n", encoding="utf-8")
        (project / "change.yaml").write_text(yaml.safe_dump({"game_info": {"logic_series": "demo"}}), encoding="utf-8")
        config = root / "config.yaml"
        config.write_text(yaml.safe_dump({"stages": {"land-source": {
            "stage_dir": "land-source", "code": True, "shards": {"kind": "modules", "modules": [
                {"id": "a", "files": ["land-source/input.md"]}]}, "checklist": ["核对"]}}}), encoding="utf-8")
        args = SimpleNamespace(stage="land-source", module_dir=str(project), config=str(config),
                               layer_config="", code_root=str(root / "code"), scope="sample",
                               gate=False, allow_p0=False, strict_p0=False, shard="")
        self.assertEqual(MODULE.prepare(args), 0)
        runtime = stage / "runtime/analysis"
        units = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
        unit = units["shards"][0]
        result = {"shard": "a", "stage": "land-source", "inputs_hash": unit["inputs_hash"],
                  "checked": ["核对"], "unknowns": [], "findings": [], "checked_files": [str(source)],
                  "source_map": [{"file": str(source), "status": "mapped", "dd_refs": ["blueprint/server/dd_data.md#Fixture"]}]}
        (runtime / "shards/a.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(MODULE.merge(args), 0)
        self.assertEqual(MODULE.check(args), 0)
        return project, runtime, args

    def test_invalid_units_fail_all_commands_replace_pass_check_report(self):
        from contextlib import redirect_stdout
        from io import StringIO
        for text in ("shards: [", "shards:\n- null\n", "shards:\n- {id: a}\n- null\n",
                     "shards:\n- {id: a, inputs: [good, {bad: 1}]}\n", "shards:\n- {id: a}\nscope: [sample, full]\n"):
            for method in ("merge", "check", "check_shards"):
                with self.subTest(text=text, method=method), tempfile.TemporaryDirectory() as d:
                    _, runtime, args = self.setup_code(Path(d))
                    units = runtime / "units.yaml"
                    units.write_text(text, encoding="utf-8")
                    prior = (runtime / "check.md").read_text(encoding="utf-8")
                    self.assertIn("通过", prior)
                    stdout = StringIO()
                    with redirect_stdout(stdout):
                        rc = getattr(MODULE, method)(args)
                    self.assertNotEqual(rc, 0)
                    self.assertIn("分片清单", stdout.getvalue())
                    self.assertIn("失败", (runtime / "check.md").read_text(encoding="utf-8"))

    def test_code_report_metadata_and_source_map_cannot_be_forged(self):
        for field in ("scope", "stage", "module", "version", "source_map_missing", "source_map_modified", "source_map_mixed"):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as d:
                _, runtime, args = self.setup_code(Path(d))
                path = runtime / "findings.json"
                payload = json.loads(path.read_text(encoding="utf-8"))
                if field == "scope": payload["scope"] = "full"
                elif field == "stage": payload["stage"] = "contract"
                elif field == "module": payload["module"] = "other"
                elif field == "version": payload["version"] = True
                elif field == "source_map_missing": payload["source_map"] = []
                elif field == "source_map_modified": payload["source_map"][0]["reuse_basis"] = "Other"
                else: payload["source_map"].append("invalid")
                path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
                self.assertNotEqual(MODULE.check(args), 0)
                self.assertIn(field.split("_")[0] if not field.startswith("source_map") else "source_map",
                              (runtime / "check.md").read_text(encoding="utf-8"))

    def test_code_markdown_scope_cannot_contradict_units(self):
        with tempfile.TemporaryDirectory() as d:
            _, runtime, args = self.setup_code(Path(d))
            path = runtime / "report.md"
            path.write_text(path.read_text(encoding="utf-8").replace("- scope: sample", "- scope: full"), encoding="utf-8")
            self.assertNotEqual(MODULE.check(args), 0)
            self.assertIn("scope", (runtime / "check.md").read_text(encoding="utf-8"))

    def test_code_units_missing_scope_cannot_be_assumed_full(self):
        for method in ("merge", "check", "check_shards"):
            with self.subTest(method=method), tempfile.TemporaryDirectory() as d:
                _, runtime, args = self.setup_code(Path(d))
                path = runtime / "units.yaml"
                data = yaml.safe_load(path.read_text(encoding="utf-8"))
                data.pop("scope")
                path.write_text(yaml.safe_dump(data), encoding="utf-8")
                self.assertNotEqual(getattr(MODULE, method)(args), 0)
                self.assertIn("scope", (runtime / "check.md").read_text(encoding="utf-8"))

    def test_code_shard_source_map_mixed_refs_is_not_accepted(self):
        for value in ("abc", ["good", 42], {"wrong": 1}):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as d:
                _, runtime, args = self.setup_code(Path(d))
                shard = runtime / "shards/a.json"
                data = json.loads(shard.read_text(encoding="utf-8"))
                data["source_map"][0]["dd_refs"] = value
                shard.write_text(json.dumps(data), encoding="utf-8")
                self.assertNotEqual(MODULE.merge(args), 0)
                self.assertNotEqual(MODULE.check(args), 0)
                self.assertIn("dd_refs", (runtime / "check.md").read_text(encoding="utf-8"))

    def test_mixed_checked_files_rejected_without_stringifying(self):
        with tempfile.TemporaryDirectory() as d:
            _, runtime, args = self.setup_code(Path(d))
            shard = runtime / "shards/a.json"
            data = json.loads(shard.read_text(encoding="utf-8"))
            data["checked_files"].append({"invalid": "path"})
            shard.write_text(json.dumps(data), encoding="utf-8")
            self.assertNotEqual(MODULE.merge(args), 0)
            self.assertNotEqual(MODULE.check(args), 0)
            report = (runtime / "check.md").read_text(encoding="utf-8")
            self.assertIn("checked_files", report)
            self.assertIn("文本", report)

    def test_sample_cannot_be_relabelled_full_or_formal_gate(self):
        with tempfile.TemporaryDirectory() as d:
            _, runtime, args = self.setup_code(Path(d))
            args.gate = True
            self.assertNotEqual(MODULE.check(args), 0)
            args.gate = False
            self.assertEqual(MODULE.check(args), 0)
            args.gate = True
            args.strict_p0 = True
            self.assertNotEqual(MODULE.check(args), 0)
            self.assertIn("sample", (runtime / "check.md").read_text(encoding="utf-8"))
            args.strict_p0 = False
            args.scope = "full"
            shard = runtime / "shards/a.json"
            units = runtime / "units.yaml"
            shard_before, units_before = shard.read_bytes(), units.read_bytes()
            self.assertNotEqual(MODULE.prepare(args), 0)
            self.assertEqual(shard.read_bytes(), shard_before)
            self.assertEqual(units.read_bytes(), units_before)

    def test_old_scope_missing_cannot_be_assumed_full_during_prepare(self):
        with tempfile.TemporaryDirectory() as d:
            _, runtime, args = self.setup_code(Path(d))
            units = runtime / "units.yaml"
            doc = yaml.safe_load(units.read_text(encoding="utf-8"))
            doc.pop("scope")
            units.write_text(yaml.safe_dump(doc), encoding="utf-8")
            before = units.read_bytes()
            args.scope = "full"
            self.assertNotEqual(MODULE.prepare(args), 0)
            self.assertEqual(units.read_bytes(), before)

    def test_corrupt_units_are_handled_by_all_other_entrypoints(self):
        for method in ("prepare", "waves", "targeted_snapshot"):
            with self.subTest(method=method), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                _, runtime, args = self.setup_code(root)
                units = runtime / "units.yaml"
                units.write_text("shards: [", encoding="utf-8")
                plan = root / "plan.json"
                plan.write_text('{"candidate_files": []}', encoding="utf-8")
                args.plan = str(plan)
                args.shard = "a"
                self.assertNotEqual(getattr(MODULE, method)(args), 0)
                self.assertEqual(units.read_text(encoding="utf-8"), "shards: [")
                self.assertEqual(plan.read_text(encoding="utf-8"), '{"candidate_files": []}')

    def test_case_sensitive_order_is_shared_for_shards_and_source_map(self):
        from pathlib import PureWindowsPath
        names = ["a.json", "Z.json", "b.json"]
        paths = [PureWindowsPath("C:/analysis") / name for name in names]
        self.assertEqual([p.name for p in MODULE.sorted_shard_paths(paths)], sorted(names))
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            project = root / "module"
            (project / "land-source").mkdir(parents=True)
            for name in ("a", "Z"):
                (project / "land-source" / (name + ".md")).write_text(name, encoding="utf-8")
            code = root / "code/src/game_demo"
            code.mkdir(parents=True)
            source = code / "x.cpp"
            source.write_text("source", encoding="utf-8")
            design = project / "blueprint/server/dd_data.md"
            design.parent.mkdir(parents=True)
            design.write_text("### Fixture\n", encoding="utf-8")
            (project / "change.yaml").write_text(yaml.safe_dump({"game_info": {"logic_series": "demo"}}), encoding="utf-8")
            config = root / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"land-source": {"stage_dir": "land-source", "code": True,
                "shards": {"kind": "modules", "modules": [{"id": name, "files": ["land-source/" + name + ".md"]} for name in ("a", "Z")]},
                "checklist": ["核对"]}}}), encoding="utf-8")
            args = SimpleNamespace(stage="land-source", module_dir=str(project), config=str(config), layer_config="",
                                   code_root=str(root / "code"), scope="full", gate=True, strict_p0=True, allow_p0=False)
            self.assertEqual(MODULE.prepare(args), 0)
            runtime = project / "land-source/runtime/analysis"
            units = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
            for unit in units["shards"]:
                sid = unit["id"]
                item = {"shard": sid, "stage": "land-source", "inputs_hash": unit["inputs_hash"], "checked": ["核对"],
                         "unknowns": [], "findings": [], "checked_files": [str(source)],
                         "source_map": [{"file": str(source), "status": "mapped", "dd_refs": ["blueprint/server/dd_data.md#Fixture"], "reuse_basis": sid}]}
                (runtime / "shards" / (sid + ".json")).write_text(json.dumps(item), encoding="utf-8")
            self.assertEqual(MODULE.merge(args), 0)
            self.assertEqual(MODULE.check(args), 0)

    def test_orphan_archived_results_do_not_become_full(self):
        with tempfile.TemporaryDirectory() as d:
            _, runtime, args = self.setup_code(Path(d))
            archive = runtime / "shards/_stale"
            archive.mkdir()
            result = runtime / "shards/a.json"
            archived = archive / "a.json"
            archived.write_bytes(result.read_bytes())
            result.unlink()
            (runtime / "units.yaml").unlink()
            before = archived.read_bytes()
            args.scope = "full"
            self.assertNotEqual(MODULE.prepare(args), 0)
            self.assertEqual(archived.read_bytes(), before)
            self.assertFalse(result.exists())

    def test_scope_missing_other_stage_preserves_legacy_behavior(self):
        raw = {"severity": "P1", "kind": "design", "detail": "问题", "evidence": "a.md:1"}
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            def alter(runtime):
                units = runtime / "units.yaml"
                doc = yaml.safe_load(units.read_text(encoding="utf-8"))
                doc.pop("scope")
                units.write_text(yaml.safe_dump(doc), encoding="utf-8")
            _, _, rc, report = MergeDedupTest()._merge(root, {"a": [raw]}, before_merge=alter)
            self.assertEqual(rc, 0, report)

    def test_corrupt_units_cannot_hide_scope_with_duplicate_key(self):
        with tempfile.TemporaryDirectory() as d:
            _, runtime, args = self.setup_code(Path(d))
            path = runtime / "units.yaml"
            text = path.read_text(encoding="utf-8")
            path.write_text(text + "\nscope: full\n", encoding="utf-8")
            args.scope = "full"
            before = path.read_bytes()
            self.assertNotEqual(MODULE.prepare(args), 0)
            self.assertEqual(path.read_bytes(), before)

    def test_normal_full_run_keeps_full_across_reprepare(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            project = root / "module"
            (project / "contract").mkdir(parents=True)
            (project / "contract/a.md").write_text("依据", encoding="utf-8")
            config = root / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"contract": {"stage_dir": "contract",
                "shards": {"kind": "modules", "modules": [{"id": "a", "files": ["contract/a.md"]}]},
                "checklist": ["核对"]}}}), encoding="utf-8")
            args = SimpleNamespace(stage="contract", module_dir=str(project), config=str(config), layer_config="",
                                   code_root="", scope="full", gate=True, strict_p0=True, allow_p0=False)
            self.assertEqual(MODULE.prepare(args), 0)
            runtime = project / "contract/runtime/analysis"
            units = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
            unit = units["shards"][0]
            result = {"shard": "a", "stage": "contract", "inputs_hash": unit["inputs_hash"], "checked": ["核对"], "findings": [], "unknowns": []}
            (runtime / "shards/a.json").write_text(json.dumps(result), encoding="utf-8")
            self.assertEqual(MODULE.merge(args), 0)
            self.assertEqual(MODULE.check(args), 0)
            self.assertEqual(MODULE.prepare(args), 0)
            units = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
            self.assertEqual(units["scope"], "full")
            self.assertEqual(units["kept"], ["a"])

    def test_noncode_legacy_scope_is_not_code_gate_requirement(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            def remove_scope(runtime):
                units = runtime / "units.yaml"
                doc = yaml.safe_load(units.read_text(encoding="utf-8"))
                doc.pop("scope")
                units.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
            raw = {"severity": "P1", "kind": "design", "detail": "问题", "evidence": "a.md:1"}
            _, _, rc, report = MergeDedupTest()._merge(root, {"a": [raw]}, before_merge=remove_scope)
            self.assertEqual(rc, 0, report)

    def test_noncode_scope_change_after_merge_invalidates_binding(self):
        with tempfile.TemporaryDirectory() as d:
            def remove_scope(project, _findings):
                units = project / "contract/runtime/analysis/units.yaml"
                doc = yaml.safe_load(units.read_text(encoding="utf-8"))
                doc.pop("scope")
                units.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
            _, _, rc, report = MergeDedupTest()._merge(Path(d), {"a": []}, before_check=remove_scope)
            self.assertNotEqual(rc, 0)
            self.assertIn("同代摘要", report)

    def test_corrupt_units_select_and_targeted_fail_without_mutation(self):
        for method in ("select_targeted", "targeted"):
            with self.subTest(method=method), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                _, runtime, args = self.setup_code(root)
                units = runtime / "units.yaml"
                units.write_text("shards: [", encoding="utf-8")
                shard = runtime / "shards/a.json"
                original = shard.read_bytes()
                args.shard = "a"
                args.plan = str(root / "missing-plan.json")
                args.review = str(root / "missing-review.json")
                self.assertNotEqual(getattr(MODULE, method)(args), 0)
                self.assertEqual(shard.read_bytes(), original)
                self.assertEqual(units.read_text(encoding="utf-8"), "shards: [")


if __name__ == "__main__":
    unittest.main(verbosity=2)
