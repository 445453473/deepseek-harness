import importlib.util
from pathlib import Path

import pytest


def load_module():
    path = Path(__file__).with_name("tool-ci-backup-codegen-artifacts.py")
    spec = importlib.util.spec_from_file_location("backup_codegen", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_explicit_backup_root_must_be_outside_repo(tmp_path):
    module = load_module()
    with pytest.raises(ValueError):
        module.backup_root("1", "stamp", str(module._repo_root() / "backup"))
    assert module.backup_root("1", "stamp", str(tmp_path)) == tmp_path.resolve() / "1" / "land-source" / "stamp"
