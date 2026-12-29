
import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import yaml

import path_guard

HERE = Path(__file__).resolve().parent


def load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rm = load("run_manifest", "tool-common-run-manifest.py")


class TestRunManifest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.module_dir = self.root / "run" / "m"
        (self.module_dir / "brief").mkdir(parents=True)
        (self.module_dir / "brief" / "source_manifest.json").write_text("{\"files\":[]}\n", encoding="utf-8")
        skill = self.root / ".dsh" / "skills" / "sdd" / "brief"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("# s\n", encoding="utf-8")
        (self.module_dir / "change.yaml").write_text(
            "game_info:\n  logic_series: s\n  logic_game: g\n", encoding="utf-8")
        self.patch = patch.multiple(
            rm,
            ROOT=self.root,
        )
        self.patch.start()
        self.patch2 = patch.object(rm.profile_yaml, "project_profile", return_value="p")
        self.patch3 = patch.object(rm.profile_yaml, "profile_data", return_value={"knowledge_version": "k"})
        self.patch4 = patch.object(path_guard, "XTEMP_DIR", self.root / "run")
        self.patch2.start()
        self.patch3.start()
        self.patch4.start()

    def tearDown(self):
        self.patch4.stop()
        self.patch3.stop()
        self.patch2.stop()
        self.patch.stop()
        self.tmp.cleanup()

    def test_create_link_verify_summary(self):
        args = SimpleNamespace(module_dir=str(self.module_dir), stage="brief", model="m")
        self.assertEqual(rm.create(args), 0)
        path = self.module_dir / "brief" / "runtime" / "run_manifest.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertTrue(data["inputs"]["spec_hash"])
        self.assertEqual(data["inputs"]["profile"], "p")
        self.assertTrue(data["inputs"]["skill_versions"])

        artifact = self.module_dir / "brief" / "out.md"
        artifact.write_text("x\n", encoding="utf-8")
        self.assertEqual(rm.link(SimpleNamespace(module_dir=str(self.module_dir), stage="brief",
                                                 artifact=str(artifact))), 0)
        self.assertEqual(rm.verify(SimpleNamespace(module_dir=str(self.module_dir), stage="brief")), 0)
        artifact.write_text("x\n", encoding="utf-8-sig")
        self.assertEqual(rm.verify(SimpleNamespace(module_dir=str(self.module_dir), stage="brief")), 0)
        artifact.write_text("changed\n", encoding="utf-8")
        self.assertEqual(rm.verify(SimpleNamespace(module_dir=str(self.module_dir), stage="brief")), 1)

        self.assertEqual(rm.summary(SimpleNamespace(module_dir=str(self.module_dir), stage="brief")), 0)
        self.assertTrue((self.module_dir / "brief" / "runtime" / "run_summary.md").is_file())

    def test_source_after_start_refreshes_input_without_losing_artifacts(self):
        self.assertEqual(rm.create(SimpleNamespace(module_dir=str(self.module_dir), stage="brief", model="")), 0)
        artifact = self.module_dir / "brief" / "out.md"
        artifact.write_text("原内容", encoding="utf-8")
        self.assertEqual(rm.link(SimpleNamespace(module_dir=str(self.module_dir), stage="brief", artifact=str(artifact))), 0)
        path = self.module_dir / "brief/runtime/run_manifest.yaml"
        previous = yaml.safe_load(path.read_text(encoding="utf-8"))
        source = self.module_dir / "brief/source_manifest.json"
        source.write_text('{"version":2,"files":[{"path":"a.md"}]}', encoding="utf-8")
        self.assertEqual(rm.refresh_input(SimpleNamespace(module_dir=str(self.module_dir), stage="brief")), 0)
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertEqual(data["meta"]["run_id"], previous["meta"]["run_id"])
        self.assertEqual(data["inputs"]["spec_hash"], rm.sha_file(source))
        self.assertEqual(data["artifacts"], previous["artifacts"])

    def test_refresh_rejects_other_stage_run(self):
        runs = self.module_dir / "runtime/stage_runs"
        runs.mkdir(parents=True)
        (runs / "brief.start.json").write_text('{"run_id":"old"}', encoding="utf-8")
        self.assertEqual(rm.create(SimpleNamespace(module_dir=str(self.module_dir), stage="brief", model="")), 0)
        (runs / "brief.start.json").write_text('{"run_id":"new"}', encoding="utf-8")
        self.assertEqual(rm.refresh_input(SimpleNamespace(module_dir=str(self.module_dir), stage="brief")), 2)

    def test_refresh_rejects_missing_source_manifest(self):
        self.assertEqual(rm.create(SimpleNamespace(module_dir=str(self.module_dir), stage="brief", model="")), 0)
        (self.module_dir / "brief/source_manifest.json").unlink()
        self.assertEqual(rm.refresh_input(SimpleNamespace(module_dir=str(self.module_dir), stage="brief")), 2)

    def test_stage_run_identity_and_summary(self):
        runs = self.module_dir / "runtime" / "stage_runs"
        runs.mkdir(parents=True)
        (runs / "brief.start.json").write_text(json.dumps({"run_id": "same"}), encoding="utf-8")
        (runs / "brief.json").write_text(json.dumps({"run_id": "same", "artifacts_snapshot": {"files": [{"path": "x", "sha256": "a"}]}}), encoding="utf-8")
        self.assertEqual(rm.create(SimpleNamespace(module_dir=str(self.module_dir), stage="brief", model="")), 0)
        self.assertEqual(rm.summary(SimpleNamespace(module_dir=str(self.module_dir), stage="brief")), 0)
        data = yaml.safe_load((self.module_dir / "brief/runtime/run_manifest.yaml").read_text(encoding="utf-8"))
        self.assertEqual(data["meta"]["run_id"], "same")
        text = (self.module_dir / "brief/runtime/run_summary.md").read_text(encoding="utf-8")
        self.assertIn("精确", text)
        self.assertIn("| x | a |", text)

    def test_link_records_identity_and_detects_changed_artifact(self):
        args = SimpleNamespace(module_dir=str(self.module_dir), stage="blueprint", model="")
        self.assertEqual(rm.create(args), 0)
        artifact = self.module_dir / "blueprint/runtime/cross_step_result.md"
        artifact.parent.mkdir(parents=True, exist_ok=True)
        artifact.write_text("已核对", encoding="utf-8")
        self.assertEqual(rm.link(SimpleNamespace(module_dir=str(self.module_dir), stage="blueprint", artifact=str(artifact))), 0)
        self.assertEqual(rm.verify(SimpleNamespace(module_dir=str(self.module_dir), stage="blueprint")), 0)
        artifact.write_text("已修改", encoding="utf-8")
        self.assertEqual(rm.verify(SimpleNamespace(module_dir=str(self.module_dir), stage="blueprint")), 1)

    def test_client_manifest_does_not_overwrite_server(self):
        runs = self.module_dir / "runtime/stage_runs"
        runs.mkdir(parents=True)
        (runs / "blueprint.start.json").write_text('{"run_id":"server"}', encoding="utf-8")
        (runs / "blueprint.client.start.json").write_text('{"run_id":"client"}', encoding="utf-8")
        base = dict(module_dir=str(self.module_dir), stage="blueprint", model="")
        self.assertEqual(rm.create(SimpleNamespace(**base, lane="server")), 0)
        self.assertEqual(rm.create(SimpleNamespace(**base, lane="client")), 0)
        server = yaml.safe_load((self.module_dir / "blueprint/runtime/run_manifest.yaml").read_text(encoding="utf-8"))
        client = yaml.safe_load((self.module_dir / "blueprint/runtime/run_manifest.client.yaml").read_text(encoding="utf-8"))
        self.assertEqual(server["meta"]["run_id"], "server")
        self.assertEqual(client["meta"]["run_id"], "client")


if __name__ == "__main__":
    unittest.main()
