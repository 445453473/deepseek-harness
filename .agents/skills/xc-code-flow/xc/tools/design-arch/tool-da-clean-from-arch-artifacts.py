# -*- coding: utf-8 -*-

# @xc.asset id: tool-da-clean-from-arch-artifacts
# @layer: tool
# @stage: da
# @profile: -
# @purpose: tool-da-clean-from-arch-artifacts
# @owners: tools

"""备份并从概要设计（3-design-arch）起清除模块产物，便于从 checked 重跑。

保留（1/2 节点）：
  - `spec_*` 全部前缀文件（无论具体几类切片——每个 profile 的 1-spec-clarify 切片名不同，
    不在这里枚举字面量；治理约束见 AGENTS.md §3.8）
  - 澄清预览.html（若有）
  - _meta/（错误录等；不在本次删除范围）
  - ref_compare/（模块本地对照工具，非 3～6 流水线产物）

清除：
  - hld.md / protocol/ / design*/ / task*.md / integration.md
  - runtime/（含 delta / tasks / gates / scaffold / backup…）
  - code_root 系列目录（如 game_hzmj；可选）
  - active_games.json 中对应 game_id（可选；默认路径读 profile
    `design-arch/bundle.yaml.scaffold.active_games_path`，不再是 Python 字面量兜底）
  - change.yaml.phase → checked（可选）

Usage:
  py -3 clean_from_arch_artifacts.py \\
    --module-dir .xflow/xc/xtemp/<module> \\
    --series-dir .xflow/xc/xcodeDev/.../src/game_<series> \\
    --game-id 42320 --profile game-mahjong \\
    --reset-phase checked
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
from pathlib import Path

_COMMON = Path(__file__).resolve().parents[1] / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import read_project_profile, repo_root as _repo_root, template_dir, workspace_dir, xflow_xc  # noqa: E402

REPO_ROOT = _repo_root()
CHANGE_PHASE = xflow_xc() / "tools" / "change_phase.py"
CHANGE_YAML = workspace_dir("xtemp") / "change.yaml"

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

# 1-spec-clarify 的切片文件统一 `spec_` 前缀（具体几类由各 profile 自定，不在这里枚举）；
# 只有非 spec_ 前缀但仍要保留的项才需要显式列出。
KEEP_ROOT_NAMES = {"澄清预览.html"}
KEEP_ROOT_PREFIXES = ("spec_",)
KEEP_DIRS = {"_meta", "ref_compare"}


def _default_active_games_path(profile: str | None) -> Path | None:
    """读 `<profile>/design-arch/bundle.yaml.scaffold.active_games_path`（无预设则 None）。"""
    if yaml is None:
        return None
    profile = profile or read_project_profile()
    if not profile:
        return None
    bundle = template_dir(profile, "design-arch", REPO_ROOT) / "bundle.yaml"
    if not bundle.is_file():
        return None
    try:
        data = yaml.safe_load(bundle.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return None
    rel = (data.get("scaffold") or {}).get("active_games_path")
    if not rel:
        return None
    p = Path(str(rel))
    return p if p.is_absolute() else (REPO_ROOT / p).resolve()


def _resolve(p: str | Path) -> Path:
    path = Path(p)
    return path if path.is_absolute() else (REPO_ROOT / path).resolve()


def _count_files(root: Path) -> int:
    if not root.exists():
        return 0
    return sum(1 for x in root.rglob("*") if x.is_file())


def backup_tree(src: Path, dst: Path, dry: bool) -> int:
    if not src.exists():
        print("[skip-backup] missing %s" % src, flush=True)
        return 0
    print("[backup] %s -> %s" % (src, dst), flush=True)
    if not dry:
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, dst)
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    return _count_files(src)


def clear_module_from_arch(module_dir: Path, dry: bool) -> list[str]:
    removed: list[str] = []
    # root files
    for p in sorted(module_dir.iterdir()):
        name = p.name
        if name in KEEP_DIRS:
            print("[keep] %s/" % name, flush=True)
            continue
        if p.is_file():
            if name in KEEP_ROOT_NAMES or name.startswith(KEEP_ROOT_PREFIXES):
                print("[keep] %s" % name, flush=True)
                continue
            print("[del] %s" % p.relative_to(REPO_ROOT), flush=True)
            removed.append(str(p))
            if not dry:
                p.unlink()
            continue
        if p.is_dir():
            # design / protocol / runtime / others except _meta
            print("[del-tree] %s/" % p.relative_to(REPO_ROOT), flush=True)
            removed.append(str(p))
            if not dry:
                shutil.rmtree(p)
    return removed


def remove_game_id(active_games: Path, game_id: str, dry: bool) -> bool:
    if not active_games.is_file():
        print("[skip] active_games missing: %s" % active_games, flush=True)
        return False
    data = json.loads(active_games.read_text(encoding="utf-8"))
    ids = [str(x) for x in (data.get("game_ids") or [])]
    if game_id not in ids:
        print("[skip] game_id %s not in active_games" % game_id, flush=True)
        return False
    print("[edit] remove game_id %s from %s" % (game_id, active_games), flush=True)
    if dry:
        return True
    data["game_ids"] = [x for x in ids if x != game_id]
    active_games.write_text(
        json.dumps(data, ensure_ascii=False, indent=4) + "\n", encoding="utf-8"
    )
    return True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Backup then clean artifacts from design-arch onward"
    )
    ap.add_argument("--module-dir", required=True)
    ap.add_argument(
        "--series-dir",
        default="",
        help="code_root series dir to delete after backup (e.g. …/game_<series>)",
    )
    ap.add_argument("--game-id", default="", help="remove from active_games.json")
    ap.add_argument(
        "--active-games",
        default="",
        help="path to active_games.json (auto-detect under series-dir parents if empty)",
    )
    ap.add_argument(
        "--profile",
        default="",
        help="用于兜底解析 active_games.json（读 <profile>/design-arch/bundle.yaml；"
        "为空则读 change.yaml.project_profile）",
    )
    ap.add_argument(
        "--reset-phase",
        default="checked",
        help="set change.yaml.phase (default checked; empty=skip)",
    )
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--tag", default="from-arch")
    args = ap.parse_args(argv)

    module_dir = _resolve(args.module_dir)
    if not module_dir.is_dir():
        print("[ERR] module-dir missing: %s" % module_dir, flush=True)
        return 2

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    archive = (
        REPO_ROOT
        / ".xflow"
        / "xc"
        / "xtemp"
        / "_archive"
        / ("%s-%s-%s" % (module_dir.name, args.tag, stamp))
    )
    print("[archive] %s" % archive, flush=True)

    # 1) backup full module + series (outside module, survives clean)
    n_mod = backup_tree(module_dir, archive / "module", args.dry_run)
    series_dir = _resolve(args.series_dir) if args.series_dir else None
    n_series = 0
    if series_dir:
        n_series = backup_tree(series_dir, archive / "series" / series_dir.name, args.dry_run)

    if not args.dry_run:
        archive.mkdir(parents=True, exist_ok=True)
        (archive / "MANIFEST.md").write_text(
            "\n".join(
                [
                    "# Archive MANIFEST",
                    "",
                    "| 项 | 值 |",
                    "| --- | --- |",
                    "| time | %s |" % stamp,
                    "| tag | %s |" % args.tag,
                    "| module | %s |" % module_dir,
                    "| module_files | %d |" % n_mod,
                    "| series | %s |" % (series_dir or "(none)"),
                    "| series_files | %d |" % n_series,
                    "| keep | spec_* / 澄清预览.html / _meta / ref_compare |",
                    "| clear | hld/protocol/design/task/runtime + series code |",
                    "| phase_reset | %s |" % (args.reset_phase or "(skip)"),
                    "",
                ]
            ),
            encoding="utf-8",
        )

    # 2) clear module from-arch products
    removed = clear_module_from_arch(module_dir, args.dry_run)

    # 3) clear series code
    if series_dir and series_dir.is_dir():
        print("[del-tree] %s/" % series_dir, flush=True)
        if not args.dry_run:
            shutil.rmtree(series_dir)

    # 4) active_games
    if args.game_id:
        ag = _resolve(args.active_games) if args.active_games else None
        if ag is None and series_dir:
            cand = series_dir.parents
            for parent in [series_dir] + list(series_dir.parents):
                hit = parent / "tool" / "active_games.json"
                if hit.is_file():
                    ag = hit
                    break
        if ag is None:
            hit = _default_active_games_path(args.profile or None)
            if hit is not None and hit.is_file():
                ag = hit
        if ag:
            remove_game_id(ag, str(args.game_id), args.dry_run)
        else:
            print("[WARN] active_games.json not found", flush=True)

    # 5) phase → checked
    if args.reset_phase:
        cmd = [
            sys.executable if sys.executable else "py",
            str(CHANGE_PHASE) if Path(sys.executable).name.startswith("python") else "-3",
        ]
        # Prefer `py -3` style when available
        cmd = [
            "py",
            "-3",
            str(CHANGE_PHASE),
            "--set",
            args.reset_phase,
            "--path",
            str(CHANGE_YAML),
        ]
        print("[phase] " + " ".join(cmd), flush=True)
        if not args.dry_run:
            rc = subprocess.call(cmd)
            if rc != 0:
                return rc

    print(
        "[OK] archive=%s removed_entries=%d module_kept=specs+_meta"
        % (archive, len(removed)),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
