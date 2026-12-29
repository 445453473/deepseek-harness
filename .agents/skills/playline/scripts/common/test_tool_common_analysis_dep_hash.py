# -*- coding: utf-8 -*-
import importlib.util
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path

import yaml

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
_SPEC = importlib.util.spec_from_file_location("analysis", _HERE / "tool-common-analysis.py")
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


def _agent_review(module, args, shard, candidates, findings=()):
    analysis = module / "blueprint/runtime/analysis"
    args.shard = shard
    units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
    unit = next(row for row in units["shards"] if row["id"] == shard)
    output = Path(unit["output"])
    if output.exists():
        assert _MOD.select_targeted(args) == 0
        units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
        unit = next(row for row in units["shards"] if row["id"] == shard)
    assert not output.exists()
    args.plan = str(module / (shard + "-plan.json"))
    args.review = str(module / (shard + "-review.json"))
    plan = {"scope": "核对调用链", "symbols": ["接口"],
            "repairs": [{"requirement_id": "R-IF-01", "interface": "接口"}],
            "candidate_files": [str(path) for path in candidates],
            "finding_indexes": list(findings), "unknown_indexes": [], "impact_confirmed": True,
            "previous_sha256": _MOD.file_sha256(Path(unit["previous_output"]))}
    Path(args.plan).write_text(json.dumps(plan), encoding="utf-8")
    assert _MOD.targeted_snapshot(args) == 0
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    review = {"plan_sha256": _MOD.file_sha256(Path(args.plan)), "inputs_hash": plan["inputs_hash"],
              "finding_decisions": [{"index": index, "status": "retained", "evidence": str(candidates[-1]) + ":1"}
                                    for index in findings], "unknown_decisions": []}
    review["dependency_change_decisions"] = [{"file": path, **change, "status": "reviewed",
        "reason": "核对调用链", "evidence": path + ":1"}
        for path, change in _MOD.changed_declared_dependencies(module, unit).items()]
    Path(args.review).write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
    assert _MOD.targeted(args) == 0


def _first_snapshot(module, args, shard, files=()):
    args.shard = shard
    args.read_files = [str(x) for x in files]
    assert _MOD.initial_snapshot(args) == 0
    return _MOD.file_sha256(module / "blueprint/runtime/analysis/shards/_initial" / (shard + ".json"))


class DepHashTests(unittest.TestCase):
    def test_arch_declared_peer_changes_only_real_dependents(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            arch = root / "contract"
            arch.mkdir()
            first = arch / "hld_a.md"
            second = arch / "hld_b.md"
            first.write_text("接口甲\n", encoding="utf-8")
            second.write_text("接口乙\n", encoding="utf-8")
            shared = arch / "shared.md"
            shared.write_text("需求依据\n", encoding="utf-8")
            config = root / "config.yaml"
            catalog = root / "catalog.yaml"
            catalog.write_text(yaml.safe_dump({"modules": [{"type": "a", "output": "hld_a.md"},
                                                            {"type": "b", "output": "hld_b.md"}]}), encoding="utf-8")
            stage = {"stage_dir": "contract", "shards": {"kind": "catalog", "sources": [
                {"skill_dir": str(root), "yaml": "catalog.yaml"}]},
                "peer_glob": "contract/hld_*.md", "context": ["contract/shared.md"],
                "track_all_inputs": True, "dependency_scope": "declared", "checklist": ["检查"]}
            config.write_text(yaml.safe_dump({"stages": {"contract": stage}}), encoding="utf-8")
            args = SimpleNamespace(stage="contract", module_dir=str(root), config=str(config), layer_config="",
                                   code_root="", scope="full", gate=True, allow_p0=False)
            resolver = patch.object(_MOD, "resolve_skill_yaml", return_value=catalog)
            resolver.start()
            self.addCleanup(resolver.stop)
            self.assertEqual(_MOD.prepare(args), 0)
            folder = arch / "runtime/analysis"
            units = yaml.safe_load((folder / "units.yaml").read_text(encoding="utf-8"))
            for unit in units["shards"]:
                self.assertEqual(len(unit["shard_inputs"]), 1)
                self.assertIn(str(first.resolve()), unit["inputs"])
                self.assertIn(str(second.resolve()), unit["inputs"])
                result = {"shard": unit["id"], "stage": "contract", "inputs_hash": unit["inputs_hash"],
                          "checked": ["检查"], "dependency_files": unit["shard_inputs"] + ([str(shared)] if unit["id"] == "a" else []),
                          "dependency_regions": [], "unknowns": [], "findings": []}
                Path(unit["output"]).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(_MOD.merge(args), 0)
            second.write_text("接口乙变更\n", encoding="utf-8")
            self.assertEqual(_MOD.prepare(args), 0)
            units = yaml.safe_load((folder / "units.yaml").read_text(encoding="utf-8"))
            self.assertEqual(units["kept"], ["a"])
            self.assertEqual(units["stale"], ["b"])
            b = next(unit for unit in units["shards"] if unit["id"] == "b")
            result = {"shard": "b", "stage": "contract", "inputs_hash": b["inputs_hash"],
                      "checked": ["检查"], "dependency_files": b["shard_inputs"],
                      "dependency_regions": [], "unknowns": [], "findings": [],
                      "targeted_receipt": {"previous_sha256": _MOD.file_sha256(Path(b["previous_output"])), "plan_sha256": "test"}}
            Path(b["output"]).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(_MOD.merge(args), 0)
            shared.write_text("共享输入变化\n", encoding="utf-8")
            self.assertEqual(_MOD.prepare(args), 0)
            units = yaml.safe_load((folder / "units.yaml").read_text(encoding="utf-8"))
            self.assertEqual(units["stale"], [])
            self.assertEqual(units["kept"], ["a", "b"])
            changed = next(unit for unit in units["shards"] if unit["id"] == "a")
            self.assertIn(str(shared.resolve()), changed["dependency_changes"])

    def test_repository_context_is_injected(self):
        with tempfile.TemporaryDirectory() as d:
            raw = "frameworks/server/_common/naming.md"
            present, missing = _MOD.context_inputs(Path(d), {"context": [raw]})
            self.assertEqual(present, [raw])
            self.assertEqual(missing, [])
            resolved = _MOD.resolve_input(Path(d), raw)
            self.assertTrue(resolved.is_file())
            self.assertIn(str(resolved.resolve()),
                          _MOD.configured_inputs(Path(d), {}, {}, present))

    def test_prepare_keeps_invalid_existing_shard_for_format_repair(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d) / "module"
            server = module / "blueprint/server"
            server.mkdir(parents=True)
            subject = server / "dd_a.md"
            subject.write_text("当前详设", encoding="utf-8")
            config = Path(d) / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"blueprint": {
                "stage_dir": "blueprint", "shards": {"kind": "files", "source": "blueprint/server", "glob": "dd_*.md"},
                "track_all_inputs": True, "dependency_scope": "declared", "checklist": ["检查"]}}}), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", module_dir=str(module), config=str(config),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
            self.assertEqual(_MOD.prepare(args), 0)
            analysis = module / "blueprint/runtime/analysis"
            unit = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))["shards"][0]
            output = Path(unit["output"])
            result = {"shard": "dd_a", "stage": "blueprint", "inputs_hash": unit["inputs_hash"],
                      "checked": ["检查"], "dependency_files": [], "unknowns": [], "findings": []}
            output.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
            self.assertNotEqual(_MOD.prepare(args), 0)
            self.assertTrue(output.is_file())
            self.assertEqual(json.loads(output.read_text(encoding="utf-8")), result)
            self.assertFalse((analysis / "shards/_stale/dd_a.json").exists())
            subject.write_text("分析后已变化", encoding="utf-8")
            self.assertNotEqual(_MOD.prepare(args), 0)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8")), result)

    def test_shard_check_rejects_invalid_unknown_disposition(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d)
            subject = module / "subject.md"
            subject.write_text("文本", encoding="utf-8")
            output = module / "shard.json"
            unit = {"id": "s", "inputs": [str(subject)], "shard_inputs": [str(subject)],
                    "inputs_hash": _MOD.inputs_hash(module, [str(subject)], ["检查"]), "dependency_scope": "declared"}
            data = {"shard": "s", "stage": "blueprint", "inputs_hash": unit["inputs_hash"], "checked": ["检查"],
                    "dependency_files": [str(subject)], "unknowns": [{"item": "待确认", "disposition": "不确定", "reason": "缺依据"}], "findings": []}
            output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            _, issues = _MOD.shard_structure_issues(module, output, unit, "blueprint", ["检查"])
            self.assertTrue(any("unknown" in issue for issue in issues))

    def test_design_template_supplies_own_input_dependency(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d) / "module"
            server = module / "blueprint/server"
            server.mkdir(parents=True)
            (server / "dd_a.md").write_text("内容", encoding="utf-8")
            config = Path(d) / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"blueprint": {"stage_dir": "blueprint",
                "shards": {"kind": "files", "source": "blueprint/server", "glob": "dd_*.md"},
                "track_all_inputs": True, "dependency_scope": "declared", "checklist": ["检查"]}}}), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", module_dir=str(module), config=str(config),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
            self.assertEqual(_MOD.prepare(args), 0)
            analysis = module / "blueprint/runtime/analysis"
            unit = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))["shards"][0]
            template = json.loads((analysis / "shards/_template.json").read_text(encoding="utf-8"))
            self.assertEqual(template["dependency_files"], unit["shard_inputs"])

    def test_arch_shared_input_change_stales_shard_without_declared_dependencies(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = root / "module"
            stage = module / "contract"
            stage.mkdir(parents=True)
            (stage / "hld.md").write_text("主体", encoding="utf-8")
            context = stage / "context.md"
            context.write_text("初始", encoding="utf-8")
            cfg = root / "config.yaml"
            cfg.write_text(yaml.safe_dump({"stages": {"contract": {
                "stage_dir": "contract", "shards": {"kind": "modules", "modules": [
                    {"id": "hld", "files": ["contract/hld.md"]}]},
                "context": ["contract/context.md"], "checklist": ["检查"], "report_title": "测试"
            }}}), encoding="utf-8")
            args = SimpleNamespace(stage="contract", module_dir=str(module), config=str(cfg),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
            self.assertEqual(_MOD.prepare(args), 0)
            runtime = stage / "runtime/analysis"
            unit = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))["shards"][0]
            result = {"shard": "hld", "stage": "contract", "inputs_hash": unit["inputs_hash"],
                      "checked": ["检查"], "dependency_files": [], "unknowns": [], "findings": []}
            (runtime / "shards/hld.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(_MOD.merge(args), 0)
            self.assertEqual(_MOD.prepare(args), 0)
            self.assertEqual(yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))["kept"], ["hld"])
            context.write_text("变更", encoding="utf-8")
            self.assertNotEqual(_MOD.check(args), 0)
            self.assertEqual(_MOD.prepare(args), 0)
            self.assertEqual(yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))["stale"], ["hld"])

    def test_dependencies_include_evidence_and_checked_files(self):
        with tempfile.TemporaryDirectory() as d:
            md = Path(d)
            out = md / "shard.json"
            out.write_text(json.dumps({
                "checked_files": ["blueprint/server/dd_context.md"],
                "findings": [{"evidence": "blueprint/server/dd_data.md:42"}],
            }), encoding="utf-8")
            deps = _MOD.shard_dependencies(md, out, ["blueprint/server/dd_step_hu.md"])
            # 依赖 = subject + findings.evidence；checked_files 只是阅读记录，不参与失效判定
            self.assertEqual(sorted(deps), sorted([
                "blueprint/server/dd_data.md",
                "blueprint/server/dd_step_hu.md",
            ]))

    def test_joined_evidence_splits_into_files_not_one_blob(self):
        with tempfile.TemporaryDirectory() as d:
            md = Path(d)
            out = md / "shard.json"
            blob = "contract/hld_proto.md:259；contract/hld_proto.md:10-11, contract/hld_config.md:13"
            out.write_text(json.dumps({
                "findings": [{"evidence": blob}],
            }), encoding="utf-8")
            deps = _MOD.shard_dependencies(md, out, ["contract/hld_flow.md"])
            self.assertEqual(deps, [
                "contract/hld_config.md",
                "contract/hld_flow.md",
                "contract/hld_proto.md",
            ])
            self.assertNotIn(blob, deps)
            win = "E:/work/a.md:3；E:\\work\\b.md:4-6"
            out.write_text(json.dumps({"findings": [{"evidence": win}]}), encoding="utf-8")
            deps = _MOD.shard_dependencies(md, out, ["contract/hld_flow.md"])
            self.assertIn("E:/work/a.md", deps)
            self.assertIn("E:\\work\\b.md", deps)
            self.assertNotIn(win, deps)

    def test_evidence_change_changes_hash(self):
        with tempfile.TemporaryDirectory() as d:
            md = Path(d)
            core = md / "blueprint" / "server" / "dd_data.md"
            core.parent.mkdir(parents=True)
            core.write_text("a\n", encoding="utf-8")
            h1 = _MOD.inputs_hash(md, ["blueprint/server/dd_data.md"], ["x"])
            core.write_text("b\n", encoding="utf-8")
            h2 = _MOD.inputs_hash(md, ["blueprint/server/dd_data.md"], ["x"])
            self.assertNotEqual(h1, h2)

    def test_declared_dependencies_include_clean_cross_file_analysis(self):
        with tempfile.TemporaryDirectory() as d:
            md = Path(d)
            out = md / "shard.json"
            out.write_text(json.dumps({
                "dependency_files": ["blueprint/server/dd_context.md", "blueprint/server/dd_data.md"],
                "checked_files": ["blueprint/server/dd_unrelated.md"],
                "findings": [],
            }), encoding="utf-8")
            subject = "blueprint/server/dd_step_hu.md"
            context = "blueprint/server/dd_context.md"
            data = "blueprint/server/dd_data.md"
            deps = _MOD.shard_dependencies(md, out, [subject])
            self.assertEqual(deps, sorted([context, data, subject]))
            peers = [context, data, subject]
            out.write_text(json.dumps({
                "dependency_files": peers,
                "findings": [],
            }), encoding="utf-8")
            deps = _MOD.shard_dependencies(md, out, [subject], peer_files=peers)
            self.assertEqual(deps, sorted(peers))
            out.write_text(json.dumps({
                "dependency_files": peers,
                "findings": [{"evidence": data + ":1"}],
            }), encoding="utf-8")
            deps = _MOD.shard_dependencies(md, out, [subject], peer_files=peers)
            self.assertEqual(deps, sorted(peers))

    def test_uncited_peer_hld_change_does_not_stale_other_shards(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = root / "module"
            stage = module / "contract"
            stage.mkdir(parents=True)
            for name in ("hld_config.md", "hld_flow.md"):
                (stage / name).write_text(name + "\n", encoding="utf-8")
            cfg = root / "config.yaml"
            cfg.write_text(yaml.safe_dump({"stages": {"contract": {
                "stage_dir": "contract", "dependency_scope": "declared", "track_all_inputs": True,
                "peer_glob": "contract/hld_*.md",
                "shards": {"kind": "modules", "modules": [
                    {"id": "config", "files": ["contract/hld_config.md"]},
                    {"id": "flow", "files": ["contract/hld_flow.md"]},
                ]},
                "checklist": ["检查"], "report_title": "测试"
            }}}), encoding="utf-8")
            args = SimpleNamespace(stage="contract", module_dir=str(module), config=str(cfg),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
            self.assertEqual(_MOD.prepare(args), 0)
            runtime = stage / "runtime/analysis"
            units = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
            for item in units["shards"]:
                payload = {"shard": item["id"], "stage": "contract", "inputs_hash": item["inputs_hash"],
                           "checked": ["检查"], "unknowns": [], "findings": [],
                           "dependency_scope": "declared",
                           "dependency_files": ["contract/hld_config.md", "contract/hld_flow.md"]}
                (runtime / "shards" / (item["id"] + ".json")).write_text(
                    json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(_MOD.merge(args), 0)
            (stage / "hld_flow.md").write_text("流程已改\n", encoding="utf-8")
            self.assertEqual(_MOD.prepare(args), 0)
            again = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
            self.assertIn("config", again["kept"])
            self.assertIn("flow", again["stale"])

    def test_refreshing_shared_context_does_not_stale_every_arch_shard(self):
        """真值索引刷新、以及把整份输入抄进 dependency_files，都不能把其它片打成失效。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = root / "module"
            stage = module / "contract"
            (stage / "runtime").mkdir(parents=True)
            spec = module / "brief" / "stages"
            spec.mkdir(parents=True)
            (module / "brief" / "source_manifest.json").write_text('{"a": 1}\n', encoding="utf-8")
            (spec / "ST-003.md").write_text("定庄\n", encoding="utf-8")
            truth = stage / "runtime" / "truth_index.yaml"
            truth.write_text("k: 1\n", encoding="utf-8")
            for name in ("hld_config.md", "hld_flow.md", "hld_fan.md", "hld_define.md", "hld_proto.md"):
                (stage / name).write_text(name + "\n", encoding="utf-8")
            cfg = root / "config.yaml"
            cfg.write_text(yaml.safe_dump({"stages": {"contract": {
                "stage_dir": "contract", "dependency_scope": "declared", "track_all_inputs": True,
                "peer_glob": "contract/hld_*.md",
                "context": ["brief/source_manifest.json", "brief/stages",
                            "contract/runtime/truth_index.yaml"],
                "shards": {"kind": "modules", "modules": [
                    {"id": "config", "files": ["contract/hld_config.md"]},
                    {"id": "flow", "files": ["contract/hld_flow.md"]},
                    {"id": "fan", "files": ["contract/hld_fan.md"]},
                    {"id": "define", "files": ["contract/hld_define.md"]},
                    {"id": "proto", "files": ["contract/hld_proto.md"]},
                ]},
                "checklist": ["检查"], "report_title": "测试"
            }}}), encoding="utf-8")
            args = SimpleNamespace(stage="contract", module_dir=str(module), config=str(cfg),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
            with patch.object(_MOD, "resolve_layer_config", return_value=None):
                self.assertEqual(_MOD.prepare(args), 0)
                runtime = stage / "runtime/analysis"
                units = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
                dumped = [
                    "brief/source_manifest.json", "brief/stages", "brief/stages/ST-003.md",
                    "contract/runtime/truth_index.yaml",
                    "contract/hld_config.md", "contract/hld_flow.md", "contract/hld_fan.md",
                    "contract/hld_define.md", "contract/hld_proto.md",
                ]
                for item in units["shards"]:
                    payload = {"shard": item["id"], "stage": "contract", "inputs_hash": item["inputs_hash"],
                               "checked": ["检查"], "unknowns": [], "findings": [],
                               "dependency_files": dumped}
                    (runtime / "shards" / (item["id"] + ".json")).write_text(
                        json.dumps(payload, ensure_ascii=False), encoding="utf-8")
                truth.write_text("k: 2\n", encoding="utf-8")
                self.assertEqual(_MOD.prepare(args), 0)
                again = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
                self.assertEqual(again["stale"], [])
                self.assertEqual(set(again["kept"]), {"config", "flow", "fan", "define", "proto"})
                self.assertEqual(_MOD.merge(args), 0)
                (stage / "hld_flow.md").write_text("流程已改\n", encoding="utf-8")
                self.assertEqual(_MOD.prepare(args), 0)
                touched = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
                self.assertEqual(touched["stale"], ["flow"])
                self.assertEqual(set(touched["kept"]), {"config", "fan", "define", "proto"})

    def test_changed_declared_dependency_must_not_be_reused_even_with_recent_result(self):
        with tempfile.TemporaryDirectory() as d:
            md = Path(d)
            dependency = md / "dependency.md"
            dependency.write_text("before", encoding="utf-8")
            old_hash = _MOD.dependency_input_hash(md, ["dependency.md"], ["check"])
            dependency.write_text("after", encoding="utf-8")
            self.assertFalse(_MOD.dependencies_current(md, ["dependency.md"], ["check"], old_hash))

    def test_unrelated_file_change_does_not_invalidate_declared_dependencies(self):
        with tempfile.TemporaryDirectory() as d:
            md = Path(d)
            (md / "dependency.md").write_text("same", encoding="utf-8")
            other = md / "other.md"
            other.write_text("before", encoding="utf-8")
            old_hash = _MOD.dependency_input_hash(md, ["dependency.md"], ["check"])
            other.write_text("after", encoding="utf-8")
            self.assertTrue(_MOD.dependencies_current(md, ["dependency.md"], ["check"], old_hash))

    def test_declared_dependency_must_be_existing_input(self):
        with tempfile.TemporaryDirectory() as d:
            md = Path(d)
            (md / "a.md").write_text("a", encoding="utf-8")
            (md / "b.md").write_text("b", encoding="utf-8")
            self.assertEqual(_MOD.declared_dependency_issues(md, {"dependency_files": ["a.md"]}, ["a.md"]), [])
            self.assertTrue(_MOD.declared_dependency_issues(md, {"dependency_files": ["b.md"]}, ["a.md"]))
            self.assertTrue(_MOD.declared_dependency_issues(md, {"dependency_files": "a.md"}, ["a.md"]))
            self.assertEqual(_MOD.declared_dependency_issues(md, {}, ["a.md"]), [])
            folder = md / "inputs"
            folder.mkdir()
            (folder / "child.md").write_text("child", encoding="utf-8")
            self.assertEqual(_MOD.declared_dependency_issues(md, {"dependency_files": ["inputs/child.md"]}, ["inputs"]), [])

    def test_prepare_merge_and_check_track_cross_file_dependency(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = root / "module"
            server = module / "blueprint/server"
            server.mkdir(parents=True)
            (server / "dd_alpha.md").write_text("alpha", encoding="utf-8")
            (server / "dd_beta.md").write_text("beta", encoding="utf-8")
            cfg = root / "config.yaml"
            cfg.write_text(yaml.safe_dump({"stages": {"blueprint": {
                "stage_dir": "blueprint", "shards": {"kind": "files", "source": "blueprint/server", "glob": "dd_*.md"},
                "context": ["blueprint/server/dd_alpha.md", "blueprint/server/dd_beta.md"],
                "checklist": ["检查"], "report_title": "测试",
            }}}), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", module_dir=str(module), config=str(cfg), layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
            self.assertEqual(_MOD.prepare(args), 0)
            runtime = module / "blueprint/runtime/analysis"
            units = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
            for item in units["shards"]:
                path = runtime / "shards" / (item["id"] + ".json")
                payload = {"shard": item["id"], "stage": "blueprint", "inputs_hash": item["inputs_hash"],
                           "checked": ["检查"], "unknowns": [], "findings": [],
                           "dependency_files": ["blueprint/server/dd_beta.md"] if item["id"] == "dd_alpha" else []}
                path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(_MOD.merge(args), 0)
            self.assertEqual(_MOD.check(args), 0)
            unit_before = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
            self.assertEqual(_MOD.prepare(args), 0)
            unchanged = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
            self.assertEqual(set(unchanged["kept"]), {"dd_alpha", "dd_beta"})
            self.assertTrue(all(item.get("dependency_snapshot") for item in unit_before["shards"]))
            (server / "dd_beta.md").write_text("beta changed", encoding="utf-8")
            self.assertNotEqual(_MOD.check(args), 0)
            self.assertEqual(_MOD.prepare(args), 0)
            units = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
            self.assertEqual(set(units["stale"]), {"dd_alpha", "dd_beta"})
            self.assertEqual(_MOD.prepare(args), 0)
            units = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
            self.assertIn("dd_alpha", units["stale"])
            self.assertFalse((runtime / "shards/dd_alpha.json").exists())

    def test_all_injected_peer_files_are_dependencies_without_agent_declaration(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = root / "module"
            server = module / "blueprint/server"
            server.mkdir(parents=True)
            (server / "dd_alpha.md").write_text("alpha", encoding="utf-8")
            (server / "dd_beta.md").write_text("beta", encoding="utf-8")
            config = root / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"blueprint": {
                "stage_dir": "blueprint", "shards": {"kind": "files", "source": "blueprint/server", "glob": "dd_*.md"},
                "peer_glob": "blueprint/server/dd_*.md", "track_all_inputs": True,
                "checklist": ["检查"], "report_title": "测试"
            }}}), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", module_dir=str(module), config=str(config),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
            self.assertEqual(_MOD.prepare(args), 0)
            runtime = module / "blueprint/runtime/analysis"
            units = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))
            self.assertTrue(all(len(item["inputs"]) == 2 for item in units["shards"]))
            for item in units["shards"]:
                payload = {"shard": item["id"], "stage": "blueprint", "inputs_hash": item["inputs_hash"],
                           "checked": ["检查"], "dependency_files": [], "unknowns": [], "findings": []}
                (runtime / "shards" / (item["id"] + ".json")).write_text(json.dumps(payload), encoding="utf-8")
            self.assertEqual(_MOD.merge(args), 0)
            self.assertEqual(_MOD.prepare(args), 0)
            self.assertEqual(set(yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))["kept"]), {"dd_alpha", "dd_beta"})
            extra = server / "dd_gamma.md"
            extra.write_text("gamma", encoding="utf-8")
            self.assertNotEqual(_MOD.check(args), 0)
            extra.unlink()
            (server / "dd_beta.md").write_text("changed", encoding="utf-8")
            self.assertNotEqual(_MOD.check(args), 0)
            self.assertEqual(_MOD.prepare(args), 0)
            self.assertEqual(set(yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))["stale"]), {"dd_alpha", "dd_beta"})

    def test_directory_input_changed_during_analysis_rejects_merge(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = root / "module"
            server = module / "blueprint/server"
            server.mkdir(parents=True)
            (server / "dd_alpha.md").write_text("alpha", encoding="utf-8")
            stages = module / "brief/stages"
            stages.mkdir(parents=True)
            source = stages / "one.md"
            source.write_text("before", encoding="utf-8")
            config = root / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"blueprint": {
                "stage_dir": "blueprint", "shards": {"kind": "files", "source": "blueprint/server", "glob": "dd_*.md"},
                "context": ["brief/stages"], "track_all_inputs": True,
                "checklist": ["检查"], "report_title": "测试"
            }}}), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", module_dir=str(module), config=str(config),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
            self.assertEqual(_MOD.prepare(args), 0)
            runtime = module / "blueprint/runtime/analysis"
            item = yaml.safe_load((runtime / "units.yaml").read_text(encoding="utf-8"))["shards"][0]
            source.write_text("changed", encoding="utf-8")
            payload = {"shard": item["id"], "stage": "blueprint", "inputs_hash": item["inputs_hash"],
                       "checked": ["检查"], "dependency_files": [], "unknowns": [], "findings": []}
            (runtime / "shards/dd_alpha.json").write_text(json.dumps(payload), encoding="utf-8")
            self.assertNotEqual(_MOD.merge(args), 0)

    def test_cross_step_group_scope_and_stale_fallback(self):
        from stage_snapshot import content_hash
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            server = root / "blueprint/server"
            runtime = root / "blueprint/runtime"
            stage_runs = root / "runtime/stage_runs"
            server.mkdir(parents=True)
            runtime.mkdir(parents=True)
            stage_runs.mkdir(parents=True)
            files = [server / ("dd_step_%s.md" % name) for name in ("a", "b", "c")]
            for path in files:
                path.write_text(path.stem, encoding="utf-8")
            doc = {"version": 1, "files": [p.relative_to(root).as_posix() for p in files],
                   "groups": [[files[0].relative_to(root).as_posix(), files[1].relative_to(root).as_posix()]]}
            result = runtime / "cross_step_result.md"
            result.write_text("```json\n" + json.dumps(doc) + "\n```\n", encoding="utf-8")
            (stage_runs / "blueprint.start.json").write_text('{"run_id":"r"}', encoding="utf-8")
            artifacts = {str(p): content_hash(p) for p in [result, *files]}
            manifest = runtime / "run_manifest.yaml"
            manifest.write_text(yaml.safe_dump({"meta": {"run_id": "r"}, "artifacts": artifacts}), encoding="utf-8")
            inputs = [str(p) for p in files]
            graph, reason = _MOD.cross_step_groups(root, inputs)
            self.assertEqual(reason, "")
            tracked = _MOD.tracked_analysis_inputs(root, {"track_all_inputs": True}, inputs, [str(files[0])], graph)
            self.assertEqual(set(tracked), set(inputs[:2]))
            doc["groups"].append([files[1].relative_to(root).as_posix(), files[2].relative_to(root).as_posix()])
            result.write_text("```json\n" + json.dumps(doc) + "\n```\n", encoding="utf-8")
            artifacts[str(result)] = content_hash(result)
            manifest.write_text(yaml.safe_dump({"meta": {"run_id": "r"}, "artifacts": artifacts}), encoding="utf-8")
            graph, reason = _MOD.cross_step_groups(root, inputs)
            self.assertEqual(set(_MOD.tracked_analysis_inputs(root, {"track_all_inputs": True}, inputs, [str(files[0])], graph)), set(inputs))
            extra = server / "dd_context.md"
            extra.write_text("共享", encoding="utf-8")
            self.assertFalse(_MOD.cross_step_groups(root, inputs + [str(extra)])[0])
            extra.unlink()
            files[1].write_text("changed", encoding="utf-8")
            graph, reason = _MOD.cross_step_groups(root, inputs)
            self.assertTrue(graph)
            result.write_text(result.read_text(encoding="utf-8") + "变更", encoding="utf-8")
            graph, reason = _MOD.cross_step_groups(root, inputs)
            self.assertFalse(graph)
            self.assertTrue(reason)
            self.assertEqual(_MOD.tracked_analysis_inputs(root, {"track_all_inputs": True}, inputs, [str(files[0])], graph), inputs)

    def test_prepare_rechecks_only_related_steps_and_all_inputs_if_group_is_stale(self):
        from stage_snapshot import content_hash
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = root / "module"
            server = module / "blueprint/server"
            runtime = module / "blueprint/runtime"
            stage_runs = module / "runtime/stage_runs"
            server.mkdir(parents=True)
            runtime.mkdir(parents=True)
            stage_runs.mkdir(parents=True)
            files = [server / ("dd_step_%s.md" % name) for name in ("a", "b", "c")]
            for path in files:
                path.write_text(path.stem, encoding="utf-8")
            result = runtime / "cross_step_result.md"
            result.write_text("```json\n" + json.dumps({"version": 1,
                "files": [p.relative_to(module).as_posix() for p in files],
                "groups": [[p.relative_to(module).as_posix() for p in files[:2]]]}) + "\n```\n", encoding="utf-8")
            (stage_runs / "blueprint.start.json").write_text('{"run_id":"r"}', encoding="utf-8")
            manifest = runtime / "run_manifest.yaml"
            manifest.write_text(yaml.safe_dump({"meta": {"run_id": "r"},
                "artifacts": {str(p): content_hash(p) for p in [result, *files]}}), encoding="utf-8")
            config = root / "config.yaml"
            def config_text(context=None):
                return yaml.safe_dump({"stages": {"blueprint": {"stage_dir": "blueprint",
                    "shards": {"kind": "files", "source": "blueprint/server", "glob": "dd_*.md"},
                    "peer_glob": "blueprint/server/dd_*.md", "track_all_inputs": True,
                    "context": context or [], "checklist": ["检查"], "report_title": "测试"}}})
            config.write_text(config_text(), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", module_dir=str(module), config=str(config),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
            self.assertEqual(_MOD.prepare(args), 0)
            analysis = runtime / "analysis"
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            for item in units["shards"]:
                payload = {"shard": item["id"], "stage": "blueprint", "inputs_hash": item["inputs_hash"],
                           "checked": ["检查"], "dependency_files": [], "unknowns": [], "findings": []}
                (analysis / "shards" / (item["id"] + ".json")).write_text(json.dumps(payload), encoding="utf-8")
            self.assertEqual(_MOD.merge(args), 0)
            files[0].write_text("改动", encoding="utf-8")
            self.assertEqual(_MOD.prepare(args), 0)
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            self.assertEqual(set(units["stale"]), {"dd_step_a", "dd_step_b"})
            self.assertEqual(units["kept"], ["dd_step_c"])
            files[2].write_text("分析期间变化", encoding="utf-8")
            for item in units["shards"]:
                if item["id"] not in units["stale"]:
                    continue
                payload = {"shard": item["id"], "stage": "blueprint", "inputs_hash": item["inputs_hash"],
                           "checked": ["检查"], "dependency_files": [], "unknowns": [], "findings": [],
                           "targeted_receipt": {"previous_sha256": _MOD.file_sha256(Path(item["previous_output"])), "plan_sha256": "test"}}
                (analysis / "shards" / (item["id"] + ".json")).write_text(json.dumps(payload), encoding="utf-8")
            self.assertNotEqual(_MOD.merge(args), 0)
            files[2].write_text(files[2].stem, encoding="utf-8")
            for item in units["shards"]:
                if item["id"] not in units["stale"]:
                    continue
                payload = {"shard": item["id"], "stage": "blueprint", "inputs_hash": item["inputs_hash"],
                           "checked": ["检查"], "dependency_files": [], "unknowns": [], "findings": [],
                           "targeted_receipt": {"previous_sha256": _MOD.file_sha256(Path(item["previous_output"])), "plan_sha256": "test"}}
                (analysis / "shards" / (item["id"] + ".json")).write_text(json.dumps(payload), encoding="utf-8")
            self.assertEqual(_MOD.merge(args), 0)
            self.assertEqual(_MOD.check(args), 0)
            config.write_text(config_text(["absent-context.md"]), encoding="utf-8")
            self.assertNotEqual(_MOD.check(args), 0)
            config.write_text(config_text(), encoding="utf-8")
            result.write_text("结果变更", encoding="utf-8")
            self.assertEqual(_MOD.prepare(args), 0)
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            self.assertEqual(set(units["stale"]), {"dd_step_a", "dd_step_b", "dd_step_c"})

    def test_fix_groups_by_evidence_file(self):
        lines = _MOD.fix_group_lines([
            {"id": "F-1", "atom_id": "AT-1", "fixable": True, "evidence": "blueprint/server/dd_data.md:1"},
            {"id": "F-2", "atom_id": "AT-2", "fixable": True, "evidence": "blueprint/server/dd_data.md:5"},
        ])
        text = "\n".join(lines)
        self.assertIn("blueprint/server/dd_data.md", text)
        self.assertIn("F-1, F-2", text)

    def test_declared_scope_rechecks_only_subject_and_real_dependents(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = root / "module"
            server = module / "blueprint/server"
            server.mkdir(parents=True)
            for name in ("data", "config", "step_a", "step_b"):
                (server / ("dd_" + name + ".md")).write_text(name, encoding="utf-8")
            config = root / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"blueprint": {
                "stage_dir": "blueprint", "shards": {"kind": "files", "source": "blueprint/server", "glob": "dd_*.md"},
                "peer_glob": "blueprint/server/dd_*.md", "track_all_inputs": True,
                "dependency_scope": "declared", "checklist": ["检查"], "report_title": "测试"
            }}}), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", module_dir=str(module), config=str(config),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
            self.assertEqual(_MOD.prepare(args), 0)
            analysis = module / "blueprint/runtime/analysis"
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            for unit in units["shards"]:
                deps = [unit["shard_inputs"][0]]
                if unit["id"] == "dd_step_a":
                    deps.append("blueprint/server/dd_data.md")
                    deps.append("blueprint/server/dd_config.md")
                payload = {"shard": unit["id"], "stage": "blueprint", "inputs_hash": unit["inputs_hash"],
                           "checked": ["检查"], "dependency_files": deps, "unknowns": [], "findings": []}
                payload["initial_snapshot_sha256"] = _first_snapshot(module, args, unit["id"], deps)
                (analysis / "shards" / (unit["id"] + ".json")).write_text(json.dumps(payload), encoding="utf-8")
            self.assertEqual(_MOD.merge(args), 0)
            baseline_units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            self.assertTrue(all("finding_evidence_anchors" in row for row in baseline_units["shards"]))
            self.assertEqual(_MOD.check(args), 0)
            (server / "dd_data.md").write_text("changed", encoding="utf-8")
            self.assertNotEqual(_MOD.check(args), 0)
            self.assertEqual(_MOD.prepare(args), 0)
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            self.assertEqual(set(units["stale"]), {"dd_data"})
            self.assertEqual(set(units["kept"]), {"dd_config", "dd_step_a", "dd_step_b"})
            by_id = {unit["id"]: unit for unit in units["shards"]}
            self.assertEqual(by_id["dd_data"]["dependency_changes"], [str((server / "dd_data.md").resolve())])
            self.assertEqual(by_id["dd_step_a"]["dependency_changes"], [str((server / "dd_data.md").resolve())])
            self.assertEqual(by_id["dd_step_b"]["dependency_changes"], [])
            self.assertEqual(_MOD.prepare(args), 0)
            repeated = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            repeated_by_id = {unit["id"]: unit for unit in repeated["shards"]}
            self.assertEqual(repeated_by_id["dd_step_a"]["dependency_changes"], by_id["dd_step_a"]["dependency_changes"])
            self.assertEqual(repeated_by_id["dd_step_a"]["previous_output"], by_id["dd_step_a"]["previous_output"])
            units = repeated
            for unit in units["shards"]:
                if unit["id"] not in units["stale"]:
                    continue
                deps = [unit["shard_inputs"][0]]
                if unit["id"] == "dd_step_a":
                    deps.append("blueprint/server/dd_data.md")
                    deps.append("blueprint/server/dd_config.md")
                payload = {"shard": unit["id"], "stage": "blueprint", "inputs_hash": unit["inputs_hash"],
                           "checked": ["检查"], "dependency_files": deps, "unknowns": [], "findings": []}
                payload["targeted_receipt"] = {"previous_sha256": _MOD.file_sha256(Path(unit["previous_output"])), "plan_sha256": "test"}
                (analysis / "shards" / (unit["id"] + ".json")).write_text(json.dumps(payload), encoding="utf-8")
            merge_result = _MOD.merge(args)
            self.assertNotEqual(merge_result, 0)
            (analysis / "shards/dd_data.json").unlink()
            _agent_review(module, args, "dd_data", [server / "dd_data.md"])
            _agent_review(module, args, "dd_step_a", [server / "dd_step_a.md", server / "dd_data.md"])
            self.assertEqual(_MOD.merge(args), 0)
            self.assertEqual(_MOD.check(args), 0)
            (server / "dd_step_b.md").write_text("局部修复", encoding="utf-8")
            self.assertEqual(_MOD.prepare(args), 0)
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            self.assertEqual(units["stale"], ["dd_step_b"])
            self.assertEqual(set(units["kept"]), {"dd_config", "dd_data", "dd_step_a"})

    def test_subject_edit_rejects_full_rewrite(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d) / "module"
            server = module / "blueprint/server"
            server.mkdir(parents=True)
            subject = server / "dd_data.md"
            subject.write_text("原文", encoding="utf-8")
            config = Path(d) / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"blueprint": {
                "stage_dir": "blueprint", "shards": {"kind": "files", "source": "blueprint/server", "glob": "dd_*.md"},
                "peer_glob": "blueprint/server/dd_*.md", "track_all_inputs": True,
                "dependency_scope": "declared", "checklist": ["检查"], "report_title": "测试"
            }}}), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", module_dir=str(module), config=str(config),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False, shard="dd_data")
            self.assertEqual(_MOD.prepare(args), 0)
            analysis = module / "blueprint/runtime/analysis"
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            unit = units["shards"][0]
            payload = {"shard": unit["id"], "stage": "blueprint", "inputs_hash": unit["inputs_hash"],
                       "checked": ["检查"], "dependency_files": [unit["shard_inputs"][0]],
                       "unknowns": [], "findings": []}
            payload["initial_snapshot_sha256"] = _first_snapshot(module, args, unit["id"])
            (analysis / "shards" / (unit["id"] + ".json")).write_text(json.dumps(payload), encoding="utf-8")
            self.assertEqual(_MOD.merge(args), 0)
            subject.write_text("修复后", encoding="utf-8")
            self.assertEqual(_MOD.prepare(args), 0)
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            unit = units["shards"][0]
            self.assertEqual(units["stale"], ["dd_data"])
            self.assertTrue(unit["previous_output"])
            rewritten = {"shard": unit["id"], "stage": "blueprint", "inputs_hash": unit["inputs_hash"],
                         "checked": ["检查"], "dependency_files": [unit["shard_inputs"][0]],
                         "unknowns": [], "findings": []}
            (analysis / "shards" / (unit["id"] + ".json")).write_text(json.dumps(rewritten), encoding="utf-8")
            self.assertNotEqual(_MOD.check_shards(args), 0)
            self.assertNotEqual(_MOD.merge(args), 0)
            rewritten["targeted_receipt"] = {"previous_sha256": _MOD.file_sha256(Path(unit["previous_output"])), "plan_sha256": "test"}
            (analysis / "shards" / (unit["id"] + ".json")).write_text(json.dumps(rewritten), encoding="utf-8")
            self.assertEqual(_MOD.check_shards(args), 0)
            self.assertNotEqual(_MOD.merge(args), 0)
            (analysis / "shards" / (unit["id"] + ".json")).unlink()
            _agent_review(module, args, "dd_data", [subject])
            self.assertEqual(_MOD.merge(args), 0)

    def test_declared_scope_rejects_missing_subject_dependency(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d)
            subject = module / "subject.md"
            subject.write_text("subject", encoding="utf-8")
            unit = {"id": "subject", "inputs": [str(subject)], "shard_inputs": [str(subject)],
                    "inputs_hash": _MOD.inputs_hash(module, [str(subject)], ["检查"]),
                    "dependency_scope": "declared"}
            output = module / "subject.json"
            output.write_text(json.dumps({"shard": "subject", "stage": "blueprint", "inputs_hash": unit["inputs_hash"],
                                          "checked": ["检查"], "dependency_files": [], "unknowns": [], "findings": []}),
                              encoding="utf-8")
            _, issues = _MOD.shard_structure_issues(module, output, unit, "blueprint", ["检查"])
            self.assertTrue(any("依赖" in issue for issue in issues))

    def test_declared_scope_rejects_input_change_during_analysis(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = root / "module"
            server = module / "blueprint/server"
            server.mkdir(parents=True)
            subject = server / "dd_a.md"
            peer = server / "dd_b.md"
            subject.write_text("a", encoding="utf-8")
            peer.write_text("b", encoding="utf-8")
            config = root / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"blueprint": {
                "stage_dir": "blueprint", "shards": {"kind": "files", "source": "blueprint/server", "glob": "dd_*.md"},
                "peer_glob": "blueprint/server/dd_*.md", "track_all_inputs": True,
                "dependency_scope": "declared", "checklist": ["检查"], "report_title": "测试"
            }}}), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", module_dir=str(module), config=str(config),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
            self.assertEqual(_MOD.prepare(args), 0)
            analysis = module / "blueprint/runtime/analysis"
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            peer.write_text("分析期间变化", encoding="utf-8")
            for unit in units["shards"]:
                payload = {"shard": unit["id"], "stage": "blueprint", "inputs_hash": unit["inputs_hash"],
                           "checked": ["检查"], "dependency_files": unit["shard_inputs"], "unknowns": [], "findings": []}
                (analysis / "shards" / (unit["id"] + ".json")).write_text(json.dumps(payload), encoding="utf-8")
            self.assertNotEqual(_MOD.merge(args), 0)
            report = (analysis / "report.md").read_text(encoding="utf-8")
            self.assertNotIn("dd_a: 分析期间注入输入已变更", report)

    def test_shard_inputs_do_not_include_unrelated_peers(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d) / "module"
            server = module / "blueprint/server"
            server.mkdir(parents=True)
            (server / "dd_a.md").write_text("a", encoding="utf-8")
            (server / "dd_b.md").write_text("b", encoding="utf-8")
            config = Path(d) / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"blueprint": {
                "stage_dir": "blueprint", "shards": {"kind": "files", "source": "blueprint/server", "glob": "dd_*.md"},
                "context": [], "track_all_inputs": True, "dependency_scope": "declared",
                "checklist": ["检查"], "report_title": "测试"
            }}}), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", module_dir=str(module), config=str(config),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
            self.assertEqual(_MOD.prepare(args), 0)
            units = yaml.safe_load((module / "blueprint/runtime/analysis/units.yaml").read_text(encoding="utf-8"))
            own = next(item for item in units["shards"] if item["id"] == "dd_a")
            self.assertTrue(any(path.endswith("dd_a.md") for path in own["inputs"]))
            self.assertFalse(any(path.endswith("dd_b.md") for path in own["inputs"]))

    def test_named_peer_is_allowed_without_being_injected(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d)
            server = module / "blueprint/server"
            server.mkdir(parents=True)
            subject = server / "dd_a.md"
            peer = server / "dd_b.md"
            subject.write_text("a", encoding="utf-8")
            peer.write_text("b", encoding="utf-8")
            unit = {"id": "dd_a", "inputs": [str(subject)], "shard_inputs": [str(subject)],
                    "inputs_hash": _MOD.inputs_hash(module, [str(subject)], ["检查"]),
                    "dependency_scope": "declared"}
            output = module / "dd_a.json"
            output.write_text(json.dumps({"shard": "dd_a", "stage": "blueprint",
                                          "inputs_hash": unit["inputs_hash"], "checked": ["检查"],
                                          "dependency_files": [str(subject), str(peer)],
                                          "dependency_regions": [{"file": str(peer), "relation": "对照", "text": "b"}],
                                          "unknowns": [], "findings": []}), encoding="utf-8")
            _, issues = _MOD.shard_structure_issues(module, output, unit, "blueprint", ["检查"])
            self.assertFalse(any("不在本片 inputs" in issue or "不在输入" in issue for issue in issues))

    def test_declared_scope_migrates_only_current_legacy_snapshots(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = root / "module"
            server = module / "blueprint/server"
            server.mkdir(parents=True)
            for name in ("a", "b"):
                (server / ("dd_" + name + ".md")).write_text(name, encoding="utf-8")
            config = root / "config.yaml"
            stage = {"stage_dir": "blueprint", "shards": {"kind": "files", "source": "blueprint/server", "glob": "dd_*.md"},
                     "peer_glob": "blueprint/server/dd_*.md", "track_all_inputs": True,
                     "checklist": ["检查"], "report_title": "测试"}
            config.write_text(yaml.safe_dump({"stages": {"blueprint": stage}}), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", module_dir=str(module), config=str(config),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
            self.assertEqual(_MOD.prepare(args), 0)
            analysis = module / "blueprint/runtime/analysis"
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            for unit in units["shards"]:
                payload = {"shard": unit["id"], "stage": "blueprint", "inputs_hash": unit["inputs_hash"],
                           "checked": ["检查"], "dependency_files": unit["shard_inputs"], "unknowns": [], "findings": []}
                (analysis / "shards" / (unit["id"] + ".json")).write_text(json.dumps(payload), encoding="utf-8")
            self.assertEqual(_MOD.merge(args), 0)
            stage["dependency_scope"] = "declared"
            config.write_text(yaml.safe_dump({"stages": {"blueprint": stage}}), encoding="utf-8")
            self.assertEqual(_MOD.prepare(args), 0)
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            self.assertEqual(set(units["kept"]), {"dd_a", "dd_b"})
            self.assertEqual(_MOD.merge(args), 0)
            self.assertEqual(_MOD.check(args), 0)

    def test_declared_scope_rejects_invalid_and_unknown_dependencies(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d)
            subject = module / "subject.md"
            subject.write_text("subject", encoding="utf-8")
            self.assertTrue(_MOD.declared_dependency_issues(
                module, {"dependency_files": [str(subject), "unknown.md"]}, [str(subject)]))
            self.assertTrue(_MOD.required_dependency_issues(
                module, {"dependency_files": "subject.md"},
                {"dependency_scope": "declared", "shard_inputs": [str(subject)]}))

    def test_confirmed_property_region_changes_only_its_dependent(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = root / "module"
            server = module / "blueprint/server"
            server.mkdir(parents=True)
            data = server / "dd_data.md"
            data.write_text("属性甲：类型 int\n属性乙：类型 bool\n", encoding="utf-8")
            for name in ("alpha", "beta"):
                (server / ("dd_" + name + ".md")).write_text(name, encoding="utf-8")
            config = root / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"blueprint": {
                "stage_dir": "blueprint", "shards": {"kind": "files", "source": "blueprint/server", "glob": "dd_*.md"},
                "peer_glob": "blueprint/server/dd_*.md", "track_all_inputs": True,
                "dependency_scope": "declared", "checklist": ["检查"], "report_title": "测试"
            }}}), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", module_dir=str(module), config=str(config),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
            self.assertEqual(_MOD.prepare(args), 0)
            analysis = module / "blueprint/runtime/analysis"
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            for unit in units["shards"]:
                regions = []
                if unit["id"] in ("dd_alpha", "dd_beta"):
                    text = "属性甲：类型 int" if unit["id"] == "dd_alpha" else "属性乙：类型 bool"
                    regions = [{"file": "blueprint/server/dd_data.md", "relation": "读取已确认属性", "text": text}]
                payload = {"shard": unit["id"], "stage": "blueprint", "inputs_hash": unit["inputs_hash"],
                           "checked": ["检查"], "dependency_files": unit["shard_inputs"],
                           "dependency_regions": regions, "unknowns": [], "findings": []}
                payload["initial_snapshot_sha256"] = _first_snapshot(module, args, unit["id"], [data])
                (analysis / "shards" / (unit["id"] + ".json")).write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(_MOD.merge(args), 0)
            data.write_text("属性甲：类型 int\n属性乙：类型 int\n", encoding="utf-8")
            self.assertNotEqual(_MOD.check(args), 0)
            self.assertEqual(_MOD.prepare(args), 0)
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            self.assertEqual(set(units["stale"]), {"dd_data"})
            self.assertEqual(set(units["kept"]), {"dd_alpha", "dd_beta"})
            beta = next(unit for unit in units["shards"] if unit["id"] == "dd_beta")
            self.assertTrue(beta["dependency_changes_known"])
            self.assertIn(str(data.resolve()), beta["dependency_changes"])
            self.assertTrue(Path(beta["output"]).is_file())
            data.write_text("属性甲：类型 int\n属性乙：类型 int，但取值不同\n", encoding="utf-8")
            self.assertEqual(_MOD.prepare(args), 0)
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            self.assertEqual(set(units["stale"]), {"dd_data"})
            self.assertEqual(set(units["kept"]), {"dd_alpha", "dd_beta"})

    def test_property_region_must_be_existing_unique_and_within_inputs(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d)
            dep = module / "source.md"
            dep.write_text("属性甲：原文\n属性甲：原文\n", encoding="utf-8")
            data = {"dependency_regions": [{"file": str(dep), "relation": "读取属性甲", "text": "属性甲：原文"}]}
            self.assertTrue(_MOD.dependency_region_issues(module, data, [str(dep)]))
            dep.write_text("属性甲：原文\n", encoding="utf-8")
            self.assertFalse(_MOD.dependency_region_issues(module, data, [str(dep)]))
            self.assertTrue(_MOD.dependency_region_issues(module, data, []))
            dep.write_text("属性甲：变更\n", encoding="utf-8")
            self.assertTrue(_MOD.dependency_region_issues(module, data, [str(dep)]))
            dep.write_text("属性甲：原文，但语义已变\n", encoding="utf-8")
            self.assertTrue(_MOD.dependency_region_issues(module, data, [str(dep)]))

    def test_file_level_evidence_keeps_dependency_conservative(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d)
            subject = module / "subject.md"
            source = module / "source.md"
            subject.write_text("主体", encoding="utf-8")
            source.write_text("属性甲\n属性乙\n", encoding="utf-8")
            output = module / "shard.json"
            output.write_text(json.dumps({"dependency_files": [str(subject)],
                "dependency_regions": [{"file": str(source), "relation": "读取甲", "text": "属性甲"}],
                "findings": [{"evidence": str(source) + ":1"}]}), encoding="utf-8")
            deps = _MOD.shard_dependencies(module, output, [str(subject)])
            snapshot = _MOD.dependency_input_hash(module, deps, ["检查"])
            source.write_text("属性甲\n属性乙修改\n", encoding="utf-8")
            self.assertFalse(_MOD.dependencies_current(module, deps, ["检查"], snapshot))

    def test_confirmed_evidence_region_does_not_track_entire_other_file(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d)
            subject = module / "subject.md"
            source = module / "source.md"
            subject.write_text("主体", encoding="utf-8")
            source.write_text("接口甲：参数 int\n其他接口：原文\n", encoding="utf-8")
            data = {"dependency_files": [str(subject)],
                    "dependency_regions": [{"file": str(source), "relation": "调用接口甲", "text": "接口甲：参数 int"}],
                    "findings": [{"evidence": str(source) + ":1"}]}
            output = module / "shard.json"
            output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            anchors = _MOD.finding_evidence_anchors(module, data)
            deps = _MOD.shard_dependencies(module, output, [str(subject)], region_evidence=True, evidence_anchors=anchors)
            self.assertEqual(deps, [str(subject)])
            snapshot = _MOD.dependency_input_hash(module, deps, ["检查"])
            source.write_text("接口甲：参数 int\n其他接口：修改\n", encoding="utf-8")
            self.assertFalse(_MOD.dependency_region_issues(module, data, [str(source)]))
            self.assertTrue(_MOD.dependencies_current(module, deps, ["检查"], snapshot))
            self.assertEqual(_MOD.shard_dependencies(module, output, [str(subject)], region_evidence=True, evidence_anchors=anchors), deps)
            source.write_text("新增无关内容\n接口甲：参数 int\n其他接口：修改\n", encoding="utf-8")
            self.assertIn(str(source), _MOD.shard_dependencies(module, output, [str(subject)], region_evidence=True, evidence_anchors=anchors))
            source.write_text("接口甲：参数 string\n其他接口：修改\n", encoding="utf-8")
            self.assertTrue(_MOD.dependency_region_issues(module, data, [str(source)]))

    def test_uncovered_or_ambiguous_evidence_remains_file_dependency(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d)
            source = module / "source.md"
            source.write_text("接口甲\n接口乙\n", encoding="utf-8")
            output = module / "shard.json"
            data = {"dependency_regions": [{"file": str(source), "relation": "接口乙", "text": "接口乙"}],
                    "findings": [{"evidence": str(source) + ":1"}]}
            output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            self.assertIn(str(source), _MOD.shard_dependencies(module, output, [], region_evidence=True))

    def test_region_evidence_survives_unrelated_edit_then_detects_real_change(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d)
            server = module / "blueprint/server"
            server.mkdir(parents=True)
            subject = server / "dd_a.md"
            peer = server / "dd_b.md"
            subject.write_text("调用接口甲\n", encoding="utf-8")
            peer.write_text("接口甲：参数 int\n接口乙：原文\n", encoding="utf-8")
            config = module / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"blueprint": {
                "stage_dir": "blueprint", "shards": {"kind": "files", "source": "blueprint/server", "glob": "dd_*.md"},
                "peer_glob": "blueprint/server/dd_*.md", "track_all_inputs": True,
                "dependency_scope": "declared", "checklist": ["检查"], "report_title": "测试"}}}), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", module_dir=str(module), config=str(config),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False)
            self.assertEqual(_MOD.prepare(args), 0)
            analysis = module / "blueprint/runtime/analysis"
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            for unit in units["shards"]:
                result = {"shard": unit["id"], "stage": "blueprint", "inputs_hash": unit["inputs_hash"],
                          "checked": ["检查"], "dependency_files": unit["shard_inputs"], "unknowns": [], "findings": []}
                result["initial_snapshot_sha256"] = _first_snapshot(module, args, unit["id"], [subject, peer])
                if unit["id"] == "dd_a":
                    result["dependency_regions"] = [{"file": str(peer), "relation": "调用接口甲", "text": "接口甲：参数 int"}]
                    result["findings"] = [{"kind": "design", "severity": "P1", "evidence": str(peer) + ":1", "detail": "接口甲待确认"}]
                Path(unit["output"]).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(_MOD.merge(args), 0)
            peer.write_text("接口甲：参数 int\n接口乙：已修改\n", encoding="utf-8")
            self.assertEqual(_MOD.prepare(args), 0)
            state = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            self.assertIn("dd_a", state["kept"])
            self.assertIn("dd_b", state["stale"])
            self.assertTrue(Path(next(x for x in state["shards"] if x["id"] == "dd_a")["output"]).exists())
            unit_b = next(x for x in state["shards"] if x["id"] == "dd_b")
            result_b = {"shard": "dd_b", "stage": "blueprint", "inputs_hash": unit_b["inputs_hash"],
                        "checked": ["检查"], "dependency_files": unit_b["shard_inputs"], "unknowns": [], "findings": [],
                        "targeted_receipt": {"previous_sha256": _MOD.file_sha256(Path(unit_b["previous_output"])), "plan_sha256": "test"}}
            Path(unit_b["output"]).write_text(json.dumps(result_b, ensure_ascii=False), encoding="utf-8")
            self.assertNotEqual(_MOD.merge(args), 0)
            Path(unit_b["output"]).unlink()
            _agent_review(module, args, "dd_b", [peer])
            _agent_review(module, args, "dd_a", [subject, peer], findings=[0])
            self.assertEqual(_MOD.merge(args), 0)
            self.assertEqual(_MOD.check(args), 0)
            peer.write_text("接口甲：参数 string\n接口乙：已修改\n", encoding="utf-8")
            self.assertNotEqual(_MOD.check(args), 0)
            self.assertEqual(_MOD.prepare(args), 0)
            changed = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            self.assertEqual(set(changed["stale"]), {"dd_b"})
            self.assertIn("dd_a", changed["kept"])
            kept_a = next(x for x in changed["shards"] if x["id"] == "dd_a")
            self.assertIn(str(peer.resolve()), kept_a["dependency_changes"])

    def test_targeted_recheck_preserves_unrelated_findings_and_unknowns(self):
        previous = {"shard": "dd_example", "stage": "blueprint", "inputs_hash": "old",
                    "checked": ["检查"], "checked_files": [], "dependency_files": ["subject.md"],
                    "dependency_regions": [], "unknowns": [{"item": "另一待确认项"}],
                    "findings": [{"detail": "原问题甲"}, {"detail": "无关问题乙"}]}
        plan = {"finding_indexes": [0], "unknown_indexes": [], "scope": "接口甲的调用与结果"}
        review = {"finding_decisions": [{"index": 0, "status": "resolved", "evidence": "subject.md:2"}],
                  "unknown_decisions": [], "new_findings": [], "dependency_files": ["subject.md"],
                  "dependency_regions": [], "checked_files": ["subject.md"]}
        merged = _MOD.merge_targeted_review(previous, plan, review, "new")
        self.assertEqual(merged["findings"], [{"detail": "无关问题乙"}])
        self.assertEqual(merged["unknowns"], previous["unknowns"])
        self.assertEqual(merged["inputs_hash"], "new")
        self.assertEqual(previous["findings"][0]["detail"], "原问题甲")

    def test_targeted_recheck_rejects_missing_or_unlisted_decisions(self):
        previous = {"findings": [{"detail": "甲"}, {"detail": "乙"}], "unknowns": []}
        plan = {"finding_indexes": [0], "unknown_indexes": [], "scope": "接口甲"}
        with self.assertRaises(ValueError):
            _MOD.merge_targeted_review(previous, plan, {"finding_decisions": [], "unknown_decisions": []}, "new")
        with self.assertRaises(ValueError):
            _MOD.merge_targeted_review(previous, plan, {"finding_decisions": [{"index": 1, "status": "resolved", "evidence": "x:1"}], "unknown_decisions": []}, "new")
        with self.assertRaises(ValueError):
            _MOD.merge_targeted_review(previous, plan, {"finding_decisions": [{"index": 0, "status": "resolved", "evidence": ""}], "unknown_decisions": []}, "new")

    def test_targeted_review_replaces_only_planned_region(self):
        previous = {"findings": [], "unknowns": [], "dependency_regions": [
            {"file": "a.md", "relation": "接口甲", "text": "旧甲"},
            {"file": "a.md", "relation": "接口乙", "text": "乙"}]}
        plan = {"scope": "接口甲", "finding_indexes": [], "unknown_indexes": [], "region_indexes": [0]}
        review = {"finding_decisions": [], "unknown_decisions": [], "region_decisions": [
            {"index": 0, "status": "updated", "evidence": "a.md:1", "item": {"file": "a.md", "relation": "接口甲", "text": "新甲"}}]}
        result = _MOD.merge_targeted_review(previous, plan, review, "new")
        self.assertEqual([r["text"] for r in result["dependency_regions"]], ["新甲", "乙"])
        review["region_decisions"] = []
        with self.assertRaises(ValueError):
            _MOD.merge_targeted_review(previous, plan, review, "new")

    def test_targeted_command_merges_review_and_rejects_stale_input(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d)
            server = module / "blueprint/server"
            server.mkdir(parents=True)
            subject = server / "dd_sample.md"
            subject.write_text("接口甲已修复", encoding="utf-8")
            config = module / "config.yaml"
            peer = server / "other.md"
            peer.write_text("无关内容", encoding="utf-8")
            config.write_text(yaml.safe_dump({"stages": {"blueprint": {"stage_dir": "blueprint",
                "shards": {"kind": "files", "source": "blueprint/server", "glob": "dd_*.md"},
                "context": [str(peer)], "track_all_inputs": True, "dependency_scope": "declared", "checklist": ["检查"]}}}), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", module_dir=str(module), config=str(config),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False, shard="dd_sample")
            self.assertEqual(_MOD.prepare(args), 0)
            analysis = module / "blueprint/runtime/analysis"
            unit = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))["shards"][0]
            previous = {"shard": "dd_sample", "stage": "blueprint", "inputs_hash": "old",
                "checked": ["检查"], "checked_files": [], "dependency_files": [str(subject)],
                "unknowns": [], "findings": [
                    {"atom_id": "", "kind": "design", "severity": "P0", "evidence": "blueprint/server/dd_sample.md:1", "detail": "接口甲缺失", "fixable": True, "suggest": "补充"},
                    {"atom_id": "", "kind": "design", "severity": "P1", "evidence": "blueprint/server/dd_sample.md:1", "detail": "另一个问题", "fixable": True, "suggest": "另行处理"}]}
            previous["initial_snapshot_sha256"] = _first_snapshot(module, args, "dd_sample")
            prior = analysis / "shards/_stale/dd_sample.json"
            prior.parent.mkdir(exist_ok=True)
            prior.write_text(json.dumps(previous, ensure_ascii=False), encoding="utf-8")
            unit["previous_output"] = str(prior)
            unit["finding_evidence_anchors"] = _MOD.finding_evidence_anchors(module, previous)
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            units["shards"][0] = unit
            (analysis / "units.yaml").write_text(yaml.safe_dump(units), encoding="utf-8")
            plan = {"scope": "接口甲", "symbols": ["接口甲"], "repairs": [{"requirement_id": "R-IF-01", "interface": "接口甲"}], "candidate_files": [str(subject)],
                    "finding_indexes": [0], "unknown_indexes": [], "previous_sha256": _MOD.file_sha256(prior),
                    "inputs_hash": _MOD.dependency_input_hash(module, [str(subject)], ["检查"])}
            review = {"finding_decisions": [{"index": 0, "status": "resolved", "evidence": str(subject) + ":1"}],
                      "unknown_decisions": [], "new_findings": [], "dependency_files": [],
                      "dependency_regions": [], "checked_files": [str(subject)], "inputs_hash": plan["inputs_hash"]}
            args.plan = str(module / "plan.json")
            args.review = str(module / "review.json")
            Path(args.plan).write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
            review["plan_sha256"] = _MOD.file_sha256(Path(args.plan))
            Path(args.review).write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
            invalid_review = dict(review)
            invalid_review["finding_decisions"] = [{"index": 0, "status": "resolved", "evidence": str(subject) + ":99"}]
            Path(args.review).write_text(json.dumps(invalid_review, ensure_ascii=False), encoding="utf-8")
            self.assertNotEqual(_MOD.targeted(args), 0)
            self.assertFalse(Path(unit["output"]).exists())
            Path(args.review).write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
            subject.write_text("分析期间变化", encoding="utf-8")
            self.assertNotEqual(_MOD.targeted(args), 0)
            self.assertFalse(Path(unit["output"]).exists())
            subject.write_text("接口甲已修复", encoding="utf-8")
            original_units = (analysis / "units.yaml").read_bytes()
            with patch.object(_MOD.os, "link", side_effect=OSError("模拟提交失败")):
                self.assertNotEqual(_MOD.targeted(args), 0)
            self.assertFalse(Path(unit["output"]).exists())
            self.assertEqual((analysis / "units.yaml").read_bytes(), original_units)
            self.assertTrue(prior.is_file())
            with patch.object(_MOD.os, "replace", side_effect=OSError("模拟清单提交失败")):
                self.assertNotEqual(_MOD.targeted(args), 0)
            self.assertFalse(Path(unit["output"]).exists())
            self.assertEqual((analysis / "units.yaml").read_bytes(), original_units)
            self.assertTrue(prior.is_file())
            self.assertEqual(_MOD.targeted(args), 0)
            merged = json.loads(Path(unit["output"]).read_text(encoding="utf-8"))
            self.assertEqual([f["detail"] for f in merged["findings"]], ["另一个问题"])
            self.assertEqual(_MOD.merge(args), 0)

    def test_arch_targeted_recheck_preserves_other_findings_and_blocks_input_drift(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d)
            arch = module / "contract"
            arch.mkdir()
            subject = arch / "hld_flow.md"
            subject.write_text("接口甲原始\n接口乙不变\n", encoding="utf-8")
            config = module / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"contract": {"stage_dir": "contract",
                "shards": {"kind": "files", "source": "contract", "glob": "hld_*.md"},
                "checklist": ["检查"]}}}), encoding="utf-8")
            args = SimpleNamespace(stage="contract", module_dir=str(module), config=str(config), layer_config="",
                                   code_root="", scope="full", gate=True, allow_p0=False, shard="hld_flow")
            self.assertEqual(_MOD.prepare(args), 0)
            analysis = arch / "runtime/analysis"
            unit = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))["shards"][0]
            output = Path(unit["output"])
            old = {"shard": "hld_flow", "stage": "contract", "inputs_hash": unit["inputs_hash"],
                   "checked": ["检查"], "checked_files": [str(subject)], "dependency_files": [],
                   "unknowns": [], "findings": [
                       {"kind": "design", "severity": "P0", "evidence": str(subject) + ":1", "detail": "接口甲问题", "fixable": True, "suggest": "修复"},
                       {"kind": "design", "severity": "P1", "evidence": str(subject) + ":2", "detail": "接口乙问题", "fixable": True, "suggest": "处理"}]}
            output.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
            self.assertNotEqual(_MOD.merge(args), 0)
            subject.write_text("接口甲已修复\n接口乙不变\n", encoding="utf-8")
            self.assertEqual(_MOD.prepare(args), 0)
            unit = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))["shards"][0]
            previous = Path(unit["previous_output"])
            args.plan = str(module / "plan.json")
            args.review = str(module / "review.json")
            plan = {"scope": "接口甲及调用链", "symbols": ["接口甲"], "repairs": [{"requirement_id": "R-IF-01", "interface": "接口甲"}], "candidate_files": [str(subject)],
                    "finding_indexes": [0], "unknown_indexes": [], "previous_sha256": _MOD.file_sha256(previous)}
            Path(args.plan).write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(_MOD.targeted_snapshot(args), 0)
            plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
            review = {"plan_sha256": _MOD.file_sha256(Path(args.plan)), "inputs_hash": plan["inputs_hash"],
                      "finding_decisions": [{"index": 0, "status": "resolved", "evidence": str(subject) + ":1"}],
                      "unknown_decisions": [], "checked_files": [str(subject)]}
            Path(args.review).write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
            old_other = old["findings"][1]["evidence"]
            old["findings"][1]["evidence"] = str(subject) + ":1;" + str(subject) + ":2"
            self.assertTrue(_MOD.unreviewed_evidence_issues(module, old, [0], unit["finding_evidence_anchors"]))
            old["findings"][1]["evidence"] = old_other
            subject.write_text("接口再次变化\n接口乙不变\n", encoding="utf-8")
            self.assertNotEqual(_MOD.targeted(args), 0)
            subject.write_text("接口甲已修复\n接口乙不变\n", encoding="utf-8")
            self.assertEqual(_MOD.targeted(args), 0)
            self.assertEqual([x["detail"] for x in json.loads(output.read_text(encoding="utf-8"))["findings"]], ["接口乙问题"])
            self.assertEqual(_MOD.merge(args), 0)
            self.assertEqual(_MOD.check(args), 0)

    def test_targeted_review_can_relocate_evidence_and_remove_dependency(self):
        previous = {"findings": [{"detail": "旧问题", "evidence": "a.md:1"}], "unknowns": [],
                    "dependency_files": ["a.md", "old.md"], "dependency_regions": []}
        plan = {"scope": "接口", "finding_indexes": [0], "unknown_indexes": [],
                "dependency_file_indexes": [1]}
        review = {"finding_decisions": [{"index": 0, "status": "retained", "evidence": "a.md:2"}],
                  "unknown_decisions": [], "dependency_file_decisions": [
                      {"index": 1, "status": "removed", "evidence": "a.md:2"}]}
        result = _MOD.merge_targeted_review(previous, plan, review, "new")
        self.assertEqual(result["findings"][0]["evidence"], "a.md:2")
        self.assertEqual(result["dependency_files"], ["a.md"])
        review["dependency_file_decisions"] = []
        with self.assertRaises(ValueError):
            _MOD.merge_targeted_review(previous, plan, review, "new")

    def test_confirmed_kept_shard_can_be_targeted_without_losing_old_result(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d)
            server = module / "blueprint/server"
            server.mkdir(parents=True)
            subject = server / "dd_a.md"
            subject.write_text("调用接口\n", encoding="utf-8")
            config = module / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"blueprint": {"stage_dir": "blueprint",
                "shards": {"kind": "files", "source": "blueprint/server", "glob": "dd_*.md"},
                "track_all_inputs": True, "dependency_scope": "declared", "checklist": ["检查"]}}}), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", module_dir=str(module), config=str(config),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False, shard="dd_a")
            self.assertEqual(_MOD.prepare(args), 0)
            analysis = module / "blueprint/runtime/analysis"
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            unit = units["shards"][0]
            peer = server / "other.md"
            peer.write_text("旧接口", encoding="utf-8")
            config_data = yaml.safe_load(config.read_text(encoding="utf-8"))
            config_data["stages"]["blueprint"]["context"] = [str(peer)]
            config.write_text(yaml.safe_dump(config_data), encoding="utf-8")
            self.assertEqual(_MOD.prepare(args), 0)
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            unit = units["shards"][0]
            result = {"shard": "dd_a", "stage": "blueprint", "inputs_hash": unit["inputs_hash"],
                      "checked": ["检查"], "checked_files": [], "dependency_files": [str(subject)],
                      "unknowns": [], "findings": []}
            result["initial_snapshot_sha256"] = _first_snapshot(module, args, "dd_a")
            output = Path(unit["output"])
            output.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(_MOD.merge(args), 0)
            self.assertEqual(_MOD.prepare(args), 0)
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            self.assertEqual(units["kept"], ["dd_a"])
            peer.write_text("新接口", encoding="utf-8")
            self.assertEqual(_MOD.select_targeted(args), 0)
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            prior = Path(units["shards"][0]["previous_output"])
            self.assertTrue(prior.is_file())
            self.assertFalse(output.exists())
            args.plan = str(module / "plan.json")
            args.review = str(module / "review.json")
            plan = {"scope": "调用接口", "symbols": ["接口"], "repairs": [{"requirement_id": "R-IF-01", "interface": "接口"}], "candidate_files": [str(subject), str(peer)],
                     "finding_indexes": [], "unknown_indexes": [], "impact_confirmed": True,
                    "previous_sha256": _MOD.file_sha256(prior), "inputs_hash": _MOD.dependency_input_hash(module, [str(subject), str(peer)], ["检查"])}
            Path(args.plan).write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
            review = {"plan_sha256": _MOD.file_sha256(Path(args.plan)), "finding_decisions": [],
                      "unknown_decisions": [], "dependency_files": [], "checked_files": [], "inputs_hash": plan["inputs_hash"]}
            Path(args.review).write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(_MOD.targeted(args), 0)
            self.assertTrue(output.exists())
            result = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(result["dependency_files"], [str(subject)])
            self.assertEqual(_MOD.merge(args), 0)
            self.assertEqual(_MOD.check(args), 0)
            peer.write_text("无关内容再次变化", encoding="utf-8")
            self.assertEqual(_MOD.prepare(args), 0)
            self.assertEqual(yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))["kept"], ["dd_a"])

    def test_changed_subject_can_be_targeted_without_discarding_old_findings(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d)
            server = module / "blueprint/server"
            server.mkdir(parents=True)
            subject = server / "dd_a.md"
            subject.write_text("BuildState 旧内容\n接口乙不变\n", encoding="utf-8")
            baseline = server / "baseline.md"
            baseline.write_text("框架原始行为\n", encoding="utf-8")
            config = module / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"blueprint": {"stage_dir": "blueprint",
                "shards": {"kind": "files", "source": "blueprint/server", "glob": "dd_*.md"},
                "context": [str(baseline)], "track_all_inputs": True, "dependency_scope": "declared", "checklist": ["检查"]}}}), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", module_dir=str(module), config=str(config),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False, shard="dd_a")
            self.assertEqual(_MOD.prepare(args), 0)
            analysis = module / "blueprint/runtime/analysis"
            units_path = analysis / "units.yaml"
            unit = yaml.safe_load(units_path.read_text(encoding="utf-8"))["shards"][0]
            output = Path(unit["output"])
            old = {"shard": "dd_a", "stage": "blueprint", "inputs_hash": unit["inputs_hash"],
                   "checked": ["检查"], "checked_files": [str(subject)], "dependency_files": [str(subject)],
                   "dependency_regions": [], "unknowns": [], "findings": [
                       {"kind": "design", "severity": "P1", "evidence": str(subject) + ":1", "detail": "接口甲问题", "fixable": True, "suggest": "修复"},
                       {"kind": "design", "severity": "P1", "evidence": str(subject) + ":2", "detail": "接口乙问题", "fixable": True, "suggest": "处理"}]}
            old["initial_snapshot_sha256"] = _first_snapshot(module, args, "dd_a")
            output.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(_MOD.merge(args), 0)
            self.assertEqual(_MOD.prepare(args), 0)
            subject.write_text("BuildState 已修复\n接口乙不变\n", encoding="utf-8")
            broken = dict(old, checked=[])
            output.write_text(json.dumps(broken, ensure_ascii=False), encoding="utf-8")
            self.assertNotEqual(_MOD.select_targeted(args), 0)
            self.assertTrue(output.is_file())
            broken = dict(old, inputs_hash="不属于该清单的旧摘要")
            output.write_text(json.dumps(broken, ensure_ascii=False), encoding="utf-8")
            self.assertNotEqual(_MOD.select_targeted(args), 0)
            self.assertTrue(output.is_file())
            output.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(_MOD.select_targeted(args), 0)
            unit = yaml.safe_load(units_path.read_text(encoding="utf-8"))["shards"][0]
            previous = Path(unit["previous_output"])
            self.assertEqual(json.loads(previous.read_text(encoding="utf-8")), old)
            args.plan = str(module / "plan.json")
            args.review = str(module / "review.json")
            plan = {"scope": "接口甲及调用链", "symbols": ["BuildState"], "repairs": [{"kind": "internal", "symbol": "BuildState",
                    "source_kind": "baseline", "symbol_evidence": str(subject) + ":1", "source_evidence": str(baseline) + ":1"}],
                    "candidate_files": [str(subject), str(baseline)], "finding_indexes": [0], "unknown_indexes": [],
                    "previous_sha256": _MOD.file_sha256(previous)}
            Path(args.plan).write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(_MOD.targeted_snapshot(args), 0)
            plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
            review = {"plan_sha256": _MOD.file_sha256(Path(args.plan)), "inputs_hash": plan["inputs_hash"],
                      "finding_decisions": [{"index": 0, "status": "resolved", "evidence": str(subject) + ":1"}],
                      "unknown_decisions": [], "checked_files": [str(subject)]}
            review["dependency_change_decisions"] = [{"file": path, **change, "status": "reviewed", "reason": "核对修复",
                "evidence": path + ":1"} for path, change in _MOD.changed_declared_dependencies(module, unit).items()]
            Path(args.review).write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
            baseline.write_text("框架行为变化\n", encoding="utf-8")
            self.assertNotEqual(_MOD.targeted(args), 0)
            self.assertFalse(output.exists())
            baseline.write_text("框架原始行为\n", encoding="utf-8")
            self.assertEqual(_MOD.targeted(args), 0)
            self.assertEqual([row["detail"] for row in json.loads(output.read_text(encoding="utf-8"))["findings"]], ["接口乙问题"])
            self.assertEqual(_MOD.merge(args), 0)
            self.assertEqual(_MOD.check(args), 0)

    def test_targeted_snapshot_accepts_citable_inputs_and_rejects_outside(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d) / "module"
            server = module / "blueprint/server"
            server.mkdir(parents=True)
            subject = server / "dd_a.md"
            peer = server / "dd_b.md"
            subject.write_text("本片", encoding="utf-8")
            peer.write_text("相关详设", encoding="utf-8")
            source = module / "brief/stages/source.md"
            source.parent.mkdir(parents=True)
            source.write_text("需求", encoding="utf-8")
            outside = Path(d) / "outside.md"
            outside.write_text("不相关", encoding="utf-8")
            config = module / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"blueprint": {"stage_dir": "blueprint",
                "shards": {"kind": "files", "source": "blueprint/server", "glob": "dd_a.md"},
                "dependency_scope": "declared", "checklist": ["检查"]}}}), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", module_dir=str(module), config=str(config),
                                   layer_config="", code_root="", scope="full", gate=True, allow_p0=False, shard="dd_a")
            self.assertEqual(_MOD.prepare(args), 0)
            args.plan = str(module / "plan.json")
            plan = {"candidate_files": [str(subject), str(peer), str(source)]}
            Path(args.plan).write_text(json.dumps(plan), encoding="utf-8")
            self.assertEqual(_MOD.targeted_snapshot(args), 0)
            snapshot = json.loads(Path(args.plan).read_text(encoding="utf-8"))["inputs_hash"]
            source.write_text("需求变化", encoding="utf-8")
            self.assertFalse(_MOD.dependencies_current(module, plan["candidate_files"], ["检查"], snapshot))
            plan["candidate_files"].append(str(outside))
            Path(args.plan).write_text(json.dumps(plan), encoding="utf-8")
            self.assertNotEqual(_MOD.targeted_snapshot(args), 0)

    def test_internal_repair_key_requires_evidence_in_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            subject = root / "design.md"
            source = root / "baseline.md"
            subject.write_text("### `BuildState`\n", encoding="utf-8")
            source.write_text("框架基线行为\n", encoding="utf-8")
            row = {"kind": "internal", "symbol": "BuildState", "source_kind": "baseline",
                   "symbol_evidence": str(subject) + ":1", "source_evidence": str(source) + ":1"}
            plan = {"repairs": [row]}
            candidates = [str(subject), str(source)]
            self.assertEqual(_MOD.repair_key_issues(plan, ["BuildState"], root, candidates), [])
            self.assertTrue(_MOD.repair_key_issues(plan, ["BuildState"], root, [str(subject)]))
            for field, value in (("source_evidence", ""), ("symbol_evidence", str(subject) + ":2"),
                                 ("symbol", "Missing"), ("source_kind", "unknown")):
                invalid = dict(row, **{field: value})
                self.assertTrue(_MOD.repair_key_issues({"repairs": [invalid]}, ["BuildState"], root, candidates))
            self.assertFalse(_MOD.repair_key_issues({"repairs": [{"requirement_id": "R-IF-01", "interface": "MsgExample"}]},
                                                    ["MsgExample"], root, candidates))

    def test_targeted_review_keeps_unreviewed_legacy_file_dependencies(self):
        previous = {"shard": "dd_example", "stage": "blueprint", "inputs_hash": "old", "checked": ["检查"],
                    "checked_files": [], "dependency_files": ["subject.md", "old.md"], "dependency_regions": [],
                    "unknowns": [], "findings": []}
        plan = {"scope": "已确认接口", "finding_indexes": [], "unknown_indexes": [], "impact_confirmed": True}
        review = {"finding_decisions": [], "unknown_decisions": [], "dependency_files": [], "dependency_regions": []}
        result = _MOD.merge_targeted_review(previous, plan, review, "new")
        self.assertEqual(result["dependency_files"], ["subject.md", "old.md"])

    def test_unreviewed_finding_requires_unchanged_original_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = root / "source.md"
            source.write_text("前文\n问题原文\n", encoding="utf-8")
            old = {"findings": [{"evidence": "source.md:1", "detail": "问题"}]}
            anchors = [{"evidence": "source.md:1", "text": "问题原文"}]
            self.assertTrue(_MOD.unreviewed_evidence_issues(root, old, [], anchors))
            self.assertFalse(_MOD.unreviewed_evidence_issues(root, old, [0], anchors))
            self.assertTrue(_MOD.unreviewed_evidence_issues(root, old, [], []))
            source.write_text("问题原文\n", encoding="utf-8")
            self.assertFalse(_MOD.unreviewed_evidence_issues(root, old, [], anchors))

    def test_completed_targeted_result_survives_prepare_before_merge(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d)
            server = module / "blueprint/server"
            server.mkdir(parents=True)
            subject = server / "dd_a.md"
            subject.write_text("接口甲", encoding="utf-8")
            config = module / "config.yaml"
            config.write_text(yaml.safe_dump({"stages": {"blueprint": {"stage_dir": "blueprint",
                "shards": {"kind": "files", "source": "blueprint/server", "glob": "dd_*.md"},
                "track_all_inputs": True, "dependency_scope": "declared", "checklist": ["检查"]}}}), encoding="utf-8")
            args = SimpleNamespace(stage="blueprint", module_dir=str(module), config=str(config), layer_config="",
                                   code_root="", scope="full", gate=True, allow_p0=False, shard="dd_a")
            self.assertEqual(_MOD.prepare(args), 0)
            analysis = module / "blueprint/runtime/analysis"
            unit = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))["shards"][0]
            payload = {"shard": "dd_a", "stage": "blueprint", "inputs_hash": unit["inputs_hash"], "checked": ["检查"],
                       "checked_files": [], "dependency_files": [str(subject)], "unknowns": [], "findings": []}
            payload["initial_snapshot_sha256"] = _first_snapshot(module, args, "dd_a")
            Path(unit["output"]).write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(_MOD.merge(args), 0)

            subject.write_text("接口甲已修", encoding="utf-8")
            self.assertEqual(_MOD.prepare(args), 0)
            unit = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))["shards"][0]
            plan = {"scope": "接口甲", "symbols": ["接口甲"], "repairs": [{"requirement_id": "R-IF-01", "interface": "接口甲"}], "candidate_files": [str(subject)],
                    "finding_indexes": [], "unknown_indexes": [], "impact_confirmed": True,
                    "previous_sha256": _MOD.file_sha256(Path(unit["previous_output"]))}
            args.plan = str(module / "plan.json")
            args.review = str(module / "review.json")
            Path(args.plan).write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(_MOD.targeted_snapshot(args), 0)
            plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
            review = {"plan_sha256": _MOD.file_sha256(Path(args.plan)), "finding_decisions": [], "unknown_decisions": [], "inputs_hash": plan["inputs_hash"]}
            review["dependency_change_decisions"] = [{"file": path, **change, "status": "reviewed", "reason": "核对接口",
                "evidence": path + ":1"} for path, change in _MOD.changed_declared_dependencies(module, unit).items()]
            Path(args.review).write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(_MOD.targeted(args), 0)
            finished = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            self.assertNotIn("dd_a", finished.get("stale") or [])
            self.assertIn("dd_a", finished.get("kept") or [])
            self.assertEqual(_MOD.prepare(args), 0)
            units = yaml.safe_load((analysis / "units.yaml").read_text(encoding="utf-8"))
            self.assertEqual(units["kept"], ["dd_a"])
            self.assertTrue(Path(unit["output"]).is_file())
            self.assertEqual(_MOD.merge(args), 0)

    def test_targeted_review_rejects_changed_dependence_when_evidence_file_unchanged(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            subject = root / "subject.md"
            related = root / "related.md"
            subject.write_text("调用接口", encoding="utf-8")
            related.write_text("旧接口", encoding="utf-8")
            payload = {"dependency_files": [str(subject)], "findings": [], "dependency_regions": [
                {"file": str(related), "relation": "调用接口", "text": "旧接口"}]}
            self.assertFalse(_MOD.dependency_region_issues(root, payload, [str(subject), str(related)]))
            related.write_text("新接口", encoding="utf-8")
            self.assertTrue(_MOD.dependency_region_issues(root, payload, [str(subject), str(related)]))


class AnalysisConfigTests(unittest.TestCase):
    def test_arch_context_excludes_baseline_manifest(self):
        root = Path(__file__).resolve().parents[2]
        doc = yaml.safe_load((root / "scripts/common/analysis/stages.yaml").read_text(encoding="utf-8"))
        arch = doc["stages"]["contract"]
        design = doc["stages"]["blueprint"]
        self.assertNotIn("required_inputs", arch)
        self.assertNotIn("required_inputs", design)
        self.assertNotIn("contract/runtime/baseline_manifest.yaml", arch.get("context") or [])
        self.assertIn("contract/runtime/baseline_manifest.yaml", arch.get("lookup_paths") or [])
        self.assertNotIn("peer_glob", design)
        self.assertNotIn("contract/hld_proto.md", design.get("context") or [])
        self.assertNotIn("brief/stages", design.get("context") or [])
        self.assertNotIn("contract/runtime/baseline_manifest.yaml", design.get("context") or [])
        self.assertIn("contract/hld_proto.md", design.get("lookup_paths") or [])
        self.assertIn("brief/stages", design.get("lookup_paths") or [])
        self.assertIn("contract/runtime/baseline_manifest.yaml", design.get("lookup_paths") or [])
