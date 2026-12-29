import importlib.util
from pathlib import Path

MODULE_PATH = Path(__file__).with_name("tool-common-gate-deps.py")


def _load():
    spec = importlib.util.spec_from_file_location("gate_deps_mod", MODULE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_match_module_dir_placeholder():
    mod = _load()
    assert mod.match("x/blueprint/runtime/bindings.yaml",
                     "{module_dir}/blueprint/runtime/*.yaml", "x")
    assert not mod.match("x/blueprint/runtime/bindings.yaml",
                         "{module_dir}/blueprint/server/*.md", "x")
