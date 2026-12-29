import importlib.util
from pathlib import Path


def load_checker():
    path = Path(__file__).with_name("tool-da-check-proto-synced.py")
    spec = importlib.util.spec_from_file_location("proto_synced", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_sync_check_rejects_empty_and_matches_sync_path(tmp_path, monkeypatch):
    checker = load_checker()
    arch = tmp_path / "arch"
    source = arch / "protocol"
    source.mkdir(parents=True)
    root = tmp_path / "code"
    monkeypatch.setattr(checker._SYNC, "layout_path", lambda root, key, **kw: root / ("common" if key == "common_dir" else kw.get("game", "")))
    args = ["--module-dir", str(arch), "--code-root", str(root), "--series", "game_test", "--game", "play_server"]
    assert checker.main(args) == 1
    (source / "play_protocol.proto").write_text("syntax", encoding="utf-8")
    target = root / "play" / "protocol" / "play_protocol.proto"
    target.parent.mkdir(parents=True)
    target.write_text("syntax", encoding="utf-8")
    assert checker.main(args) == 0
    target.write_text("different", encoding="utf-8")
    assert checker.main(args) == 1


def test_sync_and_check_use_same_series_and_game_destinations(tmp_path, monkeypatch):
    checker = load_checker()
    arch = tmp_path / "arch"
    source = arch / "protocol"
    source.mkdir(parents=True)
    root = tmp_path / "code"
    def layout(root, key, **kw):
        return root / {"common_dir": "shared", "series_dir": "series", "game_dir": kw.get("game", "")}[key]
    monkeypatch.setattr(checker._SYNC, "layout_path", layout)
    (source / "test_protocol.proto").write_text("series", encoding="utf-8")
    (source / "play_protocol.proto").write_text("game", encoding="utf-8")
    args = ["--module-dir", str(arch), "--code-root", str(root), "--series", "game_test", "--game", "play_server"]
    assert checker._SYNC.main(args) == 0
    assert (root / "shared" / "protocol" / "test_protocol.proto").is_file()
    assert (root / "play" / "protocol" / "play_protocol.proto").is_file()
    assert checker.main(args) == 0
