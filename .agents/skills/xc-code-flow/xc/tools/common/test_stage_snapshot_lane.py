# -*- coding: utf-8 -*-
"""契约测试：阶段快照按 lane 分离服务端/客户端产物。"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

COMMON = Path(__file__).resolve().parent
SCRIPT = COMMON / "stage_snapshot.py"
SPEC = importlib.util.spec_from_file_location("stage_snapshot", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class StageSnapshotLaneTest(unittest.TestCase):
    def _module(self, root: Path) -> Path:
        module = root / "42324"
        (module / "3-design" / "server").mkdir(parents=True)
        (module / "3-design" / "client").mkdir(parents=True)
        (module / "3-design" / "server" / "dd_data.md").write_text("# server\n", encoding="utf-8")
        (module / "3-design" / "client" / "M-client-cmd.md").write_text("# client\n", encoding="utf-8")
        (module / "change.yaml").write_text(
            "game_info:\n  client_res_id: \"%s\"\n" % module.name, encoding="utf-8")
        return module

    def _paths(self, snap: dict) -> set[str]:
        return {f["path"] for f in snap["artifacts"]["files"]}

    def test_client_assets_cover_entry_meta_and_fgui(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = self._module(root)
            client = root / "client"
            assets = client / "assets" / module.name
            (assets / "fgui").mkdir(parents=True)
            (assets / "Game42324.ts").write_text("export {}\n", encoding="utf-8")
            (assets / "Game42324.ts.meta").write_text("meta1\n", encoding="utf-8")
            (assets / "fgui" / "main.bin").write_text("bin1\n", encoding="utf-8")
            fgui = client / "fgui_game" / "fgui_game_42324" / "assets"
            fgui.mkdir(parents=True)
            (fgui / "view.xml").write_text("<component/>\n", encoding="utf-8")
            original = MODULE._client_code_root
            MODULE._client_code_root = lambda _module: client
            try:
                first = MODULE.snapshot(module, "4-code", "client")
                paths = {f["path"] for f in first["artifacts"]["files"]}
                self.assertEqual(len([p for p in paths if p.endswith("Game42324.ts")]), 1)
                self.assertEqual(len([p for p in paths if p.endswith("Game42324.ts.meta")]), 1)
                self.assertEqual(len([p for p in paths if p.endswith("fgui/main.bin")]), 1)
                self.assertEqual(len([p for p in paths if p.endswith("view.xml")]), 1)
                (assets / "Game42324.ts.meta").write_text("meta2\n", encoding="utf-8")
                second = MODULE.snapshot(module, "4-code", "client")
                self.assertNotEqual(first["artifacts"]["hash"], second["artifacts"]["hash"])
                (fgui / "view.xml").write_text("<component name=\"x\"/>\n", encoding="utf-8")
                third = MODULE.snapshot(module, "4-code", "client")
                self.assertNotEqual(second["artifacts"]["hash"], third["artifacts"]["hash"])
            finally:
                MODULE._client_code_root = original

    def test_lane_artifacts(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            (module / "3-design" / "test").mkdir(parents=True)
            (module / "3-design" / "runtime" / "test").mkdir(parents=True)
            (module / "3-design" / "test" / "7-check").mkdir(parents=True)
            (module / "3-design" / "runtime" / "test" / "7-check").mkdir(parents=True)
            (module / "3-design" / "test" / "7-check" / "PLAN.md").write_text("# plan\n", encoding="utf-8")
            (module / "3-design" / "runtime" / "test" / "7-check" / "status.json").write_text("{}\n", encoding="utf-8")
            server = self._paths(MODULE.snapshot(module, "3-design", "server"))
            client = self._paths(MODULE.snapshot(module, "3-design", "client"))
            both = self._paths(MODULE.snapshot(module, "3-design", "both"))
            self.assertIn("3-design/server/dd_data.md", server)
            self.assertIn("3-design/test/7-check/PLAN.md", server)
            self.assertIn("3-design/runtime/test/7-check/status.json", server)
            self.assertNotIn("3-design/client/M-client-cmd.md", server)
            self.assertIn("3-design/client/M-client-cmd.md", client)
            self.assertNotIn("3-design/server/dd_data.md", client)
            self.assertTrue({"3-design/server/dd_data.md", "3-design/client/M-client-cmd.md",
                             "3-design/test/7-check/PLAN.md", "3-design/runtime/test/7-check/status.json"} <= both)

    def test_client_snapshots_ignore_server_design_and_track_protocol(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            proto = module / "2-arch/protocol/game.proto"
            proto.parent.mkdir(parents=True)
            proto.write_text("one", encoding="utf-8")
            before = {stage: MODULE.snapshot(module, stage, "client") for stage in ("3-design", "4-code")}
            (module / "3-design/server/dd_data.md").write_text("# changed\n", encoding="utf-8")
            for stage in before:
                self.assertEqual(before[stage]["inputs"], MODULE.snapshot(module, stage, "client")["inputs"])
            proto.write_text("two", encoding="utf-8")
            for stage in before:
                self.assertNotEqual(before[stage]["inputs"], MODULE.snapshot(module, stage, "client")["inputs"])

    def test_client_code_snapshot_tracks_client_design(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            before = MODULE.snapshot(module, "4-code", "client")
            (module / "3-design/client/M-client-cmd.md").write_text("# changed\n", encoding="utf-8")
            after = MODULE.snapshot(module, "4-code", "client")
            self.assertNotEqual(before["inputs"], after["inputs"])

    def test_arch_snapshot_tracks_structured_spec_and_file_set(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            stages = module / "1-spec/stages/子目录"
            stages.mkdir(parents=True)
            card = stages / "原阶段.md"
            card.write_text("# ST-001 阶段\n#### R-X-01 标题\n", encoding="utf-8")
            manifest = module / "1-spec/source_manifest.json"
            manifest.write_text('{"version": 2}', encoding="utf-8")
            (module / "1-spec/feature_index.json").write_text('{"stale": true}', encoding="utf-8")
            first = MODULE.snapshot(module, "2-arch")["inputs"]
            paths = {entry["path"] for entry in first["files"]}
            self.assertIn("1-spec/stages/子目录/原阶段.md", paths)
            self.assertIn("1-spec/source_manifest.json", paths)
            self.assertNotIn("1-spec/feature_index.json", paths)
            card.write_text(card.read_text(encoding="utf-8") + "- **职责域**：server\n", encoding="utf-8")
            second = MODULE.snapshot(module, "2-arch")["inputs"]
            self.assertNotEqual(first["hash"], second["hash"])
            extra = stages / "新增.md"
            extra.write_text("# 新增\n", encoding="utf-8")
            third = MODULE.snapshot(module, "2-arch")["inputs"]
            self.assertNotEqual(second["hash"], third["hash"])
            extra.unlink()
            self.assertEqual(second["hash"], MODULE.snapshot(module, "2-arch")["inputs"]["hash"])
            manifest.write_text('{"version": 2, "files": []}', encoding="utf-8")
            self.assertNotEqual(second["hash"], MODULE.snapshot(module, "2-arch")["inputs"]["hash"])

    def test_server_design_tracks_delivery_and_hld(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            stages = module / "1-spec/stages/子目录"
            stages.mkdir(parents=True)
            card = stages / "阶段.md"
            card.write_text("# ST-001 阶段\n#### R-X-01 标题\n", encoding="utf-8")
            (module / "1-spec/source_manifest.json").write_text('{"version": 2}', encoding="utf-8")
            binding = module / "2-arch/runtime/bindings.yaml"
            binding.parent.mkdir(parents=True)
            binding.write_text("atoms: {}\n", encoding="utf-8")
            hld = module / "2-arch/hld_proto.md"
            hld.write_text("# 协议概要\n", encoding="utf-8")
            first = MODULE.snapshot(module, "3-design", "server")["inputs"]
            paths = {entry["path"] for entry in first["files"]}
            self.assertIn("1-spec/stages/子目录/阶段.md", paths)
            self.assertIn("1-spec/source_manifest.json", paths)
            self.assertNotIn("2-arch/runtime/bindings.yaml", paths)
            self.assertIn("2-arch/hld_proto.md", paths)
            self.assertNotIn("1-spec/feature_index.json", paths)
            card.write_text(card.read_text(encoding="utf-8") + "- **职责域**：server\n", encoding="utf-8")
            second = MODULE.snapshot(module, "3-design", "server")["inputs"]
            self.assertNotEqual(first["hash"], second["hash"])
            binding.write_text("atoms: {R-X-01: {}}\n", encoding="utf-8")
            third = MODULE.snapshot(module, "3-design", "server")["inputs"]
            self.assertEqual(second["hash"], third["hash"])
            hld.write_text("# 更新概要\n", encoding="utf-8")
            third = MODULE.snapshot(module, "3-design", "server")["inputs"]
            self.assertNotEqual(second["hash"], third["hash"])
            card.unlink()
            self.assertNotEqual(third["hash"], MODULE.snapshot(module, "3-design", "server")["inputs"]["hash"])

    def test_saved_skill_paths_do_not_invalidate_module_inputs(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            current = MODULE.snapshot(module, "3-design", "server")["inputs"]
            saved_files = list(current["files"]) + [{
                "path": "<技能包根>/skills/skill.md",
                "sha256": "abc",
            }]
            saved = {"files": saved_files, "hash": "stale-because-skill-was-included"}
            self.assertTrue(MODULE.snapshot_matches(module, saved, current))
            changed = {"files": [dict(item) for item in current["files"]], "hash": "module-content-changed"}
            changed["files"][0]["sha256"] = "different"
            self.assertFalse(MODULE.snapshot_matches(module, changed, current))

    def test_server_design_template_change_does_not_invalidate_module_inputs(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            module = self._module(root)
            template = root / "template.md"
            template.write_text("初版", encoding="utf-8")
            server = MODULE.snapshot(module, "3-design", "server")["inputs"]
            client = MODULE.snapshot(module, "3-design", "client")["inputs"]
            template.write_text("新版", encoding="utf-8")
            self.assertEqual(server["hash"], MODULE.snapshot(module, "3-design", "server")["inputs"]["hash"])
            self.assertEqual(client, MODULE.snapshot(module, "3-design", "client")["inputs"])
            self.assertTrue(all("template.md" not in item["path"] for item in server["files"]))



if __name__ == "__main__":
    unittest.main()
