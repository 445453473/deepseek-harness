#!/usr/bin/env python3
"""契约测试：proto 基线位置。本轮 staging 优先，不读归档里的上一份。"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

COMMON = Path(__file__).resolve().parent
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

from tool_da_common import baseline_messages, proto_baseline_locations, series_proto_messages  # noqa: E402


class ProtoBaselineLocationTests(unittest.TestCase):
    def _env(self, tmp: str) -> Path:
        root = Path(tmp) / "xc"
        arch = root / "xtemp" / "42320" / "2-arch"
        arch.mkdir(parents=True)
        (root / "xtemp" / "change.yaml").write_text("game_info:\n  logic_series: hzmj\n", encoding="utf-8")
        return arch

    def test_locations_cover_durable_staging_legacy(self):
        with tempfile.TemporaryDirectory() as tmp:
            arch = self._env(tmp)
            loc = proto_baseline_locations(arch)
            self.assertEqual(loc["series"], "hzmj")
            self.assertEqual(loc["durable"].as_posix().split(".xflow/")[-1],
                             "xc/stable/series/hzmj/proto_baseline.json")
            self.assertIn("xtemp/stable/hzmj/42320/proto_baseline.json", loc["staging"].as_posix())
            self.assertIn("42320/2-arch/runtime/proto_baseline.json", loc["legacy"].as_posix())
            self.assertTrue(loc["waiver_durable"].as_posix().endswith("series/hzmj/proto_baseline_waiver.yaml"))
            self.assertIn("xtemp/stable/hzmj/42320/proto_baseline_waiver.yaml", loc["waiver_staging"].as_posix())

    def test_staging_wins_over_archived_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            arch = self._env(tmp)
            loc = proto_baseline_locations(arch)
            loc["staging"].parent.mkdir(parents=True)
            loc["staging"].write_text(json.dumps({"messages": {"MsgStaging": []}}), encoding="utf-8")
            loc["durable"].parent.mkdir(parents=True)
            loc["durable"].write_text(json.dumps({"messages": {"MsgDurable": []}}), encoding="utf-8")
            self.assertEqual(list(baseline_messages(arch)), ["MsgStaging"])

    def test_series_proto_is_visible_before_snapshot(self):
        import profile_yaml
        with tempfile.TemporaryDirectory() as tmp:
            arch = self._env(tmp)
            proto = Path(tmp) / "hzmj_protocol.proto"
            proto.write_text(
                "message MsgJuData {\n  int32 banker_level = 1;\n}\n",
                encoding="utf-8",
            )
            orig_fp, orig_pd = profile_yaml.file_path, profile_yaml.profile_data
            profile_yaml.file_path = lambda *args, **kwargs: proto
            profile_yaml.profile_data = lambda *args, **kwargs: {"code_root": tmp}
            try:
                self.assertEqual(series_proto_messages(arch), {"MsgJuData": ["banker_level"]})
                self.assertEqual(baseline_messages(arch), {})
            finally:
                profile_yaml.file_path = orig_fp
                profile_yaml.profile_data = orig_pd


if __name__ == "__main__":
    unittest.main()
