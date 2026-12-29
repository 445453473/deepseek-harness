# -*- coding: utf-8 -*-
import importlib.util
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location("emit_shell", _HERE / "tool-da-emit-proto-shell.py")
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)

WINDOW = """| 键 | 值 |
| --- | --- |
| series_first | 1280 |
| series_last | 1536 |
| relink_begin | 1480 |
| next_ordinary | 1300 |
| play_first | 2080 |
| play_last | 2136 |
"""


class EmitSeriesExistingTests(unittest.TestCase):
    def test_existing_series_skips_series_shell(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d) / "contract"
            (module / "runtime").mkdir(parents=True)
            (module / "runtime" / "xyid_window.md").write_text(WINDOW, encoding="utf-8")
            series_proto = Path(d) / "hzmj_protocol.proto"
            series_proto.write_text('syntax = "proto3";\nmessage MsgJuData { int32 x = 1; }\n', encoding="utf-8")
            old = _MOD.series_proto_in_code_root
            _MOD.series_proto_in_code_root = lambda code_root, series: series_proto
            try:
                rc = _MOD.main(["--module-dir", str(module), "--series", "hzmj",
                                "--game", "xiaoshanmj", "--play-only", "--code-root", d])
            finally:
                _MOD.series_proto_in_code_root = old
            self.assertEqual(rc, 0)
            self.assertFalse((module / "protocol" / "hzmj_protocol.proto").exists())
            self.assertTrue((module / "protocol" / "xiaoshanmj_protocol.proto").is_file())
