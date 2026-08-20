# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-scaffold-engine
# @layer: tool
# @stage: -
# @profile: -
# @purpose: tool-common-scaffold-engine
# @owners: tools

"""Profile-agnostic scaffold engine: copy tree + path rename + text rewrite.

Profile scripts build a list of ScaffoldJob; this module executes them.
"""
from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Sequence, Set, Tuple

DEFAULT_TEXT_SUFFIXES = {
    ".h",
    ".hpp",
    ".c",
    ".cc",
    ".cpp",
    ".proto",
    ".md",
    ".txt",
    ".cmake",
    ".json",
    ".yml",
    ".yaml",
    ".inl",
    ".inc",
}
DEFAULT_SKIP_SUFFIXES = (".pb.cc", ".pb.h", ".pb.cc.orig", ".pb.h.orig", ".pyc")
DEFAULT_SKIP_DIRS = {".git", "__pycache__", ".vs", "x64", "Debug", "Release"}


@dataclass
class ScaffoldJob:
    """One copy unit: src directory → dest directory."""

    src: Path
    dest: Path
    # ordered (old, new); apply in order (put longer keys first)
    text_replacements: Sequence[Tuple[str, str]] = field(default_factory=tuple)
    # (regex, repl) applied after plain replacements (e.g. strip reserved was Clock)
    text_regex_replacements: Sequence[Tuple[str, str]] = field(default_factory=tuple)
    # rename path parts / filenames (exact segment match)
    path_renames: dict[str, str] = field(default_factory=dict)
    # prefix renames for filenames: ("common_protocol.", "hzmj_protocol.")
    filename_prefix_renames: Sequence[Tuple[str, str]] = field(default_factory=tuple)
    skip_suffixes: Sequence[str] = field(default_factory=lambda: DEFAULT_SKIP_SUFFIXES)
    skip_dirs: Set[str] = field(default_factory=lambda: set(DEFAULT_SKIP_DIRS))
    text_suffixes: Set[str] = field(default_factory=lambda: set(DEFAULT_TEXT_SUFFIXES))
    label: str = ""


def rename_rel_path(
    rel: Path,
    path_renames: dict[str, str],
    filename_prefix_renames: Sequence[Tuple[str, str]],
) -> Path:
    parts: List[str] = []
    for p in rel.parts:
        if p in path_renames:
            parts.append(path_renames[p])
            continue
        renamed = p
        for old, new in filename_prefix_renames:
            if renamed.startswith(old):
                renamed = new + renamed[len(old) :]
                break
        parts.append(renamed)
    return Path(*parts) if parts else rel


def rewrite_text(
    text: str,
    replacements: Sequence[Tuple[str, str]],
    regex_replacements: Sequence[Tuple[str, str]] = (),
) -> str:
    out = text
    for a, b in replacements:
        out = out.replace(a, b)
    for pat, repl in regex_replacements:
        out = re.sub(pat, repl, out, flags=re.M)
    return out


def _should_skip(path: Path, skip_suffixes: Sequence[str]) -> bool:
    name = path.name
    for suf in skip_suffixes:
        if name.endswith(suf):
            return True
    return False


def run_job(job: ScaffoldJob, *, dry_run: bool, force: bool) -> List[str]:
    logs: List[str] = []
    src = job.src
    if not src.is_dir():
        raise FileNotFoundError("scaffold source missing: %s" % src.as_posix())

    if job.label:
        logs.append(job.label)

    for path in sorted(src.rglob("*")):
        if any(part in job.skip_dirs for part in path.parts):
            continue
        if path.is_dir():
            continue
        if _should_skip(path, job.skip_suffixes):
            logs.append("SKIP %s" % path.relative_to(src).as_posix())
            continue

        rel = path.relative_to(src)
        rel2 = rename_rel_path(rel, job.path_renames, job.filename_prefix_renames)
        dest = job.dest / rel2
        logs.append("COPY %s -> %s" % (rel.as_posix(), dest.as_posix()))
        if dry_run:
            continue
        if dest.exists() and not force:
            raise FileExistsError("exists (use --force): %s" % dest.as_posix())
        dest.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix.lower() in job.text_suffixes:
            raw = path.read_text(encoding="utf-8", errors="replace")
            dest.write_text(
                rewrite_text(
                    raw,
                    job.text_replacements,
                    job.text_regex_replacements,
                ),
                encoding="utf-8",
            )
        else:
            shutil.copy2(path, dest)
    return logs


def run_jobs(
    jobs: Iterable[ScaffoldJob], *, dry_run: bool = False, force: bool = False
) -> List[str]:
    logs: List[str] = []
    for job in jobs:
        logs.extend(run_job(job, dry_run=dry_run, force=force))
    return logs


def load_profile_module(entry: Path):
    """Load profile scaffold script as a module (must expose build_scaffold_jobs)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "xc_profile_scaffold_%s" % entry.stem, entry
    )
    if spec is None or spec.loader is None:
        raise ImportError("cannot load %s" % entry)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
