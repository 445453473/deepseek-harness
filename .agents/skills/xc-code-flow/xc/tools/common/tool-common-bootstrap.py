# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-bootstrap
# @layer: tool
# @stage: -
# @profile: -
# @purpose: tool-common-bootstrap
# @owners: tools

"""Bootstrap sys.path for xc tools (profile-agnostic)."""
from __future__ import annotations

import sys
from pathlib import Path


def tools_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _is_xc_dir(path: Path) -> bool:
    return (path / "knowledge").is_dir() and (path / "tools").is_dir() and (
        (path / "flow.yaml").is_file() or (path / "AGENTS.md").is_file()
    )


def xc_root(start: Path | None = None) -> Path:
    """Directory that holds knowledge/, tools/, and flow.yaml / AGENTS.md.

    DSH skill layout: ``<skill>/xc``. xc-flow layout: ``<repo>/.xflow/xc``.
    """
    p = (start or Path(__file__)).resolve()
    if p.is_file():
        p = p.parent
    for parent in [p, *p.parents]:
        if _is_xc_dir(parent):
            return parent
    raise FileNotFoundError("xc root not found from %s" % p)


def xflow_xc(root: Path | None = None) -> Path:
    """Old ``<repo>/.xflow/xc`` path; in the DSH skill this is ``<skill>/xc``."""
    if root is None:
        return xc_root()
    root = root.resolve()
    if _is_xc_dir(root):
        return root
    dsh = root / "xc"
    if _is_xc_dir(dsh) or (dsh / "knowledge").is_dir():
        return dsh
    legacy = root / ".xflow" / "xc"
    if _is_xc_dir(legacy) or (legacy / "knowledge").is_dir():
        return legacy
    return dsh


def repo_root(start: Path | None = None) -> Path:
    """Checkout root that old callers treated as containing ``.xflow/xc``.

    DSH: the skill directory (``SKILL.md`` + ``xc/``).
    xc-flow: the git repo (``.xflow/xc/``).
    """
    xc = xc_root(start)
    if (xc.parent / "SKILL.md").is_file() and xc.name == "xc":
        return xc.parent
    if xc.parent.name == ".xflow":
        return xc.parent.parent
    return xc.parent


WORKSPACE_TREES = frozenset({"doc", "xtemp", "xcodeDev", "xref"})
_LAYOUT_ARGV_PREFIXES = (
    "xc/",
    ".xflow/xc/",
    "docs/",
    "doc/",
    "xtemp/",
    "xcodeDev/",
    "xref/",
)
_RUNPY_PATCHED = False


def _is_dsh_skill(xc: Path) -> bool:
    return xc.name == "xc" and (xc.parent / "SKILL.md").is_file()


def workspace_root(root: Path | None = None) -> Path:
    """Workspace root that holds doc / xtemp / xcodeDev / xref.

    Reads ``xc/workspace.root``. A relative value is resolved against ``xc/``.
    DSH skills must have this marker — never fall back to writing inside the skill.
    xc-flow (``.xflow/xc``) may fall back to ``xc/`` itself.
    """
    xc = xflow_xc(root)
    marker = xc / "workspace.root"
    if marker.is_file():
        text = marker.read_text(encoding="utf-8").strip()
        if text:
            path = Path(text)
            if not path.is_absolute():
                path = xc / path
            return path.resolve()
    for name in ("xtemp", "doc", "xcodeDev", "xref"):
        old = xc / f"{name}.root"
        if not old.is_file():
            continue
        text = old.read_text(encoding="utf-8").strip()
        if not text:
            continue
        path = Path(text)
        if path.name == name:
            return path.parent.resolve()
        return path.resolve()
    if _is_dsh_skill(xc):
        raise FileNotFoundError(
            "xc/workspace.root missing; run: py -3 xc/tools/set_xtemp.py <workspace>"
        )
    return xc.resolve()


def workspace_dir(name: str, root: Path | None = None) -> Path:
    """``<workspace_root>/<name>`` — never a hardcoded drive path."""
    return workspace_root(root) / name


def resolve_layout_path(rel: str, root: Path | None = None) -> Path:
    """Resolve a path declared as ``.xflow/xc/...`` or ``xc/...`` against the active layout."""
    norm = rel.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    rest: str | None = None
    if norm.startswith(".xflow/xc/"):
        rest = norm[len(".xflow/xc/") :]
    elif norm.startswith("xc/"):
        rest = norm[3:]
    elif norm == "docs" or norm.startswith("docs/"):
        rest = "doc" + norm[4:]
    elif any(norm == name or norm.startswith(name + "/") for name in WORKSPACE_TREES):
        rest = norm
    if rest is not None:
        first, _, tail = rest.partition("/")
        if first in WORKSPACE_TREES:
            base = workspace_dir(first, root)
            return (base / tail).resolve() if tail else base.resolve()
        return (xflow_xc(root) / rest).resolve()
    return ((root or repo_root()) / norm).resolve()


def layout_path(rel: str | Path, root: Path | None = None) -> Path:
    """CLI / Write-tool path → workspace or skill tree. Absolute paths stay as-is."""
    p = Path(rel)
    if p.is_absolute():
        return p.resolve()
    return resolve_layout_path(str(rel), root)


def _is_layout_argv_token(tok: str) -> bool:
    if not tok or tok.startswith("-"):
        return False
    norm = tok.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return any(
        norm == prefix.rstrip("/") or norm.startswith(prefix)
        for prefix in _LAYOUT_ARGV_PREFIXES
    )


def rewrite_cli_layout_paths(argv: list[str], root: Path | None = None) -> list[str]:
    """Rewrite ``xc/xtemp`` / ``docs/`` style argv tokens to workspace absolute paths."""
    if not argv:
        return argv
    out = [argv[0]]
    for tok in argv[1:]:
        if _is_layout_argv_token(tok):
            out.append(str(layout_path(tok, root)))
        else:
            out.append(tok)
    return out


def find_common(start: Path | None = None) -> Path:
    """Locate ``tools/common`` from a script path (DSH ``xc/`` or xc-flow ``.xflow/xc``)."""
    p = (start or Path(__file__)).resolve()
    if p.is_file():
        p = p.parent
    for parent in [p, *p.parents]:
        cand = parent / "tools" / "common"
        if (cand / "bootstrap.py").is_file():
            return cand
        legacy = parent / ".xflow" / "xc" / "tools" / "common"
        if (legacy / "bootstrap.py").is_file():
            return legacy
    raise FileNotFoundError("tools/common not found from %s" % p)


def ensure_common_on_path() -> Path:
    global _RUNPY_PATCHED
    common = Path(__file__).resolve().parent
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    if not _RUNPY_PATCHED:
        import runpy

        _orig = runpy.run_path

        def _run_path(pathName, init_globals=None, run_name=None):
            sys.argv[:] = rewrite_cli_layout_paths(list(sys.argv))
            return _orig(pathName, init_globals=init_globals, run_name=run_name)

        runpy.run_path = _run_path  # type: ignore[method-assign]
        _RUNPY_PATCHED = True
    return common


def template_dir(profile: str, stage: str, root: Path | None = None) -> Path:
    return xflow_xc(root) / "knowledge" / "template" / profile / stage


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
            # strip inline comment: `game-mahjong  # note`
            if " #" in val:
                val = val.split(" #", 1)[0].rstrip()
            elif "\t#" in val:
                val = val.split("\t#", 1)[0].rstrip()
            val = val.strip().strip("'\"")
            if val and not val.startswith("#"):
                return val
    return None
