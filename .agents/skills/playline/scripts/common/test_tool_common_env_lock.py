import importlib.util
import sys
import tempfile
from pathlib import Path

MODULE_PATH = Path(__file__).with_name("tool-common-env-lock.py")


def _load():
    spec = importlib.util.spec_from_file_location("env_lock_mod", MODULE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_hash_tree_stable_and_detects_change():
    mod = _load()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "skills"
        (root / "a").mkdir(parents=True)
        f = root / "a" / "x.md"
        f.write_text("v1", encoding="utf-8")
        first = mod._hash_tree(root)
        assert "a/x.md" in first
        f.write_text("v2", encoding="utf-8")
        second = mod._hash_tree(root)
        assert first["a/x.md"] != second["a/x.md"]
