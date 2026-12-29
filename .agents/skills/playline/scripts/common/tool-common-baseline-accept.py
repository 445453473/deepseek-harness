#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""@purpose 人工验收后冻结 accepted 基线：写 stable/<series>/<module>/baseline_ref.yaml。

只在人工确认后运行；dirty 默认拒绝，--allow-dirty 仅用于试点并标 unverified。
"""
from __future__ import annotations

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import resolve_workspace_path, workspace_relative, workspace_root  # noqa: E402

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("[ERR] need PyYAML", file=sys.stderr)
    raise SystemExit(2)

COMMON = Path(__file__).resolve().parent
ROOT = COMMON.parents[2]


def read_yaml(path: Path) -> dict:
    if not path.is_file():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}


def change_info(module: Path) -> dict:
    for path in (module / "change.yaml", workspace_root() / "run" / "change.yaml"):
        if path.is_file():
            return read_yaml(path)
    return {}


def git_root() -> Path:
    server = workspace_root() / "xcodeDev" / "game" / "server"
    if (server / ".git").exists():
        return server
    return workspace_root()


def submodule_url() -> str:
    for path in (workspace_root() / ".gitmodules", git_root() / ".gitmodules"):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        m = re.search(r'\[submodule "server"\][^\[]*?url\s*=\s*(\S+)', text, re.S)
        if m:
            return m.group(1)
    return ""


def git_state() -> tuple[str, bool]:
    root = git_root()
    try:
        commit = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                                capture_output=True, text=True, timeout=10)
        sha = commit.stdout.strip() if commit.returncode == 0 else "unverified"
        status = subprocess.run(["git", "-C", str(root), "status", "--porcelain"],
                                capture_output=True, text=True, timeout=10)
        clean = status.returncode == 0 and status.stdout.strip() == ""
        return sha, clean
    except (OSError, subprocess.SubprocessError):
        return "unverified", False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--reviewer", required=True)
    ap.add_argument("--allow-dirty", action="store_true")
    args = ap.parse_args()
    module = Path(args.module_dir)
    if not module.is_absolute():
        module = resolve_workspace_path(str(module))

    change = change_info(module)
    info = change.get("game_info") or {}
    series = str(info.get("logic_series") or "")
    if not series:
        print("[FAIL] change.yaml 缺 logic_series", file=sys.stderr)
        return 2
    stable = workspace_root() / "run" / "stable" / series / module.name
    manifest_candidates = [
        module / "contract" / "runtime" / "baseline_manifest.yaml",
        stable / "baseline_manifest.yaml",
        module / "brief" / "runtime" / "baseline_manifest.yaml",
    ]
    manifest_file = next((p for p in manifest_candidates if p.is_file()), manifest_candidates[0])
    manifest = read_yaml(manifest_file)
    if not manifest:
        print("[FAIL] 缺能力清单：%s" % " / ".join(str(p) for p in manifest_candidates), file=sys.stderr)
        return 2

    commit, clean = git_state()
    if not clean and not args.allow_dirty:
        print("[FAIL] 工作区不干净；先提交，或试点用 --allow-dirty", file=sys.stderr)
        return 1

    scopes = manifest.get("scopes") or {}
    refs = {}
    for key in ("framework", "series", "game"):
        if scopes.get(key):
            refs[key] = {"repo": "server", "commit": commit, "scope": [scopes[key]]}
    ref = {
        "version": 1,
        "identity_status": "verified" if (clean and commit != "unverified") else "unverified",
        "repo": {"path": "xcodeDev/game/server", "url": submodule_url(),
                 "commit": commit, "tree_clean": clean},
        "refs": refs,
        "accepted_version": {
            "commit": commit,
            "tree_clean": clean,
            "reviewer": args.reviewer,
            "accepted_at": dt.datetime.now().isoformat(timespec="seconds"),
        },
        "source_manifest": workspace_relative(manifest_file),
        "capabilities": len(manifest.get("capabilities") or []),
    }
    payload = json.dumps(ref, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ref["signature"] = {
        "object": "baseline_ref",
        "fields": ["identity_status", "repo", "refs", "accepted_version", "source_manifest", "capabilities"],
        "identity": args.reviewer,
        "method": "sha256",
        "hash": hashlib.sha256(payload).hexdigest(),
    }
    out = stable / "baseline_ref.yaml"
    out.write_text(yaml.safe_dump(ref, allow_unicode=True, sort_keys=True), encoding="utf-8")
    print("OK accepted baseline -> %s (identity=%s)" % (out, ref["identity_status"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
