#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""契约测试：白名单归档（只收必留、排除报告/中间件、变种路径、拒绝覆盖）。"""
from __future__ import annotations

import importlib.util
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent


def load():
    spec = importlib.util.spec_from_file_location("archive_run", HERE / "tool-ar-archive-run.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["archive_run"] = module
    spec.loader.exec_module(module)
    return module


MOD = load()

PLAN = {
    "root": "run/stable",
    "series_keep": ["proto_baseline.json"],
    "module_keep": [],
    "stages": [
        {"stage": "brief", "keep": ["stages/spec_stage_*.md", "runtime/baseline_match.yaml"]},
        {"stage": "contract", "keep": ["hld_*.md", "protocol/**/*.proto"]},
        {"stage": "blueprint", "keep": ["server/dd_*.md", "client/M-client-*.md"]},
    ],
}

CHANGE = """project_profile: game-mahjong
game_info:
  game_id: "42320"
  game_name: "杭州麻将"
  game_key: hangzhouMahjong
  logic_series: hzmj
  logic_game: hzmjong
phase: build_accepted
project_info:
  server_code_root: xcodeDev/game/server/Logic/mahjong_server
  client_code_root: xcodeDev/game/client
"""


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class T(unittest.TestCase):
    def build(self, extra_change: str = "") -> tuple[Path, Path]:
        root = Path(tempfile.mkdtemp())
        mod = root / "run/42320"
        write(mod / "change.yaml", CHANGE + extra_change)
        write(mod / "brief/stages/spec_stage_ST-001.md", "# 阶段\n")
        write(mod / "brief/runtime/baseline_match.yaml", "atoms: []\n")
        write(mod / "brief/runtime/baseline_match_parts/ST-001.yaml", "x: 1\n")
        write(mod / "brief/runtime/analysis/report.md", "noise\n")
        write(mod / "contract/hld_flow.md", "# 流程\n")
        write(mod / "contract/protocol/hzmj_protocol.proto", "message A {}\n")
        write(mod / "contract/runtime/scratch_notes.md", "noise: 1\n")
        write(mod / "blueprint/server/dd_init.md", "# init\n")
        write(mod / "blueprint/client/M-client-define.md", "# define\n")
        write(mod / "blueprint/client/fgui/spec_ui.md", "noise\n")
        write(mod / "land-source/reports/coverage_report.md", "noise\n")
        write(root / "run/stable/hzmj/42320/proto_baseline.json", "{}\n")
        write(root / "run/stable/hzmj/42320/baseline_manifest.yaml", "capabilities: []\n")
        return root, mod

    def test_only_allowlisted(self):
        root, mod = self.build()
        result = MOD.archive(mod, PLAN, root, formal=True)
        dest = result["dest"]
        self.assertTrue((dest / "brief/stages/spec_stage_ST-001.md").is_file())
        self.assertTrue((dest / "brief/runtime/baseline_match.yaml").is_file())
        self.assertFalse((dest / "brief/runtime/baseline_match_parts/ST-001.yaml").exists())
        self.assertFalse((dest / "brief/runtime/analysis/report.md").exists())
        self.assertTrue((dest / "contract/protocol/hzmj_protocol.proto").is_file())
        self.assertFalse((dest / "contract/runtime/scratch_notes.md").exists())
        self.assertTrue((dest / "blueprint/server/dd_init.md").is_file())
        self.assertFalse((dest / "blueprint/client/fgui/spec_ui.md").exists())
        self.assertFalse((dest / "land-source").exists())

    def test_manifest_and_dest(self):
        root, mod = self.build()
        result = MOD.archive(mod, PLAN, root, formal=True)
        manifest = yaml.safe_load((result["dest"] / "MANIFEST.yaml").read_text(encoding="utf-8"))
        self.assertEqual(manifest["game"], "42320")
        self.assertEqual(manifest["series"], "hzmj")
        self.assertEqual(manifest["counts"], {"brief": 2, "contract": 2, "blueprint": 2})
        paths = [f["path"] for f in manifest["files"]]
        self.assertEqual(paths, sorted(paths))
        self.assertTrue(all(len(f["sha256"]) == 64 for f in manifest["files"]))
        self.assertTrue((result["dest"] / "inputs/change.yaml").is_file())
        self.assertEqual(result["dest"].relative_to(root).as_posix(), "run/stable/game/hzmj/42320")

    def test_retired_series_baseline_is_deleted(self):
        root, mod = self.build()
        plan = dict(PLAN)
        plan["series_keep"] = ["proto_baseline_waiver.yaml"]
        stale = root / "run/stable/series/hzmj/proto_baseline.json"
        write(stale, "{}\n")
        MOD.archive(mod, plan, root, formal=True)
        self.assertFalse(stale.exists())

    def test_series_and_cache(self):
        root, mod = self.build()
        MOD.archive(mod, PLAN, root, formal=True)
        self.assertTrue((root / "run/stable/series/hzmj/proto_baseline.json").is_file())
        cache = list((root / "run/cache/capability/hzmj/42320").glob("*.yaml"))
        self.assertEqual(len(cache), 1)

    def test_variant_path(self):
        root, mod = self.build('delta_of: "42320"\n')
        result = MOD.archive(mod, PLAN, root, formal=True)
        self.assertIn("/variants/42320", result["dest"].as_posix())

    def test_refuse_overwrite(self):
        root, mod = self.build()
        MOD.archive(mod, PLAN, root, formal=True)
        with self.assertRaises(SystemExit):
            MOD.archive(mod, PLAN, root, formal=True)
        MOD.archive(mod, PLAN, root, formal=True, force=True)

    def test_default_not_written(self):
        root, mod = self.build()
        result = MOD.archive(mod, PLAN, root)
        self.assertFalse(result["written"])
        self.assertFalse((root / "run/stable/game").exists())
        self.assertEqual(result["manifest"]["counts"]["brief"], 2)

    def test_dry_run_writes_nothing(self):
        root, mod = self.build()
        MOD.archive(mod, PLAN, root, dry=True)
        self.assertFalse((root / "run/stable/game").exists())

    def test_records_phase_without_blocking(self):
        root, mod = self.build()
        change = mod / "change.yaml"
        change.write_text(change.read_text(encoding="utf-8").replace("phase: build_accepted", "phase: blueprint_ready"),
                          encoding="utf-8")
        result = MOD.archive(mod, PLAN, root, formal=True)
        self.assertTrue(result["written"])
        manifest = yaml.safe_load((result["dest"] / "MANIFEST.yaml").read_text(encoding="utf-8"))
        self.assertEqual(manifest["phase"], "blueprint_ready")

    def test_reject_backup_source(self):
        root, mod = self.build()
        backup = root / "run/_archive/42320"
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(mod, backup)
        with self.assertRaises(SystemExit):
            MOD.archive(backup, PLAN, root)
        self.assertFalse((root / "run/stable/game").exists())


if __name__ == "__main__":
    unittest.main()
