import json
import subprocess
import sys
import tempfile
from pathlib import Path

SIM = Path(__file__).with_name("tool-ci-check-simulator.py")


def _layout(root: Path, msgs):
    code = root
    proto = code / "src" / "game_hzmj" / "common_game" / "protocol" / "hzmj_protocol.proto"
    proto.parent.mkdir(parents=True)
    proto.write_text(
        'syntax = "proto3";\n'
        'message MsgGameConfig { enum MSGID { NONE = 0; ID = 1281; } }\n'
        'message MsgSettle { enum MSGID { NONE = 0; ID = 1282; } }\n', encoding="utf-8")
    cfg = code / "proj_win32" / "simulator" / "config" / "hzmj" / "hzmjong_server" / "simulator_client.json"
    cfg.parent.mkdir(parents=True)
    cfg.write_text(json.dumps({"messages": msgs}), encoding="utf-8")


def test_simulator_ok():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _layout(root, {"1281": "hzmj_protocol.MsgGameConfig", "1282": "hzmj_protocol.MsgSettle"})
        r = subprocess.run([sys.executable, str(SIM), "--code-root", str(root), "--series", "hzmj",
                            "--game", "hzmjong", "--gate"], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout


def test_simulator_mismatch_fails():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _layout(root, {"1281": "hzmj_protocol.MsgWrong"})
        r = subprocess.run([sys.executable, str(SIM), "--code-root", str(root), "--series", "hzmj",
                            "--game", "hzmjong", "--gate"], capture_output=True, text=True)
        assert r.returncode == 1
