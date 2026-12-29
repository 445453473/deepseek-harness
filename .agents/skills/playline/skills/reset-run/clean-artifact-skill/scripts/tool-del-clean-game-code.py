#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 profile 清理单游戏代码与配置的生成物；共享目录需显式 --with-shared。"""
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
from bootstrap import resolve_workspace_path, workspace_root  # noqa: E402

import argparse
import shutil
import sys
import time
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None


def read_change(path: Path) -> dict:
    if yaml is None or not path.is_file():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8", errors="replace")) or {}


def collect(repo: Path, code_root: Path, series: str, game: str, with_shared: bool) -> list[Path]:
    common = repo / "scripts/common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from profile_yaml import layout_path, profile_data
    if not series or not game or any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-" for c in series + game):
        raise ValueError("系列或游戏身份无效")
    game_dir = layout_path(code_root, "game_dir", series=series, game=game)
    shared = layout_path(code_root, "common_dir", series=series, game=game) if with_shared else None
    if game_dir is None or (with_shared and shared is None):
        raise ValueError("profile 缺 game_dir/common_dir，禁止猜测清理目标")
    root_resolved = code_root.resolve()
    for target in (game_dir, shared):
        if target is not None and (target.resolve() == root_resolved or root_resolved not in target.resolve().parents):
            raise ValueError("清理目录不在代码根内：%s" % target)
    targets = [game_dir]
    if shared is not None:
        targets.append(shared)
    clean = profile_data(repo).get("clean") or {}
    for key in ("code_targets", "code_globs"):
        for raw in clean.get(key) or []:
            rel = str(raw).format(series=series, game=game)
            path = Path(rel)
            if path.is_absolute() or ".." in path.parts:
                raise ValueError("清理配置必须相对代码根：%s" % rel)
            if key == "code_globs":
                matches = list(code_root.glob(rel))
                if any(root_resolved not in p.resolve().parents for p in matches):
                    raise ValueError("清理匹配超出代码根：%s" % rel)
                targets.extend(matches)
            else:
                target = code_root / path
                if root_resolved not in target.resolve().parents:
                    raise ValueError("清理配置超出代码根：%s" % rel)
                targets.append(target)
    protected = layout_path(code_root, "series_dir", series=series, game=game)
    frame = layout_path(code_root, "frame_dir", series=series, game=game)
    for target in targets:
        resolved = target.resolve()
        for label, guarded in (("系列", protected), ("框架", frame)):
            if guarded is not None and (resolved == guarded.resolve() or resolved in guarded.resolve().parents):
                raise ValueError("清理目标覆盖%s目录：%s" % (label, target))
        if shared is None and (resolved == code_root.resolve() or resolved in game_dir.resolve().parents):
            raise ValueError("清理目标覆盖游戏父目录：%s" % target)
    return list(dict.fromkeys(targets))


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--module", default="")
    ap.add_argument("--series", default="")
    ap.add_argument("--game", default="")
    ap.add_argument("--code-root", default="")
    ap.add_argument("--with-shared", action="store_true", help="连 src/game_<series>/common_game 一起删")
    ap.add_argument("--backup-dir", default="")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    repo = Path(__file__).resolve().parents[4]
    change = read_change(workspace_root() / "run" / "change.yaml")
    info = change.get("game_info") or {}
    project = change.get("project_info") or {}
    series = args.series or str(info.get("logic_series") or "")
    game = args.game or str(info.get("logic_game") or "")
    common = repo / "scripts/common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from profile_yaml import profile_data
    raw_root = args.code_root or project.get("server_code_root") or profile_data(repo).get("code_root")
    if not raw_root:
        print("FAIL 缺 code_root")
        return 2
    code_root = Path(raw_root)
    if not code_root.is_absolute():
        code_root = resolve_workspace_path(str(code_root))
    if not series or not game or not code_root.is_dir():
        print("FAIL 缺 series / game / code_root")
        return 2
    if args.module and args.module != str(info.get("game_id") or ""):
        print("FAIL 模块与当前身份不一致，拒绝清理")
        return 2

    try:
        targets = collect(repo, code_root, series, game, args.with_shared)
    except ValueError as exc:
        print("FAIL %s" % exc)
        return 2
    existing = [p for p in targets if p.exists()]
    if not existing:
        print("OK 无匹配产物")
        return 0

    archive = None
    if args.backup_dir and not args.dry_run:
        archive = Path(args.backup_dir) / (args.module or str(info.get("game_id") or "module")) / time.strftime("%Y%m%d-%H%M%S")
        for p in existing:
            dst = archive / p.relative_to(code_root if code_root in p.parents else repo)
            dst.parent.mkdir(parents=True, exist_ok=True)
            if p.is_dir():
                shutil.copytree(p, dst, dirs_exist_ok=True)
            else:
                shutil.copy2(p, dst)

    for p in existing:
        if args.dry_run:
            print("[dry-run] %s" % p)
        elif p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
            print("[del-tree] %s" % p)
        elif p.is_file():
            p.unlink()
            print("[del] %s" % p)
    if archive:
        print("[archive] %s" % archive)
    print("[OK] game=%s shared=%s targets=%d" % (game, args.with_shared, len(existing)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
