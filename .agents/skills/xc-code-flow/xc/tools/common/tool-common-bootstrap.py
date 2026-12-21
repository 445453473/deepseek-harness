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

DATA_TREES = frozenset({"doc", "xtemp", "xcodeDev", "xref"})


def tools_root() -> Path:
    return Path(__file__).resolve().parents[1]


def skill_root() -> Path:
    """`xc-code-flow` directory that holds SKILL.md, skills/, commands/, xc/."""
    return Path(__file__).resolve().parents[3]


def xc_root() -> Path:
    return skill_root() / "xc"


def repo_root(start: Path | None = None) -> Path:
    """Skill package root. Code, knowledge, and profiles live here."""
    del start
    return skill_root()


def workspace_root() -> Path:
    """Selected implementation workspace.

    Order: XC_WORKSPACE, then the process cwd when cwd is outside the skill package.
    Never falls back to the skill package or the harness checkout.
    """
    env = os.environ.get("XC_WORKSPACE", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    cwd = Path.cwd().resolve()
    root = skill_root()
    if cwd == root or root in cwd.parents:
        raise FileNotFoundError(
            "当前目录在技能包内。请在会话工作区执行脚本，或设置环境变量 XC_WORKSPACE。"
        )
    return cwd


def workspace_dir(name: str) -> Path:
    if name not in DATA_TREES and name != "logs":
        raise ValueError("unknown workspace dir: %s" % name)
    if name == "logs":
        return workspace_root() / "xtemp" / "logs"
    return workspace_root() / name


def default_doc_root() -> Path:
    """Skill-package defaults copied into a workspace that does not have them yet."""
    return xc_root() / "doc"


def resolve_workspace_path(raw: str) -> Path:
    """Resolve a config path against the workspace, then the skill package.

    Accepts workspace-relative paths such as ``doc/...`` and ``xcodeDev/...``,
    old ``xc/doc/...`` values, and leftover ``.xflow/`` prefixes.
    """
    text = str(raw or "").strip().strip("'\"")
    path = Path(text)
    if path.is_absolute():
        return path
    normalized = text.replace("\\", "/").lstrip("./")
    if normalized.startswith(".xflow/"):
        normalized = normalized[len(".xflow/"):]
    workspace = workspace_root()
    candidates = [workspace / normalized]
    if normalized.startswith("xc/doc/"):
        candidates.append(workspace / "doc" / normalized[len("xc/doc/"):])
        candidates.append(xc_root() / normalized[len("xc/"):])
    elif normalized.startswith("doc/"):
        candidates.append(default_doc_root() / normalized[len("doc/"):])
    first = Path(normalized).parts[0] if Path(normalized).parts else ""
    if first not in DATA_TREES:
        candidates.append(skill_root() / normalized)
        candidates.append(xc_root() / normalized)
    for candidate in candidates:
        if candidate.exists():
            return candidate.resolve()
    return candidates[0].resolve()


def resolve_module_dir(raw: str) -> Path:
    """Resolve a module dir. Bare ids such as ``42355`` map to ``xtemp/42355``."""
    text = str(raw or "").strip().strip("'\"")
    path = Path(text)
    if path.is_absolute():
        return path.resolve()
    normalized = text.replace("\\", "/").lstrip("./")
    first = Path(normalized).parts[0] if Path(normalized).parts else ""
    if first and first not in DATA_TREES and "/" not in normalized:
        normalized = "xtemp/" + normalized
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
    return xc_root() / "knowledge" / "template" / profile / stage


def profile_scripts_dir(profile: str, stage: str, root: Path | None = None) -> Path:
    return template_dir(profile, stage, root) / "scripts"


def read_project_profile(change_yaml: Path | None = None) -> str | None:
    path = change_yaml or (workspace_dir("xtemp") / "change.yaml")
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
