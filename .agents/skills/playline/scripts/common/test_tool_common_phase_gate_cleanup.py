# -*- coding: utf-8 -*-
"""阶段收口清理：cleanup.yaml 命中的一次性中间物删除，白名单外不动。"""

from __future__ import annotations

import hashlib
import importlib.util
import tempfile
import unittest
from pathlib import Path

import yaml

SCRIPT = Path(__file__).resolve().parent / "tool-common-phase-gate.py"
SPEC = importlib.util.spec_from_file_location("phase_gate_cleanup", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class CleanupStageTest(unittest.TestCase):
    def test_remove_declared_and_stale_keep_rest(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d) / "42332"
            stage = module / "contract"
            runtime = stage / "runtime"
            (runtime / "slots").mkdir(parents=True)
            (runtime / "slots" / "chunk_01.yaml").write_text("x", encoding="utf-8")
            (runtime / "registry_input").mkdir()
            (runtime / "registry_input" / "chunk_01.json").write_text("x", encoding="utf-8")
            (runtime / "registry_input" / "manifest.json").write_text("{}", encoding="utf-8")
            (runtime / "stale_keep.yaml").write_text("k", encoding="utf-8")
            (runtime / "analysis" / "shards" / "_stale").mkdir(parents=True)
            (runtime / "analysis" / "shards" / "_stale" / "a.json").write_text("x", encoding="utf-8")
            (runtime / ".cleanup.yaml").write_text(
                "version: 1\nremove:\n  - slots/\n  - registry_input/chunk_*.json\n",
                encoding="utf-8",
            )

            removed = MODULE.cleanup_stage(module, "contract")

            self.assertIn("slots", removed)
            self.assertIn("registry_input/chunk_01.json", removed)
            self.assertTrue((runtime / "registry_input" / "manifest.json").is_file())
            self.assertTrue((runtime / "stale_keep.yaml").is_file())
            self.assertFalse((runtime / "analysis" / "shards" / "_stale").exists())

    def test_no_cleanup_yaml_still_drops_stale(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d) / "42332"
            stage = module / "contract"
            stale = stage / "runtime" / "analysis" / "shards" / "_stale"
            stale.mkdir(parents=True)
            (stale / "a.json").write_text("x", encoding="utf-8")
            keep = stage / "runtime" / "registry.yaml"
            keep.write_text("v: 1\n", encoding="utf-8")

            MODULE.cleanup_stage(module, "contract")

            self.assertFalse(stale.exists())
            self.assertTrue(keep.is_file())

    def test_cleanup_drops_previous_output_when_registered_result_remains(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d) / "42355"
            runtime = module / "contract" / "runtime"
            shards = runtime / "analysis" / "shards"
            stale = shards / "_stale"
            stale.mkdir(parents=True)
            current = shards / "config.json"
            current.write_text('{"shard":"config"}\n', encoding="utf-8")
            digest = hashlib.sha256(current.read_bytes()).hexdigest()
            (stale / "config.json").write_text('{"shard":"config","findings":[]}\n', encoding="utf-8")
            changed = shards / "flow.json"
            changed.write_text('{"shard":"flow","now":1}\n', encoding="utf-8")
            outside = runtime / "analysis" / "kept.json"
            outside.write_text("keep\n", encoding="utf-8")
            units = runtime / "analysis" / "units.yaml"
            units.write_text(yaml.safe_dump({
                "shards": [
                    {"id": "config", "output": str(current), "result_sha256": digest,
                     "previous_output": str(stale / "config.json")},
                    {"id": "flow", "output": str(changed), "result_sha256": "0" * 64,
                     "previous_output": str(stale / "flow.json")},
                    {"id": "fan", "output": str(current), "result_sha256": digest,
                     "previous_output": str(outside)},
                ],
            }, allow_unicode=True, sort_keys=False), encoding="utf-8")

            MODULE.cleanup_stage(module, "contract")

            doc = yaml.safe_load(units.read_text(encoding="utf-8"))
            by_id = {row["id"]: row for row in doc["shards"]}
            self.assertEqual(by_id["config"]["previous_output"], "")
            self.assertEqual(by_id["flow"]["previous_output"], str(stale / "flow.json"))
            self.assertEqual(by_id["fan"]["previous_output"], str(outside))
            self.assertFalse(stale.exists())


if __name__ == "__main__":
    unittest.main()
