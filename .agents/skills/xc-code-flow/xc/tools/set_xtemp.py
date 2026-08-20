# -*- coding: utf-8 -*-
"""Point the workspace root; child trees are always relative to that root.

Skill-owned trees stay in the skill: tools/, knowledge/, phases/, agents/.
The skill must not contain doc / xtemp / xcodeDev / xref.

  <workspace>/doc        requirement / rule inputs
  <workspace>/xtemp      stage artifacts and intermediate docs
  <workspace>/xcodeDev   cloned client/server/local-dev trees
  <workspace>/xref       optional online comparison clones

``xc/workspace.root`` stores a path relative to ``xc/`` when possible.
Scripts resolve children as ``workspace_root() / name`` — no drive letters
in code.

Usage:
  py -3 xc/tools/set_xtemp.py <workspace>
  py -3 xc/tools/set_xtemp.py <workspace> --force
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

_TOOLS = Path(__file__).resolve().parent
_COMMON = _TOOLS / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import WORKSPACE_TREES, xflow_xc  # noqa: E402

_OLD_MARKERS = tuple(f"{name}.root" for name in sorted(WORKSPACE_TREES))


def _is_link(path: Path) -> bool:
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)
    if callable(is_junction) and is_junction():
        return True
    if not path.exists():
        return False
    here = Path(os.path.normcase(os.path.abspath(str(path))))
    there = Path(os.path.normcase(str(path.resolve())))
    return here != there


def _remove_link(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
        return
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "rmdir", str(path)], check=True)
        return
    path.unlink()


def _absorb_real_dir(src: Path, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    if not src.exists() or _is_link(src):
        return
    for child in list(src.iterdir()):
        target = dest / child.name
        if target.exists():
            if child.is_dir() and not _is_link(child):
                shutil.rmtree(child)
            else:
                child.unlink()
            continue
        shutil.move(str(child), str(target))
    if src.exists() and not any(src.iterdir()):
        src.rmdir()


def _relocate_root_artifacts(workspace: Path) -> None:
    dest = workspace / "xtemp"
    dest.mkdir(parents=True, exist_ok=True)
    reserved = set(WORKSPACE_TREES)
    for child in list(workspace.iterdir()):
        if child.name in reserved or child.name.startswith("."):
            continue
        if _is_link(child):
            continue
        target = dest / child.name
        if target.exists():
            continue
        shutil.move(str(child), str(target))


def _clear_skill_side(name: str, dest: Path, *, force: bool) -> None:
    link = xflow_xc() / name
    if not (link.exists() or link.is_symlink()):
        return
    if _is_link(link):
        _remove_link(link)
        return
    _absorb_real_dir(link, dest)
    if not link.exists():
        return
    if force:
        shutil.rmtree(link)
    elif any(link.iterdir()):
        raise SystemExit(
            f"xc/{name} still has files that could not be moved; "
            "resolve the conflict or pass --force"
        )
    else:
        link.rmdir()


def _rel_to_xc(dest: Path) -> str:
    xc = xflow_xc().resolve()
    dest = dest.resolve()
    try:
        rel = os.path.relpath(dest, xc)
    except ValueError:
        return str(dest)
    return rel.replace("\\", "/")


def link_workspace(workspace: Path, *, force: bool) -> Path:
    root = workspace.resolve()
    root.mkdir(parents=True, exist_ok=True)
    existing_xtemp = xflow_xc() / "xtemp"
    if _is_link(existing_xtemp) and existing_xtemp.resolve() == root:
        _remove_link(existing_xtemp)
        _relocate_root_artifacts(root)
    for name in sorted(WORKSPACE_TREES):
        dest = root / name
        dest.mkdir(parents=True, exist_ok=True)
        _clear_skill_side(name, dest, force=force)
    xc = xflow_xc()
    (xc / "workspace.root").write_text(_rel_to_xc(root) + "\n", encoding="utf-8")
    for marker in _OLD_MARKERS:
        old = xc / marker
        if old.is_file():
            old.unlink()
    return root


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Write xc/workspace.root; children are <root>/{doc,xtemp,xcodeDev,xref}"
    )
    parser.add_argument("path", help="workspace directory (absolute or relative to cwd)")
    parser.add_argument(
        "--force",
        action="store_true",
        help="replace leftover skill-side files that could not be moved",
    )
    args = parser.parse_args(argv)
    dest = link_workspace(Path(args.path), force=args.force)
    xc = xflow_xc()
    stored = (xc / "workspace.root").read_text(encoding="utf-8").strip()
    print(f"xc/workspace.root -> {stored}  (relative to {xc})")
    for name in sorted(WORKSPACE_TREES):
        print(f"  {name:<9} -> {dest / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
