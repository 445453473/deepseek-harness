# -*- coding: utf-8 -*-
"""repo_root / xflow_xc resolve both the DSH skill layout and xc-flow .xflow layout."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import bootstrap  # noqa: E402


def _write(path: Path, text: str = "x\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _dsh_skill(tmp: Path) -> Path:
    skill = tmp / "xc-code-flow"
    _write(skill / "SKILL.md", "---\nname: xc-code-flow\n---\n")
    xc = skill / "xc"
    (xc / "knowledge" / "template" / "game-mahjong" / "design-arch").mkdir(parents=True)
    (xc / "tools" / "common").mkdir(parents=True)
    _write(xc / "flow.yaml", "name: xc-code-flow\n")
    _write(xc / "AGENTS.md", "# agents\n")
    ws = tmp / "workspace"
    for name in ("doc", "xtemp", "xcodeDev", "xref"):
        (ws / name).mkdir(parents=True)
    _write(ws / "xtemp" / "change.yaml", "project_profile: game-mahjong\n")
    rel = os.path.relpath(ws, xc).replace("\\", "/")
    (xc / "workspace.root").write_text(rel + "\n", encoding="utf-8")
    return skill


def _xcflow_repo(tmp: Path) -> Path:
    repo = tmp / "xc-flow"
    xc = repo / ".xflow" / "xc"
    (xc / "knowledge" / "template" / "game-mahjong" / "design-arch").mkdir(parents=True)
    (xc / "tools" / "common").mkdir(parents=True)
    _write(xc / "flow.yaml", "name: xc-code-flow\n")
    _write(xc / "AGENTS.md", "# agents\n")
    _write(xc / "xtemp" / "change.yaml", "project_profile: game-mahjong\n")
    return repo


def test_dsh_skill_layout_resolves_xc_and_change_yaml(tmp_path: Path) -> None:
    skill = _dsh_skill(tmp_path)
    start = skill / "xc" / "tools" / "common" / "caller.py"
    _write(start)
    assert bootstrap.xc_root(start) == (skill / "xc").resolve()
    assert bootstrap.repo_root(start) == skill.resolve()
    assert bootstrap.xflow_xc(skill) == (skill / "xc").resolve()
    assert bootstrap.template_dir("game-mahjong", "design-arch", skill) == (
        skill / "xc" / "knowledge" / "template" / "game-mahjong" / "design-arch"
    ).resolve()
    assert bootstrap.read_project_profile(
        bootstrap.workspace_dir("xtemp", skill) / "change.yaml"
    ) == "game-mahjong"


def test_xcflow_layout_still_resolves(tmp_path: Path) -> None:
    repo = _xcflow_repo(tmp_path)
    start = repo / ".xflow" / "xc" / "tools" / "foo.py"
    _write(start)
    assert bootstrap.xc_root(start) == (repo / ".xflow" / "xc").resolve()
    assert bootstrap.repo_root(start) == repo.resolve()
    assert bootstrap.xflow_xc(repo) == (repo / ".xflow" / "xc").resolve()
    assert bootstrap.template_dir("game-mahjong", "design-arch", repo) == (
        repo / ".xflow" / "xc" / "knowledge" / "template" / "game-mahjong" / "design-arch"
    ).resolve()


def test_resolve_layout_path_maps_legacy_prefix(tmp_path: Path) -> None:
    skill = _dsh_skill(tmp_path)
    target = tmp_path / "workspace" / "xcodeDev" / "game-mahjong"
    target.mkdir(parents=True)
    got = bootstrap.resolve_layout_path(
        ".xflow/xc/xcodeDev/game-mahjong", skill
    )
    assert got == target.resolve()
    assert bootstrap.resolve_layout_path("xc/xcodeDev/game-mahjong", skill) == target.resolve()
    assert bootstrap.resolve_layout_path("docs/玩法.md", skill) == (
        tmp_path / "workspace" / "doc" / "玩法.md"
    ).resolve()
    assert bootstrap.resolve_layout_path("xtemp/foo/spec.md", skill) == (
        tmp_path / "workspace" / "xtemp" / "foo" / "spec.md"
    ).resolve()


def test_workspace_root_is_relative_to_xc(tmp_path: Path) -> None:
    skill = _dsh_skill(tmp_path)
    outside = tmp_path / "workspace"
    (outside / "doc" / "杭州麻将").mkdir(parents=True, exist_ok=True)
    (outside / "xtemp").mkdir(parents=True, exist_ok=True)
    (outside / "xcodeDev" / "game-mahjong").mkdir(parents=True, exist_ok=True)
    rel = os.path.relpath(outside, skill / "xc").replace("\\", "/")
    (skill / "xc" / "workspace.root").write_text(rel + "\n", encoding="utf-8")
    assert bootstrap.workspace_root(skill) == outside.resolve()
    assert bootstrap.workspace_dir("doc", skill) == (outside / "doc").resolve()
    assert bootstrap.resolve_layout_path("xc/doc/杭州麻将", skill) == (
        outside / "doc" / "杭州麻将"
    ).resolve()
    assert bootstrap.resolve_layout_path("xc/xtemp/change.yaml", skill) == (
        outside / "xtemp" / "change.yaml"
    ).resolve()
    assert bootstrap.resolve_layout_path(".xflow/xc/xcodeDev/game-mahjong", skill) == (
        outside / "xcodeDev" / "game-mahjong"
    ).resolve()


def test_phase_and_agent_docs_are_utf8() -> None:
    skill = Path(__file__).resolve().parents[3]
    for rel in (
        "SKILL.md",
        "commands/0-init-env.md",
        "commands/1-spec-clarify.md",
        "agents/xc_architect.md",
        "agents/xc_implementer.md",
    ):
        text = (skill / rel).read_text(encoding="utf-8")
        assert "DSH" in text or "xc-code-flow" in text or "xc_architect" in text or "xc_implementer" in text


def test_live_skill_root_is_this_bundle() -> None:
    live = Path(__file__).resolve()
    xc = bootstrap.xc_root(live)
    assert (xc / "knowledge").is_dir()
    assert (xc / "tools").is_dir()
    skill = bootstrap.repo_root(live)
    assert (skill / "SKILL.md").is_file()
    assert bootstrap.xflow_xc(skill) == xc


def test_live_workspace_is_outside_skill() -> None:
    live = Path(__file__).resolve()
    skill = bootstrap.repo_root(live)
    xc = bootstrap.xc_root(live)
    ws = bootstrap.workspace_root(skill)
    assert ws != xc.resolve()
    assert skill.resolve() not in ws.parents and ws != skill.resolve()
    for name in ("doc", "xtemp", "xcodeDev", "xref"):
        tree = bootstrap.workspace_dir(name, skill)
        assert tree == ws / name
        assert xc not in tree.parents and tree != xc


def test_dsh_without_workspace_root_refuses_skill_xtemp(tmp_path: Path) -> None:
    skill = tmp_path / "xc-code-flow"
    _write(skill / "SKILL.md", "---\nname: xc-code-flow\n---\n")
    xc = skill / "xc"
    (xc / "knowledge").mkdir(parents=True)
    (xc / "tools" / "common").mkdir(parents=True)
    _write(xc / "flow.yaml", "name: xc-code-flow\n")
    _write(xc / "AGENTS.md", "# agents\n")
    with pytest.raises(FileNotFoundError, match="workspace.root"):
        bootstrap.workspace_root(skill)
