# -*- coding: utf-8 -*-
"""tool-dd-list-steps: roster 必须覆盖 hld_flow 全部阶段"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

SCRIPT = Path(__file__).with_name("tool-dd-list-steps.py")

FLOW = "\n".join(
    [
        "| 原子项 ID | 功能点 ID | 宏名 | 值 | 开窗条件 |",
        "| --- | --- | --- | --- | --- |",
        "| — | — | `kGameExStateMixCard` | `26` | 洗牌 |",
        "",
        "| 原子项 ID | 功能点 ID | 序 | Step | 前一步 | 后一步 |",
        "| --- | --- | --- | --- | --- | --- |",
        "| — | — | 1 | `start` | — | `chip` |",
        "| — | — | 2 | `chip` | `start` | `mix_card` |",
        "| — | — | 3 | `mix_card` | `chip` | `take_first` |",
        "| — | — | 4 | `take_first` | `mix_card` | `tkong_tally` |",
        "| — | — | 5 | `tkong_tally` | `take_first` | — |",
    ]
)


def _roster(rows):
    head = ["| type | StepKey | output |", "| --- | --- | --- |"]
    return "\n".join(head + rows) + "\n"


def _run(roster_rows, flow=FLOW, waivers=""):
    with tempfile.TemporaryDirectory() as tmp:
        module = Path(tmp) / "99999"
        arch = module / "contract"
        runtime = module / "blueprint" / "runtime"
        arch.mkdir(parents=True)
        runtime.mkdir(parents=True)
        (arch / "hld_flow.md").write_text(flow, encoding="utf-8")
        (runtime / "step_roster.md").write_text(_roster(roster_rows), encoding="utf-8")
        if waivers:
            (runtime / "unit_overrides.yaml").write_text(waivers, encoding="utf-8")
        r = subprocess.run(
            [sys.executable, str(SCRIPT), "--module-dir", str(module)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        return r.returncode, r.stdout + r.stderr


class RosterCoverageTest(unittest.TestCase):
    def test_missing_self_stage_fails(self):
        rc, out = _run(
            [
                "| start | `StartStep` | dd_step_start.md |",
                "| chip | `ChipStep` | dd_step_chip.md |",
                "| takefirst | `TakeFirstStep` | dd_step_takefirst.md |",
            ]
        )
        self.assertEqual(rc, 1, out)
        self.assertIn("mix_card", out)

    def test_full_coverage_passes(self):
        rc, out = _run(
            [
                "| start | `StartStep` | dd_step_start.md |",
                "| chip | `ChipStep` | dd_step_chip.md |",
                "| mixcard | `MixCardStep` | dd_step_mixcard.md |",
                "| takefirst | `TakeFirstStep` | dd_step_takefirst.md |",
            ]
        )
        self.assertEqual(rc, 0, out)

    def test_framework_reuse_step_not_required(self):
        roster = [
            "| start | `StartStep` | dd_step_start.md |",
            "| chip | `ChipStep` | dd_step_chip.md |",
            "| mixcard | `MixCardStep` | dd_step_mixcard.md |",
            "| takefirst | `TakeFirstStep` | dd_step_takefirst.md |",
        ]
        rc, out = _run(roster)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("tkong_tally", out)

    def test_derived_names_match_flow_and_unrelated_type_stays_rejected(self):
        flow = ("| Step | 前一步 | 后一步 |\n| --- | --- | --- |\n"
                "| banker_level | — | follow_banker_chip |\n"
                "| follow_banker_chip | banker_level | — |\n")
        rows = ["| bankerlevel | `BankerLevelStep` | dd_step_bankerlevel.md |",
                "| followbankerchip | `FollowBankerChipStep` | dd_step_followbankerchip.md |"]
        rc, out = _run(rows, flow)
        self.assertEqual(rc, 0, out)
        rc, out = _run(rows + ["| unknown | `UnknownStep` | dd_step_unknown.md |"], flow)
        self.assertEqual(rc, 1, out)
        self.assertIn("unknown", out)

    def test_waived_roster_row_is_not_dispatched(self):
        flow = ("| Step | 前一步 | 后一步 |\n| --- | --- | --- |\n"
                "| action | — | play |\n"
                "| play | action | — |\n")
        rows = ["| action | `ActionStep` | dd_step_action.md |",
                "| play | `PlayStep` | dd_step_play.md |"]
        waivers = "step_waivers:\n  action:\n    reason: 基线承接\n"
        rc, out = _run(rows, flow, waivers)
        self.assertEqual(rc, 0, out)
        types = __import__("json").loads(out)
        self.assertEqual(types, ["play"])


class CrossFeatureInputsTest(unittest.TestCase):
    def test_data_modules_receive_matching_unit_for_both_families(self):
        data_skill = SCRIPT.parent.parent.parent / "1-blueprint-data-skill"
        for family in ("game-mahjong", "game-zipai"):
            sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts" / "common"))
            from bootstrap import workspace_root
            config = yaml.safe_load((workspace_root() / "packs" / family / "stage-yaml" / data_skill.name / "data.yaml").read_text(encoding="utf-8"))
            data = next(entry for entry in config["modules"] if entry["type"] == "data")
            self.assertIn("run/<module>/blueprint/server/units.yaml", data["input_files"])
            self.assertNotIn("run/<module>/blueprint/server/unit_data.md", data["input_files"])

    def test_both_families_supply_shared_coordination_inputs(self):
        skill = SCRIPT.parent.parent
        sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts" / "common"))
        from bootstrap import workspace_root
        configs = [yaml.safe_load((workspace_root() / "packs" / family / "stage-yaml" / skill.name / "step.yaml").read_text(encoding="utf-8"))
                   for family in ("game-mahjong", "game-zipai")]
        must_read = {
            "run/<module>/blueprint/runtime/bindings.yaml",
            "run/<module>/blueprint/server/units.yaml",
        }
        lookup = {
            "run/<module>/brief/stages",
            "run/<module>/contract/hld_proto.md",
            "run/<module>/contract/runtime/baseline_manifest.yaml",
        }
        for config in configs:
            template = next(entry for entry in config["modules"] if entry["type"] == "<type>")
            self.assertLessEqual(must_read, set(template["input_files"]))
            self.assertTrue(lookup.isdisjoint(template["input_files"]))
            self.assertLessEqual(lookup, set(config["lookup_paths"]))
            self.assertNotIn("cross_feature", config)
            self.assertTrue(config["modules"])
            self.assertTrue(all(entry.get("input_files") for entry in config["modules"]))


if __name__ == "__main__":
    unittest.main()
