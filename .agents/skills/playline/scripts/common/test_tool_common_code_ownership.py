import importlib.util
from pathlib import Path


def _load():
    path = Path(__file__).with_name("tool-common-code-ownership.py")
    spec = importlib.util.spec_from_file_location("tool_common_code_ownership", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_owner_of_writable_and_readonly():
    mod = _load()
    doc = {"writable": ["game_x/game_server"], "readonly": ["game_x", "frame"]}
    assert mod.owner_of("game_x/game_server/a.cpp", doc) == "writable"
    assert mod.owner_of("game_x/common_game/b.cpp", doc) == "readonly"
    assert mod.owner_of("frame/base/c.cpp", doc) == "readonly"
    assert mod.owner_of("other/d.cpp", doc) == "unknown"


def test_has_messages_detects_proto():
    mod = _load()
    assert mod.PROTO_MSG.search("message MsgFoo {\n}")
    assert not mod.PROTO_MSG.search("// message MsgFoo {")


def test_recheck_limit_default_and_change_override(tmp_path, monkeypatch):
    mod = _load()
    monkeypatch.setattr(mod, "layout_path", lambda *_a, **_kw: None)
    cfg = {"game_info": {"logic_series": "series", "logic_game": "game"}}
    monkeypatch.setattr(mod, "_change", lambda _repo: cfg)
    module = tmp_path / "module"
    assert mod.build(tmp_path, module)["limits"]["recheck_rounds"] == 5
    cfg["limits"] = {"recheck_rounds": 3}
    assert mod.build(tmp_path, module)["limits"]["recheck_rounds"] == 3
    cfg["limits"] = {"recheck_rounds": 0}
    assert mod.build(tmp_path, module)["limits"]["recheck_rounds"] == 0


def test_first_play_is_new_even_if_scaffold_proto_has_messages(tmp_path, monkeypatch):
    mod = _load()
    src = tmp_path / "src"
    series_dir = src / "game_ynmjong"
    common = series_dir / "common_game"
    game_dir = series_dir / "feixiaoji_server"
    frame = src / "mah_frame"
    common.mkdir(parents=True)
    game_dir.mkdir()
    frame.mkdir()
    (common / "ynmjong_protocol.proto").write_text(
        "enum YNMJONG_XYID {\n FIRST = 1280;\n LAST = 1536;\n YNMJONG_RELINK_SCENE = 1400;\n}\n"
        "message MsgGameConfig { int32 a = 1; }\n",
        encoding="utf-8",
    )

    def layout_path(_root, key, *, series="", game=""):
        return {
            "series_dir": series_dir,
            "common_dir": common,
            "game_dir": game_dir,
            "frame_dir": frame,
        }.get(key)

    monkeypatch.setattr(mod, "layout_path", layout_path)
    monkeypatch.setattr(mod, "_change", lambda _repo: {
        "game_info": {"logic_series": "ynmjong", "logic_game": "feixiaoji"},
        "project_info": {"server_code_root": str(tmp_path)},
    })
    doc = mod.build(tmp_path, tmp_path / "42355")
    assert doc["series_state"] == "new"
    assert any(p.endswith("common_game") for p in doc["writable"])
    assert "game_ynmjong" not in doc["readonly"]

    (series_dir / "kunming_server").mkdir()
    doc = mod.build(tmp_path, tmp_path / "42355")
    assert doc["series_state"] == "existing"
    assert "game_ynmjong" in doc["readonly"]
    assert not any(p.endswith("common_game") for p in doc["writable"])


def test_later_stage_reuses_arch_ownership(tmp_path, monkeypatch):
    import sys
    mod = _load()
    module = tmp_path / "module"
    runtime = module / "contract" / "runtime"
    runtime.mkdir(parents=True)
    (runtime / "code_ownership.yaml").write_text(
        "series_state: new\nwritable: [game]\nreadonly: [frame]\n", encoding="utf-8")
    monkeypatch.setattr(mod, "_repo_root", lambda: tmp_path)
    monkeypatch.setattr(mod, "build", lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("must not rescan")))
    monkeypatch.setattr(sys, "argv", ["tool", "--module-dir", str(module), "--stage", "blueprint"])
    assert mod.main() == 0
    text = (module / "blueprint/runtime/code_ownership.yaml").read_text(encoding="utf-8")
    assert "series_state: new" in text


def test_design_stage_writes_local_ownership(tmp_path, monkeypatch):
    import sys
    mod = _load()
    module = tmp_path / "module"
    module.mkdir()
    monkeypatch.setattr(mod, "_repo_root", lambda: tmp_path)
    monkeypatch.setattr(mod, "build", lambda _repo, _module: {"series_state": "existing", "writable": ["game"], "readonly": ["frame"]})
    monkeypatch.setattr(sys, "argv", ["tool", "--module-dir", str(module), "--stage", "blueprint"])
    assert mod.main() == 0
    assert (module / "blueprint/runtime/code_ownership.yaml").is_file()
    assert not (module / "contract").exists()
