# -*- coding: utf-8 -*-
"""契约测试：输入回到旧版时从 _stale 恢复分片，避免无关分片全量重跑。"""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "tool-common-analysis.py"
SPEC = importlib.util.spec_from_file_location("tool_common_analysis_restore", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class RestoreArchivedShardTest(unittest.TestCase):
    def _prepare(self, tmp: str):
        module_dir = Path(tmp) / "xtemp" / "1"
        module_dir.mkdir(parents=True)
        (module_dir / "x.md").write_text("x", encoding="utf-8")
        shards = module_dir / "shards"
        stale = shards / "_stale"
        stale.mkdir(parents=True)
        checklist = ["a"]
        inputs_hash = MODULE.inputs_hash(module_dir, ["x.md"], checklist)
        payload = {"shard": "flow", "inputs_hash": inputs_hash, "deps_hash": "d"}
        (stale / "flow.json").write_text(json.dumps(payload), encoding="utf-8")
        return module_dir, shards, checklist, inputs_hash

    def test_restore_when_subject_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            module_dir, shards, checklist, inputs_hash = self._prepare(tmp)
            got = MODULE.restore_archived_shard(
                shards, "flow", module_dir, ["x.md"], ["x.md"], checklist
            )
            self.assertEqual(got.get("inputs_hash"), inputs_hash)
            self.assertTrue((shards / "flow.json").is_file())

    def test_skip_when_subject_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            module_dir, shards, checklist, _ = self._prepare(tmp)
            (module_dir / "x.md").write_text("changed", encoding="utf-8")
            got = MODULE.restore_archived_shard(
                shards, "flow", module_dir, ["x.md"], ["x.md"], checklist
            )
            self.assertEqual(got, {})
            self.assertFalse((shards / "flow.json").is_file())

    def test_skip_archived_cross_file_result_without_dependency_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            module_dir, shards, checklist, inputs_hash = self._prepare(tmp)
            payload = {"shard": "flow", "inputs_hash": inputs_hash, "dependency_files": ["y.md"]}
            (shards / "_stale" / "flow.json").write_text(json.dumps(payload), encoding="utf-8")
            got = MODULE.restore_archived_shard(shards, "flow", module_dir, ["x.md"], ["x.md"], checklist)
            self.assertEqual(got, {})


if __name__ == "__main__":
    unittest.main(verbosity=2)
