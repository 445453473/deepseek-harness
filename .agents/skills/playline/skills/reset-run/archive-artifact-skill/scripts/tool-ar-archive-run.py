#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""@purpose 按白名单把一轮 brief / contract / blueprint 产物归档到 stable/（不含代码与报告）。

用法：
  py -3 tool-ar-archive-run.py --module <module> [--dry-run] [--force]
  py -3 tool-ar-archive-run.py --module-dir run/<module>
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
from bootstrap import workspace_root  # noqa: E402

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("[ERR] need PyYAML", file=sys.stderr)
    raise SystemExit(2)

PLAN = Path(__file__).resolve().parents[1] / "references" / "yaml" / "archive.yaml"
REQUIRED_PLAN_KEYS = {"root", "series_keep", "module_keep", "stages"}


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()):
            return parent
    return here.parents[4]


def read_yaml(path: Path) -> dict:
    if not path.is_file():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_head(root: Path) -> dict:
    try:
        proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, timeout=10)
        commit = proc.stdout.strip() if proc.returncode == 0 else ""
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True, timeout=20)
        clean = dirty.returncode == 0 and not dirty.stdout.strip()
    except Exception:  # noqa: BLE001
        return {"commit": "", "tree_clean": None}
    return {"commit": commit, "tree_clean": clean}


def load_plan(path: Path) -> dict:
    plan = read_yaml(path)
    missing = REQUIRED_PLAN_KEYS - set(plan)
    if missing:
        raise SystemExit("[FAIL] archive.yaml 缺字段：%s" % ", ".join(sorted(missing)))
    return plan


def collect(stage_dir: Path, patterns: list[str]) -> list[Path]:
    found: dict[str, Path] = {}
    for pattern in patterns:
        for path in stage_dir.glob(pattern):
            if path.is_file():
                found[path.relative_to(stage_dir).as_posix()] = path
    return [found[key] for key in sorted(found)]


def manifest_entry(path: Path, rel: str) -> dict:
    return {
        "path": rel,
        "sha256": sha256(path),
        "bytes": path.stat().st_size,
    }


def copy_file(src: Path, dest: Path, rel: str, files: list[dict], dry: bool) -> None:
    if src.resolve() != dest.resolve() and not dry:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
    files.append(manifest_entry(src, rel))


def drop_retired_series_baseline(series: str, plan: dict, dest_root: Path, dry: bool) -> None:
    """系列基线每次现冻，不进归档。正式归档时删掉 stable/series 里留下的旧文件。"""
    name = "proto_baseline.json"
    if name in (plan.get("series_keep") or []):
        return
    path = dest_root / "series" / series / name
    if path.is_file() and not dry:
        path.unlink()


def copy_series(module_dir: Path, series: str, plan: dict, root: Path, dest_root: Path,
                files: list[dict], dry: bool) -> int:
    copied = 0
    for name in plan["series_keep"]:
        candidates = [
            dest_root / "series" / series / name,
            root / "run" / "stable" / series / module_dir.name / name,
            module_dir / "contract" / "runtime" / name,
        ]
        src = next((p for p in candidates if p.is_file()), None)
        if src is None:
            continue
        copy_file(src, dest_root / "series" / series / name,
                  "series/%s/%s" % (series, name), files, dry)
        copied += 1
    return copied


def copy_cache(module_dir: Path, series: str, game: str, dest_root: Path, root: Path,
               commit: str, dry: bool) -> str:
    candidates = [
        module_dir / "contract" / "runtime" / "baseline_manifest.yaml",
        root / "run" / "stable" / series / module_dir.name / "baseline_manifest.yaml",
        module_dir / "brief" / "runtime" / "baseline_manifest.yaml",
    ]
    src = next((p for p in candidates if p.is_file()), None)
    if src is None:
        return "-"
    key = (commit or "unknown")[:12]
    dest = root / "run" / "cache" / "capability" / series / game / ("%s.yaml" % key)
    if not dry:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
    return dest.relative_to(root).as_posix()


BACKUP_MARKERS = ("_archive", "-bak", "bak-temp", "playline-bak", "backup")


def ensure_source(module_dir: Path, root: Path) -> None:
    """源必须是仓库内 run/<module>；备份目录一律拒绝。"""
    try:
        rel = module_dir.resolve().relative_to(root.resolve())
    except ValueError:
        raise SystemExit("[FAIL] 归档源必须在仓库内：%s" % module_dir)
    parts = [p.lower() for p in rel.parts]
    if "run" not in parts:
        raise SystemExit("[FAIL] 归档源必须在 run 下：%s" % rel.as_posix())
    if any(marker in part for part in parts for marker in BACKUP_MARKERS):
        raise SystemExit("[FAIL] 备份目录不归档：%s" % rel.as_posix())
    idx = parts.index("run")
    if len(parts) != idx + 2:
        raise SystemExit("[FAIL] 归档源必须是 run/<module>，实际：%s" % rel.as_posix())


def archive(module_dir: Path, plan: dict, root: Path, *, formal: bool = False, dry: bool = False, force: bool = False) -> dict:
    change = read_yaml(module_dir / "change.yaml") or read_yaml(module_dir.parent / "change.yaml")
    ensure_source(module_dir, root)
    phase = str(change.get("phase") or "").strip()
    info = change.get("game_info") or {}
    series = str(info.get("logic_series") or "").strip()
    game = str(info.get("game_id") or module_dir.name).strip()
    if not series:
        raise SystemExit("[FAIL] change.yaml 缺 game_info.logic_series")
    base_module = str(change.get("delta_of") or change.get("base_module") or "").strip()

    dest_root = root / plan["root"]
    game_dir = dest_root / "game" / series / game
    game_rel = "game/%s/%s" % (series, game)
    if base_module:
        game_dir = game_dir / "variants" / module_dir.name
        game_rel += "/variants/" + module_dir.name
    if game_dir.exists() and any(game_dir.iterdir()) and not force:
        raise SystemExit("[FAIL] 归档目标已存在：%s（加 --force 覆盖）" % game_dir)

    write = formal and not dry
    files: list[dict] = []
    counts: dict[str, int] = {}

    for stage in plan["stages"]:
        stage_dir = module_dir / stage["stage"]
        if not stage_dir.is_dir():
            continue
        picked = collect(stage_dir, stage.get("keep") or [])
        for src in picked:
            rel = src.relative_to(stage_dir).as_posix()
            copy_file(src, game_dir / stage["stage"] / rel,
                      "%s/%s/%s" % (game_rel, stage["stage"], rel), files, not write)
        counts[stage["stage"]] = len(picked)

    for name in plan.get("module_keep") or []:
        src = module_dir / name
        if src.is_file():
            copy_file(src, game_dir / name, "%s/%s" % (game_rel, name), files, not write)
            counts[name] = 1

    series_copied = copy_series(module_dir, series, plan, root, dest_root, files, not write)
    drop_retired_series_baseline(series, plan, dest_root, not write)
    head = git_head(root)
    cache_path = copy_cache(module_dir, series, game, dest_root, root, head.get("commit") or "", not write)

    manifest = {
        "version": 1,
        "module": module_dir.name,
        "game": game,
        "game_name": str(info.get("game_name") or ""),
        "game_key": str(info.get("game_key") or ""),
        "series": series,
        "logic_game": str(info.get("logic_game") or ""),
        "profile": str(change.get("project_profile") or ""),
        "base_module": base_module,
        "formal": True,
        "phase": phase,
        "archived_at": datetime.now(tz=timezone.utc).isoformat(timespec="seconds"),
        "source": {
            "repo_commit": head.get("commit") or "",
            "tree_clean": head.get("tree_clean"),
            "server_code_root": str((change.get("project_info") or {}).get("server_code_root") or ""),
            "client_code_root": str((change.get("project_info") or {}).get("client_code_root") or ""),
        },
        "counts": counts,
        "series_files": series_copied,
        "cache": cache_path,
        "files": sorted(files, key=lambda item: item["path"]),
    }

    if write:
        game_dir.mkdir(parents=True, exist_ok=True)
        inputs = game_dir / "inputs"
        inputs.mkdir(parents=True, exist_ok=True)
        change_src = module_dir / "change.yaml"
        if change_src.is_file():
            shutil.copy2(change_src, inputs / "change.yaml")
        (game_dir / "MANIFEST.yaml").write_text(
            yaml.safe_dump(manifest, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return {"dest": game_dir, "manifest": manifest, "bytes": sum(f["bytes"] for f in files), "written": write}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module", default="")
    ap.add_argument("--module-dir", default="")
    ap.add_argument("--plan", default=str(PLAN))
    ap.add_argument("--formal", action="store_true", help="正式归档：不传则只预检，不写盘")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    root = repo_root()
    if args.module_dir:
        module_dir = Path(args.module_dir)
    else:
        module = args.module
        if not module:
            change = read_yaml(workspace_root() / "run/change.yaml")
            module = str((change.get("game_info") or {}).get("game_id") or "")
        if not module:
            print("[FAIL] 缺 module", file=sys.stderr)
            return 2
        module_dir = workspace_root() / "run" / module
    if not module_dir.is_absolute():
        module_dir = (workspace_root() / module_dir).resolve()
    if not module_dir.is_dir():
        print("[FAIL] module 目录不存在：%s" % module_dir, file=sys.stderr)
        return 2

    result = archive(module_dir, load_plan(Path(args.plan)), root,
                     formal=args.formal, dry=args.dry_run, force=args.force)
    manifest = result["manifest"]
    label = "OK" if result["written"] else "READY"
    print("%s dest=%s stage=%s files=%d bytes=%d series=%d cache=%s" % (
        label, result["dest"],
        json.dumps(manifest["counts"], ensure_ascii=False),
        len(manifest["files"]), result["bytes"], manifest["series_files"], manifest["cache"]))
    if not result["written"]:
        print("[NOT WRITTEN] 默认不归档；确认正式归档请加 --formal")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
