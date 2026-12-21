import subprocess
from pathlib import Path

import init_xcodedev as init


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def test_git_file_and_parent_are_distinguished(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    git("init", cwd=repo)
    nested = repo / "nested"
    nested.mkdir()
    assert init.is_git_repo(str(repo))
    assert not init.is_git_repo(str(nested))
    worktree = tmp_path / "worktree"
    git("-c", "user.name=test", "-c", "user.email=test@example.com",
        "commit", "--allow-empty", "-m", "initial", cwd=repo)
    git("worktree", "add", "-b", "other", str(worktree), cwd=repo)
    assert (worktree / ".git").is_file()
    assert init.is_git_repo(str(worktree))


def test_update_checks_dirty_before_any_fetch(tmp_path, monkeypatch):
    base = tmp_path / "game"
    repo = base / "client"
    repo.mkdir(parents=True)
    git("init", cwd=repo)
    (repo / "local.txt").write_text("local", encoding="utf-8")
    monkeypatch.setattr(init, "XCODEDEV", str(tmp_path))
    monkeypatch.setattr(init, "fetch_role", lambda *args: (_ for _ in ()).throw(AssertionError("unexpected fetch")))
    try:
        init.init_profile("game-mahjong", False, True)
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("dirty worktree accepted")


def test_nested_repository_path_cannot_escape(tmp_path):
    try:
        init.apply_repositories(str(tmp_path), {"../outside": {"url": "example", "ref": "main"}}, False, True)
    except SystemExit as exc:
        assert exc.code == 1
    else:
        raise AssertionError("外部路径未被拒绝")


def test_configured_nested_repo_preserves_dirty_files(tmp_path):
    parent = tmp_path / "parent"
    child = parent / "nested"
    child.mkdir(parents=True)
    git("init", cwd=parent)
    git("init", cwd=child)
    config = {"repositories": {"nested": {}}}
    init.check_worktrees(str(parent), config)
    (child / "local.txt").write_text("未提交", encoding="utf-8")
    try:
        init.check_worktrees(str(parent), config)
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("嵌套仓库改动未被检查")
