import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import importlib.util

def _load():
    spec = importlib.util.spec_from_file_location("m", Path(__file__).with_name("tool-da-baseline-scan.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

def test_scan(tmp_path):
    root = tmp_path / "src" / "game_demo"
    proto = root / "common_game" / "protocol"
    proto.mkdir(parents=True)
    (proto / "demo_protocol.proto").write_text('message MsgA { enum MSGID { NONE=0; ID=1281; } }\nmessage Helper { int32 x=1; }\n', encoding="utf-8")
    (root / "demoGame_server").mkdir()
    (root / "demoGame_server" / "game_com_hu.h").write_text("class DemoHuStep : public BoxHuStep {};\n", encoding="utf-8")
    m = _load()
    out = tmp_path / "baseline.md"
    import argparse
    argv = ["--code-root", str(tmp_path), "--series", "demo", "--game", "demoGame", "--out", str(out)]
    old = sys.argv; sys.argv = ["x"] + argv
    try:
        assert m.main() == 0
    finally:
        sys.argv = old
    text = out.read_text(encoding="utf-8")
    assert "MsgA" in text and "DemoHuStep" in text


def test_missing_baseline_is_reported_as_unknown(tmp_path, monkeypatch):
    m = _load()
    out = tmp_path / "baseline.md"
    monkeypatch.setattr(sys, "argv", ["scan", "--code-root", str(tmp_path),
                                      "--series", "demo", "--game", "demoGame", "--out", str(out)])
    assert m.main() == 0
    text = out.read_text(encoding="utf-8")
    assert "来源缺失" in text
    assert "- 无" not in text


def test_empty_message_scan_is_not_claimed_as_absence(tmp_path, monkeypatch):
    proto = tmp_path / "src/game_demo/common_game/protocol/demo_protocol.proto"
    proto.parent.mkdir(parents=True)
    proto.write_text("syntax = \"proto3\";\nmessage Demo { int32 value = 1; }\n", encoding="utf-8")
    m = _load()
    out = tmp_path / "baseline.md"
    monkeypatch.setattr(sys, "argv", ["scan", "--code-root", str(tmp_path),
                                      "--series", "demo", "--game", "demoGame", "--out", str(out)])
    assert m.main() == 0
    assert "未识别" in out.read_text(encoding="utf-8")
