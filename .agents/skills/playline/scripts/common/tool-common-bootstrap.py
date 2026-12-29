# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-bootstrap
# @layer: tool
# @stage: -
# @profile: -
# @purpose: tool-common-bootstrap
# @owners: tools

"""Bootstrap paths for the DSH skill package and the selected workspace."""
from __future__ import annotations

import os
import sys
from pathlib import Path

DATA_TREES = frozenset({"packs", "req", "run", "xcodeDev"})
IDENTITY_REL = Path("req") / "xc_spce_info.json"
REQ_SOURCE_REL = Path("req") / "source"


def tools_root() -> Path:
    return Path(__file__).resolve().parents[1]


def skill_root() -> Path:
    """`playline` directory that holds SKILL.md, skills/, commands/."""
    return Path(__file__).resolve().parents[2]


def xc_root() -> Path:
    return skill_root()


def repo_root(start: Path | None = None) -> Path:
    """Skill package root. Engine scripts and skills live here. Content packs do not."""
    del start
    return skill_root()


def workspace_root() -> Path:
    """Selected implementation workspace.

    Order: PLAYLINE_WORKSPACE, then the process cwd when cwd is outside the skill package.
    Never falls back to the skill package or the harness checkout.
    """
    env = os.environ.get("PLAYLINE_WORKSPACE", "").strip() or os.environ.get("XC_WORKSPACE", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    cwd = Path.cwd().resolve()
    root = skill_root()
    if cwd == root or root in cwd.parents:
        raise FileNotFoundError(
            "当前目录在技能包内。请在会话工作区执行脚本，或设置环境变量 PLAYLINE_WORKSPACE。"
        )
    return cwd


def workspace_dir(name: str) -> Path:
    if name not in DATA_TREES and name != "logs":
        raise ValueError("unknown workspace dir: %s" % name)
    if name == "logs":
        return workspace_root() / "run" / "logs"
    return workspace_root() / name


def default_doc_root() -> Path:
    """Skill-package defaults copied into a workspace that does not have them yet."""
    return skill_root() / "defaults"


def identity_path(workspace: Path | None = None) -> Path:
    return (workspace or workspace_root()) / IDENTITY_REL


def req_source_dir(workspace: Path | None = None) -> Path:
    return (workspace or workspace_root()) / REQ_SOURCE_REL


def resolve_workspace_path(raw: str) -> Path:
    """Resolve a config path against the workspace, then the skill package.

    Accepts workspace-relative paths such as ``req/...``, ``packs/...`` and ``xcodeDev/...``,
    old ``defaults/...`` values, and leftover ``.xflow/`` prefixes.
    """
    text = str(raw or "").strip().strip("'\"")
    path = Path(text)
    if path.is_absolute():
        return path
    normalized = text.replace("\\", "/").lstrip("./")
    if normalized.startswith(".xflow/"):
        normalized = normalized[len(".xflow/"):]
    if normalized == "doc/xc_spce_info.json":
        normalized = "req/xc_spce_info.json"
    elif normalized.startswith("doc/source/"):
        normalized = "req/source/" + normalized[len("doc/source/"):]
    workspace = workspace_root()
    if normalized.startswith("kb/"):
        try:
            from pack import knowledge_root

            from pack import flatten_pack_rel

            return (knowledge_root() / flatten_pack_rel(normalized)).resolve()
        except (FileNotFoundError, ValueError, OSError):
            pass
    candidates = [workspace / normalized]
    if normalized.startswith("defaults/"):
        candidates.append(workspace / "req" / normalized[len("defaults/"):])
        candidates.append(xc_root() / normalized[len("xc/"):])
    elif normalized.startswith("req/"):
        candidates.append(default_doc_root() / normalized[len("req/"):])
    first = Path(normalized).parts[0] if Path(normalized).parts else ""
    if first == "packs":
        return (workspace / normalized).resolve()
    if first not in DATA_TREES:
        candidates.append(skill_root() / normalized)
        candidates.append(xc_root() / normalized)
    for candidate in candidates:
        if candidate.exists():
            return candidate.resolve()
    return candidates[0].resolve()


def resolve_module_dir(raw: str) -> Path:
    """Resolve a module dir. Bare ids such as ``42355`` map to ``run/42355``."""
    text = str(raw or "").strip().strip("'\"")
    path = Path(text)
    if path.is_absolute():
        return path.resolve()
    normalized = text.replace("\\", "/").lstrip("./")
    first = Path(normalized).parts[0] if Path(normalized).parts else ""
    if first and first not in DATA_TREES and "/" not in normalized:
        normalized = "run/" + normalized
    return resolve_workspace_path(normalized)


def workspace_relative(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(workspace_root()).as_posix()
    except ValueError:
        try:
            return resolved.relative_to(skill_root()).as_posix()
        except ValueError:
            return resolved.as_posix()


def ensure_common_on_path() -> Path:
    common = Path(__file__).resolve().parent
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    return common


def template_dir(profile: str, stage: str, root: Path | None = None) -> Path:
    del root
    from pack import knowledge_root

    return knowledge_root(profile) / "template" / stage


def profile_scripts_dir(profile: str, stage: str, root: Path | None = None) -> Path:
    return template_dir(profile, stage, root) / "scripts"


def read_project_profile(change_yaml: Path | None = None) -> str | None:
    path = change_yaml or (workspace_dir("run") / "change.yaml")
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8", errors="replace")
    for key in ("project_profile", "profile"):
        for line in text.splitlines():
            s = line.strip()
            if not (s.startswith(key + ":") or s.startswith(key + " :")):
                continue
            val = s.split(":", 1)[1].strip()
            if " #" in val:
                val = val.split(" #", 1)[0].rstrip()
            elif "\t#" in val:
                val = val.split("\t#", 1)[0].rstrip()
            val = val.strip().strip("'\"")
            if val and not val.startswith("#"):
                return val
    return None
