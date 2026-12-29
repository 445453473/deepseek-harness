# -*- coding: utf-8 -*-
"""契约测试：分片失效只看本片 subject，context 变更不触发重跑；过期分片只归档不删除。"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "tool-common-analysis.py"
SPEC = importlib.util.spec_from_file_location("tool_common_analysis", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)

CHECK = ["check"]


class RefreshActionTest(unittest.TestCase):
    def test_existing_conclusion_does_not_ask_for_a_full_rewrite(self):
        text = MODULE.refresh_action(True)
        self.assertIn("targeted", text)
        self.assertNotIn("需重新 prepare + 分析", text)

    def test_first_analysis_still_asks_for_prepare(self):
        self.assertEqual(MODULE.refresh_action(False), "需重新 prepare + 分析")


class ShardHashScopeTest(unittest.TestCase):
    def _layout(self, root: Path):
        (root / "contract").mkdir(parents=True)
        subject = root / "contract" / "registry.yaml"
        ctx = root / "contract" / "truth_index.yaml"
        subject.write_text("version: 1\n", encoding="utf-8")
        ctx.write_text("version: 1\n", encoding="utf-8")
        return subject, ctx

    def test_context_change_does_not_stale_shard(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            subject, ctx = self._layout(root)
            rel_subject = "contract/registry.yaml"
            rel_ctx = "contract/truth_index.yaml"
            stored = MODULE.inputs_hash(root, [rel_subject], CHECK)
            ctx.write_text("version: 2\n", encoding="utf-8")
            self.assertTrue(
                MODULE.shard_hash_matches(
                    root, [rel_subject], [rel_ctx, rel_subject], CHECK, stored
                )
            )

    def test_subject_change_stales_shard(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            subject, ctx = self._layout(root)
            rel_subject = "contract/registry.yaml"
            rel_ctx = "contract/truth_index.yaml"
            stored = MODULE.inputs_hash(root, [rel_subject], CHECK)
            subject.write_text("version: 2\n", encoding="utf-8")
            self.assertFalse(
                MODULE.shard_hash_matches(
                    root, [rel_subject], [rel_ctx, rel_subject], CHECK, stored
                )
            )

    def test_legacy_full_inputs_hash_needs_explicit_optin(self):
        """hash_version=2 起默认只认 subject；旧 units 用 legacy=True 兼容。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            subject, ctx = self._layout(root)
            rel_subject = "contract/registry.yaml"
            rel_ctx = "contract/truth_index.yaml"
            stored = MODULE.inputs_hash(root, [rel_ctx, rel_subject], CHECK)
            self.assertFalse(
                MODULE.shard_hash_matches(
                    root, [rel_subject], [rel_ctx, rel_subject], CHECK, stored
                )
            )
            self.assertTrue(
                MODULE.shard_hash_matches(
                    root, [rel_subject], [rel_ctx, rel_subject], CHECK, stored, legacy=True
                )
            )


class StaleArchiveTest(unittest.TestCase):
    def test_archive_keeps_previous_result(self):
        with tempfile.TemporaryDirectory() as d:
            shards = Path(d) / "shards"
            shards.mkdir()
            out = shards / "config.json"
            out.write_text("{}", encoding="utf-8")
            MODULE.archive_stale_shard(out, shards)
            self.assertEqual(out.read_text(encoding="utf-8"), "{}")
            self.assertTrue((shards / "_stale" / "config.json").is_file())

    def test_archive_series_numbering(self):
        with tempfile.TemporaryDirectory() as d:
            shards = Path(d) / "shards"
            shards.mkdir()
            (shards / "_stale").mkdir()
            (shards / "_stale" / "config.json").write_text("old", encoding="utf-8")
            out = shards / "config.json"
            out.write_text("new", encoding="utf-8")
            archived = MODULE.archive_stale_shard(out, shards)
            self.assertEqual(archived.name, "config.1.json")
            self.assertEqual((shards / "_stale" / "config.json").read_text(encoding="utf-8"), "old")
            self.assertEqual(archived.read_text(encoding="utf-8"), "new")
            self.assertEqual(out.read_text(encoding="utf-8"), "new")


if __name__ == "__main__":
    unittest.main()
