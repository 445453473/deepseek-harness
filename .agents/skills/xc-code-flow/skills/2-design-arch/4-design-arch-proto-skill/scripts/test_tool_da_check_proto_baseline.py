# -*- coding: utf-8 -*-
from __future__ import annotations

import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("check_proto_baseline", HERE / "tool-da-check-proto-baseline.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)

SERIES_PROTO = """syntax = "proto3";
message MsgSettle {
    int32 end_type = 1;
    int32 extra = 2;
}
message MsgDropMe {
    int32 flag = 1;
}
"""
CANDIDATE_KEEP = """syntax = "proto3";
message MsgSettle {
    int32 end_type = 1;
    int32 extra = 2;
}
message MsgDropMe {
    int32 flag = 1;
}
"""
CANDIDATE_DROP = """syntax = "proto3";
message MsgSettle {
    int32 end_type = 1;
}
"""


class BaselineAutoFreezeTests(unittest.TestCase):
    def _env(self, tmp: str, candidate_text: str):
        root = Path(tmp)
        module_root = root / "xtemp" / "42320"
        arch = module_root / "2-arch"
        (arch / "protocol").mkdir(parents=True)
        (arch / "protocol" / "hzmj_protocol.proto").write_text(candidate_text, encoding="utf-8")
        code_root = root / "code"
        series_dir = code_root / "src" / "game_hzmj" / "common_game" / "protocol"
        series_dir.mkdir(parents=True)
        (series_dir / "hzmj_protocol.proto").write_text(SERIES_PROTO, encoding="utf-8")
        (root / "change.yaml").write_text("logic_series: hzmj\n", encoding="utf-8")
        return arch, code_root

    def _run(self, arch: Path, code_root: Path) -> int:
        old = sys.argv
        sys.argv = [
            "tool-da-check-proto-baseline.py",
            "--module-dir", str(arch),
            "--code-root", str(code_root),
            "--series", "hzmj",
            "--action", "check",
            "--change-yaml", str(code_root.parent / "change.yaml"),
            "--gate",
        ]
        try:
            with patch.object(MODULE, "file_path", return_value=code_root / "src/game_hzmj/common_game/protocol/hzmj_protocol.proto"):
                return MODULE.main()
        finally:
            sys.argv = old

    def test_auto_freezes_and_passes_when_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            arch, code_root = self._env(tmp, CANDIDATE_KEEP)
            self.assertEqual(self._run(arch, code_root), 0)

    def test_auto_freeze_then_flags_removal(self):
        with tempfile.TemporaryDirectory() as tmp:
            arch, code_root = self._env(tmp, CANDIDATE_DROP)
            self.assertEqual(self._run(arch, code_root), 1)

    def test_empty_shell_candidate_is_rejected(self):
        """系列复用时模块候选出现窗空壳即违规：sync 会覆盖现网系列。"""
        with tempfile.TemporaryDirectory() as tmp:
            arch, code_root = self._env(tmp, 'syntax = "proto3";\n')
            self.assertEqual(self._run(arch, code_root), 1)

    def test_freeze_overwrites_previous_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            arch, code_root = self._env(tmp, CANDIDATE_KEEP)
            (arch.parent.parent / "change.yaml").write_text("logic_series: hzmj\n", encoding="utf-8")
            staging = MODULE.proto_baseline_locations(arch)["staging"]
            staging.parent.mkdir(parents=True, exist_ok=True)
            staging.write_text('{"messages": {"MsgOld": []}, "enums": []}\n', encoding="utf-8")
            old = sys.argv
            sys.argv = [
                "tool-da-check-proto-baseline.py",
                "--module-dir", str(arch),
                "--code-root", str(code_root),
                "--series", "hzmj",
                "--action", "freeze",
                "--change-yaml", str(code_root.parent / "change.yaml"),
            ]
            try:
                with patch.object(MODULE, "file_path", return_value=code_root / "src/game_hzmj/common_game/protocol/hzmj_protocol.proto"):
                    self.assertEqual(MODULE.main(), 0)
            finally:
                sys.argv = old
            text = staging.read_text(encoding="utf-8")
            self.assertIn("MsgSettle", text)
            self.assertNotIn("MsgOld", text)

    def test_uses_configured_protocol_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "custom" / "gm.proto"
            with patch.object(MODULE, "file_path", return_value=path) as resolve:
                self.assertEqual(MODULE.proto_path(Path(tmp), "series"), path)
                resolve.assert_called_once_with(Path(tmp), "common_proto", series="series")



if __name__ == "__main__":
    unittest.main()
