# -*- coding: utf-8 -*-
import importlib.util
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location("cc_sync", _HERE / "tool-cc-sync-proto-to-code-root.py")
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


class SyncProtoTests(unittest.TestCase):
    def _env(self, d: str):
        root = Path(d)
        module = root / "xtemp" / "1" / "2-arch"
        (module / "protocol").mkdir(parents=True)
        (module / "protocol" / "hzmj_protocol.proto").write_text(
            'syntax = "proto3";\nenum HZMJ_XYID { HZMJ_NONE = 0; }\n', encoding="utf-8")
        (module / "protocol" / "xiaoshanmj_protocol.proto").write_text(
            'syntax = "proto3";\nmessage MsgConfig { int32 x = 1; }\n', encoding="utf-8")
        code_root = root / "code"
        dest = code_root / "series" / "common_game" / "protocol"
        dest.mkdir(parents=True)
        series = dest / "hzmj_protocol.proto"
        series.write_text('syntax = "proto3";\nmessage MsgJuData { int32 x = 1; }\n', encoding="utf-8")
        _MOD._series_dir = lambda cr, s: code_root / "series"
        _MOD._game_dir = lambda cr, s, g: code_root / "game"
        return module, code_root, series

    def test_series_skipped_by_default(self):
        with tempfile.TemporaryDirectory() as d:
            module, code_root, series = self._env(d)
            old = series.read_text(encoding="utf-8")
            rc = _MOD.main(["--module-dir", str(module), "--code-root", str(code_root),
                            "--series", "hzmj", "--game", "xiaoshanmj"])
            self.assertEqual(rc, 0)
            self.assertEqual(series.read_text(encoding="utf-8"), old)
            self.assertTrue((code_root / "game" / "protocol" / "xiaoshanmj_protocol.proto").is_file())

    def test_series_overwrite_with_flag(self):
        with tempfile.TemporaryDirectory() as d:
            module, code_root, series = self._env(d)
            rc = _MOD.main(["--module-dir", str(module), "--code-root", str(code_root),
                            "--series", "hzmj", "--game", "xiaoshanmj", "--allow-series-overwrite"])
            self.assertEqual(rc, 0)
            self.assertNotIn("MsgJuData", series.read_text(encoding="utf-8"))
