import importlib.util, sys
from pathlib import Path

def _load():
    spec=importlib.util.spec_from_file_location("m", Path(__file__).with_name("tool-ci-check-existing-code.py"))
    m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

def test_detect_change(tmp_path):
    root=tmp_path/"src"/"game_hzmj"; (root/"common_game").mkdir(parents=True); (root/"xiaoshanmj_server").mkdir()
    f=root/"xiaoshanmj_server"/"a.cpp"; f.write_text("int a;\n",encoding="utf-8")
    m=_load(); old=sys.argv
    try:
        sys.argv=["x","--module-dir",str(tmp_path),"--code-root",str(tmp_path),"--series","hzmj","--game","xiaoshanmj","--snapshot"]; assert m.main()==0
        f.write_text("int b;\n",encoding="utf-8")
        sys.argv=["x","--module-dir",str(tmp_path),"--code-root",str(tmp_path),"--series","hzmj","--game","xiaoshanmj","--check","--gate"]; assert m.main()==1
    finally: sys.argv=old

def _run(module, code, *extra):
    import importlib.util, sys
    from pathlib import Path as _P
    spec = importlib.util.spec_from_file_location("m2", _P(__file__).with_name("tool-ci-check-existing-code.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    old = sys.argv
    try:
        sys.argv = ["x", "--module-dir", str(module), "--code-root", str(code),
                    "--series", "hzmj", "--game", "xiaoshanmj", *extra]
        return m.main()
    finally:
        sys.argv = old


def test_run_root_rejected(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    assert _run(run, tmp_path, "--check", "--gate") == 1
    assert not (run / "land-source").exists()

def test_missing_snapshot_fails(tmp_path):
    root = tmp_path / "src" / "game_hzmj"
    (root / "common_game").mkdir(parents=True)
    (root / "xiaoshanmj_server").mkdir()
    (root / "xiaoshanmj_server" / "a.cpp").write_text("int a;\n", encoding="utf-8")
    assert _run(tmp_path, tmp_path, "--check", "--gate") == 1
    report = tmp_path / "land-source" / "runtime" / "existing_code_check.md"
    assert "缺快照" in report.read_text(encoding="utf-8")


def test_legacy_empty_snapshot_fails(tmp_path):
    root = tmp_path / "src" / "game_hzmj"
    (root / "common_game").mkdir(parents=True)
    (root / "xiaoshanmj_server").mkdir()
    state = tmp_path / "land-source" / "runtime" / "existing_code_hashes.json"
    state.parent.mkdir(parents=True)
    state.write_text("{}", encoding="utf-8")
    assert _run(tmp_path, tmp_path, "--check", "--gate") == 1


def test_versioned_empty_snapshot_passes(tmp_path):
    root = tmp_path / "src" / "game_hzmj"
    (root / "common_game").mkdir(parents=True)
    (root / "xiaoshanmj_server").mkdir()
    state = tmp_path / "land-source" / "runtime" / "existing_code_hashes.json"
    state.parent.mkdir(parents=True)
    state.write_text('{"version": 1, "series": "hzmj", "game": "xiaoshanmj", "files": {}}', encoding="utf-8")
    assert _run(tmp_path, tmp_path, "--check", "--gate") == 0

def test_authorized_change_passes(tmp_path):
    root = tmp_path / "src" / "game_hzmj"
    (root / "common_game").mkdir(parents=True)
    (root / "xiaoshanmj_server").mkdir()
    f = root / "xiaoshanmj_server" / "a.cpp"
    f.write_text("int a;\n", encoding="utf-8")
    assert _run(tmp_path, tmp_path, "--snapshot") == 0
    f.write_text("int b;\n", encoding="utf-8")
    auth = tmp_path / "land-source" / "runtime" / "code_auth_allow.yaml"
    auth.parent.mkdir(parents=True, exist_ok=True)
    auth.write_text('allows:\n- path: "xiaoshanmj_server/a.cpp"\n  action: modify\n  evidence: "user ok 2026-11-18"\n', encoding="utf-8")
    assert _run(tmp_path, tmp_path, "--check", "--gate") == 0


def test_resnapshot_after_modify_refused(tmp_path):
    root = tmp_path / "src" / "game_hzmj"
    (root / "common_game").mkdir(parents=True)
    (root / "xiaoshanmj_server").mkdir()
    f = root / "xiaoshanmj_server" / "a.cpp"
    f.write_text("int a;\n", encoding="utf-8")
    assert _run(tmp_path, tmp_path, "--snapshot") == 0
    f.write_text("int b;\n", encoding="utf-8")
    assert _run(tmp_path, tmp_path, "--snapshot") == 2
    assert _run(tmp_path, tmp_path, "--snapshot", "--force", "--reason", "user approved rebaseline") == 0


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _own(module, series_state="existing"):
    _write(
        module / "land-source" / "runtime" / "code_ownership.yaml",
        "series_state: %s\nwritable:\n- game_hzmj/xiaoshanmj_server\nreadonly:\n- game_hzmj\n" % series_state,
    )


def _auth(module, rel):
    _write(
        module / "land-source" / "runtime" / "code_auth_allow.yaml",
        'allows:\n- path: "%s"\n  action: modify\n  evidence: "test"\n' % rel,
    )


def test_check_file_writable_with_auth(tmp_path):
    f = tmp_path / "src" / "game_hzmj" / "xiaoshanmj_server" / "a.cpp"
    _write(f, "int a;\n")
    _own(tmp_path)
    _auth(tmp_path, "xiaoshanmj_server/a.cpp")
    assert _run(tmp_path, tmp_path, "--check-file", str(f)) == 0


def test_check_file_writable_without_auth(tmp_path):
    f = tmp_path / "src" / "game_hzmj" / "xiaoshanmj_server" / "b.cpp"
    _write(f, "int b;\n")
    _own(tmp_path)
    assert _run(tmp_path, tmp_path, "--check-file", str(f)) == 1


def test_check_file_readonly_with_auth(tmp_path):
    f = tmp_path / "src" / "game_hzmj" / "common_game" / "c.h"
    _write(f, "#pragma once\n")
    _own(tmp_path)
    _auth(tmp_path, "common_game/c.h")
    assert _run(tmp_path, tmp_path, "--check-file", str(f)) == 1


def test_check_file_new_writable_allowed(tmp_path):
    f = tmp_path / "src" / "game_hzmj" / "xiaoshanmj_server" / "new.cpp"
    _own(tmp_path)
    assert _run(tmp_path, tmp_path, "--check-file", str(f)) == 0


def test_check_file_new_readonly_blocked(tmp_path):
    f = tmp_path / "src" / "game_hzmj" / "common_game" / "new.h"
    _own(tmp_path)
    assert _run(tmp_path, tmp_path, "--check-file", str(f)) == 1


def test_check_file_missing_ownership_with_auth(tmp_path):
    f = tmp_path / "src" / "game_hzmj" / "xiaoshanmj_server" / "a.cpp"
    _write(f, "int a;\n")
    _auth(tmp_path, "xiaoshanmj_server/a.cpp")
    assert _run(tmp_path, tmp_path, "--check-file", str(f)) == 0


def test_check_file_outside_root_blocked(tmp_path):
    f = tmp_path / "other" / "a.cpp"
    _write(f, "int a;\n")
    _own(tmp_path)
    assert _run(tmp_path, tmp_path, "--check-file", str(f)) == 1


def test_check_file_resolves_run_module(tmp_path):
    f = tmp_path / "src" / "game_hzmj" / "xiaoshanmj_server" / "a.cpp"
    _write(f, "int a;\n")
    _write(tmp_path / "change.yaml", 'game_info:\n  game_id: "m1"\n')
    _own(tmp_path / "m1")
    _auth(tmp_path / "m1", "xiaoshanmj_server/a.cpp")
    assert _run(tmp_path, tmp_path, "--check-file", str(f)) == 0
