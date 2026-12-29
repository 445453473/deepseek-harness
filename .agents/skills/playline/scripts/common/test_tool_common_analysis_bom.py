# -*- coding: utf-8 -*-
"""契约测试：analysis 内容哈希必须对 UTF-8 BOM 不敏感（编码统一不应触发 stale）。"""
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


class AnalysisBomHashTest(unittest.TestCase):
    def _hash(self, module_dir: Path, rel: str) -> str:
        return MODULE.inputs_hash(module_dir, [rel], ["check"])

    def test_bom_does_not_change_inputs_hash(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "contract").mkdir(parents=True)
            target = root / "contract" / "hld_flow.md"
            body = "# flow\n\n| a | b |\n".encode("utf-8")
            target.write_bytes(body)
            before = self._hash(root, "contract/hld_flow.md")
            target.write_bytes(b"\xef\xbb\xbf" + body)
            after = self._hash(root, "contract/hld_flow.md")
            self.assertEqual(before, after)

    def test_content_change_still_changes_hash(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "contract").mkdir(parents=True)
            target = root / "contract" / "hld_flow.md"
            target.write_bytes("# flow\n".encode("utf-8"))
            before = self._hash(root, "contract/hld_flow.md")
            target.write_bytes("# flow\n\n| a | b |\n".encode("utf-8"))
            self.assertNotEqual(before, self._hash(root, "contract/hld_flow.md"))

    def test_stable_bytes_strips_bom_only_for_text(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            md = root / "x.md"
            md.write_bytes(b"\xef\xbb\xbfabc")
            self.assertEqual(MODULE.stable_bytes(md), b"abc")
            proto = root / "x.proto"
            proto.write_bytes(b"\xef\xbb\xbfabc")
            self.assertEqual(MODULE.stable_bytes(proto), b"\xef\xbb\xbfabc")

    def test_missing_shard_keeps_latest_archive_pointer(self):
        with tempfile.TemporaryDirectory() as d:
            shards = Path(d)
            stale = shards / "_stale"
            stale.mkdir()
            older = stale / "dd_step_ckong.json"
            newer = stale / "dd_step_ckong.1.json"
            other = stale / "dd_step_chow.json"
            older.write_text("{}\n", encoding="utf-8")
            newer.write_text("{}\n", encoding="utf-8")
            other.write_text("{}\n", encoding="utf-8")
            os_utime = __import__("os").utime
            os_utime(older, (1, 10))
            os_utime(newer, (1, 20))
            found = MODULE.latest_archived_shard(shards, "dd_step_ckong")
            self.assertEqual(found, newer)
            self.assertIsNone(MODULE.latest_archived_shard(shards, "dd_step_c"))


if __name__ == "__main__":
    unittest.main()
