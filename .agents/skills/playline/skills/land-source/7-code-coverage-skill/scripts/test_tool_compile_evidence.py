import importlib.util
import json
from pathlib import Path


def load_checker():
    path = Path(__file__).with_name("tool-compile-evidence.py")
    spec = importlib.util.spec_from_file_location("compile_evidence", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_compile_evidence_needs_success_and_current_game_artifact(tmp_path, monkeypatch):
    checker = load_checker()
    monkeypatch.delenv("XC_LOCAL_COMPILE", raising=False)
    monkeypatch.setattr(checker, "profile_data", lambda: {})
    monkeypatch.setattr(checker, "layout_path", lambda root, key, **kw: root / "src" if key == "series_dir" else None)
    module = tmp_path / "run" / "12345"
    runtime = module / "land-source" / "runtime"
    runtime.mkdir(parents=True)
    (module.parent / "change.yaml").write_text("game_info:\n  game_id: '12345'\n", encoding="utf-8")
    root = tmp_path / "code"
    so = root / "out" / "so"
    so.mkdir(parents=True)
    (so / "lib99999-debug-Logic.1.so").write_text("other", encoding="utf-8")
    rounds = runtime / "compile_rounds.jsonl"
    rounds.write_text(json.dumps({"exit": 1}) + "\n", encoding="utf-8")
    args = ["--code-root", str(root), "--series", "series", "--game", "play", "--module-dir", str(module), "--out", str(tmp_path / "report.md"), "--gate"]
    assert checker.main(args) == 1
    (so / "lib12345-debug-Logic.1.so").write_text("target", encoding="utf-8")
    assert checker.main(args) == 1
    rounds.write_text(json.dumps({"exit": 0, "mode": "docker"}) + "\n", encoding="utf-8")
    assert checker.main(args) == 0
    rounds.write_text("invalid\n", encoding="utf-8")
    assert checker.main(args) == 1


def test_explicit_disable_skips_existing_artifact(tmp_path, monkeypatch):
    checker = load_checker()
    monkeypatch.delenv("XC_LOCAL_COMPILE", raising=False)
    monkeypatch.setattr(checker, "profile_data", lambda: {})
    monkeypatch.setattr(checker, "layout_path", lambda root, key, **kw: None)
    module = tmp_path / "12345"
    module.mkdir()
    (tmp_path / "change.yaml").write_text("local_compile: false\n", encoding="utf-8")
    args = ["--code-root", str(tmp_path), "--series", "series", "--game", "play", "--module-dir", str(module), "--out", str(tmp_path / "report.md"), "--gate"]
    assert checker.main(args) == 0
    assert "skip" in (tmp_path / "report.md").read_text(encoding="utf-8")
