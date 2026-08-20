# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-artifact-freshness
# @layer: tool
# @stage: -
# @profile: -
# @purpose: stamp upstream artifacts on mark_phase; WARN if later files differ
# @owners: tools/common
# @xc.role: generic-engine

"""Upstream artifact stamps + downstream stale WARN.

Does not change change.yaml.phase. Does not hard-fail (CLI always exit 0).
Does not write runtime/gates/. Stamp file: <module>/runtime/artifact_stamps.json.

Usage:
  py -3 .xflow/xc/tools/common/tool-common-check-artifact-freshness.py --module <name>
  py -3 …/tool-common-check-artifact-freshness.py --module-dir .xflow/xc/xtemp/<name>
  py -3 …/tool-common-artifact-freshness.py --stamp --phase tasked --module-dir …
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import re
import sys
from pathlib import Path

STAMP_REL = Path("runtime") / "artifact_stamps.json"
ID_RE = re.compile(r"^id:\s*['\"]?([A-Za-z_][\w]*)", re.M)
WATCH_FILES = (
    "spec_index.md",
    "hld.md",
    "design_server.md",
    "task_server.md",
    "task.md",
)
WATCH_GLOBS = (
    "spec_*.md",
    "protocol/*.proto",
    "design/server/*.md",
)
SKIP_NAMES = frozenset(
    {
        "spec_check_report.md",
    }
)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def collect_hashes(mod: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    root = mod.resolve()
    for rel in WATCH_FILES:
        p = root / rel
        if p.is_file():
            key = rel.replace("\\", "/")
            if key in SKIP_NAMES:
                continue
            out[key] = _sha256(p)
    for pattern in WATCH_GLOBS:
        for p in root.glob(pattern):
            if not p.is_file():
                continue
            rel = p.relative_to(root).as_posix()
            if rel in SKIP_NAMES or Path(rel).name in SKIP_NAMES:
                continue
            out[rel] = _sha256(p)
    return dict(sorted(out.items()))


def stamp_path(mod: Path) -> Path:
    return mod / STAMP_REL


def write_stamp(mod: Path, phase: str, files: dict[str, str] | None = None) -> Path:
    dest = stamp_path(mod)
    dest.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1,
        "phase": phase,
        "time": _dt.datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "files": files if files is not None else collect_hashes(mod),
    }
    dest.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return dest


def read_stamp(mod: Path) -> dict | None:
    path = stamp_path(mod)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or "files" not in data:
        return None
    return data


def diff_stamps(
    current: dict[str, str], stamped: dict[str, str]
) -> list[tuple[str, str]]:
    diff: list[tuple[str, str]] = []
    for rel, digest in sorted(stamped.items()):
        now = current.get(rel)
        if now is None:
            diff.append((rel, "removed"))
        elif now != digest:
            diff.append((rel, "changed"))
    for rel in sorted(current):
        if rel not in stamped:
            diff.append((rel, "added"))
    return diff


def freshness_warnings(mod: Path) -> list[str]:
    stamp = read_stamp(mod)
    if not stamp:
        return []
    stamped_files = stamp.get("files") or {}
    if not isinstance(stamped_files, dict):
        return []
    diff = diff_stamps(collect_hashes(mod), {str(k): str(v) for k, v in stamped_files.items()})
    if not diff:
        return []
    phase = stamp.get("phase") or "?"
    shown = ", ".join("%s(%s)" % (p, w) for p, w in diff[:12])
    extra = "" if len(diff) <= 12 else ",…(+%d)" % (len(diff) - 12)
    return [
        "上游产物自上次 mark_phase(phase=%s) 后已变更：%s%s "
        "（WARN，不回退 phase；请人工决定是否重跑下游）"
        % (phase, shown, extra)
    ]


def module_dir_from_change(change_path: Path) -> Path | None:
    if not change_path.is_file():
        return None
    text = change_path.read_text(encoding="utf-8", errors="replace")
    m = ID_RE.search(text)
    if not m:
        return None
    d = change_path.resolve().parent / m.group(1)
    return d if d.is_dir() else None


def stamp_after_mark(change_path: Path, phase: str) -> Path | None:
    mod = module_dir_from_change(change_path)
    if mod is None:
        return None
    return write_stamp(mod, phase)


def _repo_from_here() -> Path:
    from bootstrap import repo_root, xflow_xc
    return repo_root()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="artifact freshness WARN (exit 0 always; never rolls back phase)"
    )
    ap.add_argument("--module", default="")
    ap.add_argument("--module-dir", default="")
    ap.add_argument("--stamp", action="store_true", help="write stamp (used by mark_phase)")
    ap.add_argument("--phase", default="")
    ap.add_argument("--path", default="", help="change.yaml for --stamp via id")
    args = ap.parse_args(argv)

    if args.stamp:
        if args.path:
            from bootstrap import layout_path

            dest = stamp_after_mark(layout_path(args.path), args.phase or "unknown")
            if dest:
                print("[freshness] stamped %s" % dest.as_posix(), flush=True)
            else:
                print("[freshness] skip stamp (no module dir from change.yaml id)", flush=True)
            return 0
        if args.module_dir:
            from bootstrap import layout_path

            mod = layout_path(args.module_dir)
            dest = write_stamp(mod, args.phase or "unknown")
            print("[freshness] stamped %s" % dest.as_posix(), flush=True)
            return 0
        print("[freshness] --stamp needs --path or --module-dir", flush=True)
        return 0

    if args.module_dir:
        from bootstrap import layout_path

        mod = layout_path(args.module_dir)
    elif args.module:
        from bootstrap import workspace_dir

        mod = workspace_dir("xtemp") / args.module
    else:
        print("[freshness] need --module or --module-dir", flush=True)
        return 0

    warns = freshness_warnings(mod)
    if not warns:
        stamp = read_stamp(mod)
        if not stamp:
            print("[freshness] 无戳，跳过（下次 mark_phase 起生效）", flush=True)
        else:
            print("[freshness] 上游产物与上次 mark_phase 戳一致", flush=True)
        return 0
    for w in warns:
        print("[WARN] %s" % w, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
