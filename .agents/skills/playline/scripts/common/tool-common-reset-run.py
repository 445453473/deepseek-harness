# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-reset-run
# @layer: tool
# @stage: -
# @profile: -
# @purpose: tool-common-reset-run
# @owners: tools/common
# @xc.role: generic-engine

"""清理指定阶段自己的 run 产物（不删下游），并把 phase 回退到上一阶段。
增量/变种（change.yaml.delta_of）只清当前模块；基类 stable / 整条系列禁止删。

横切入口，不绑 profile / 游戏名。只删该阶段声明过的产物名；`_meta` / `ref_compare` 永不删。
默认不备份；`--backup` 才备份到仓库外 `archive.root`（`XFLOW_ARCHIVE_ROOT` / `profile.archive_root` / `clean-artifact-skill/references/yaml/stages.yaml`）。

Usage:
  py -3 scripts/common/tool-common-reset-run.py --from 3
  py -3 scripts/common/tool-common-reset-run.py --from write-blueprint --module 42272
  py -3 scripts/common/tool-common-reset-run.py --from replay-table --dry-run
  py -3 … --from 3 --with-code --series-dir <code_root>/src/game_<series>
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import uuid
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from bootstrap import resolve_workspace_path, workspace_root  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO_ROOT = Path(__file__).resolve().parents[2]
CHANGE_YAML = workspace_root() / "run" / "change.yaml"
CHANGE_PHASE = HERE / "tool-common-change-phase.py"
XTEMP = workspace_root() / "run"

KEEP_DIRS = frozenset({"_meta", "ref_compare"})
SPEC_CHECK_REPORT = "spec_check_report.md"
ID_RE = re.compile(r"(?m)^\s*id:\s*['\"]?([A-Za-z0-9_][\w-]*)")
GAME_ID_RE = re.compile(r"(?m)^\s*game_id:\s*['\"]?([A-Za-z0-9_][\w-]*)")
DELTA_RE = re.compile(r"(?m)^\s*delta_of:\s*['\"]?([A-Za-z0-9_][\w-]*)")
SERIES_RE = re.compile(r"(?m)^\s*logic_series:\s*['\"]?([A-Za-z0-9_][\w-]*)")
GAME_RE = re.compile(r"(?m)^\s*logic_game:\s*['\"]?([A-Za-z0-9_][\w-]*)")
PHASE_LINE_RE = re.compile(r"(?m)^\s*phase\s*:\s*.+$")
ARCHIVE_CFG = (
    REPO_ROOT
    / "skills"
    / "reset-run"
    / "clean-artifact-skill"
    / "references"
    / "yaml"
    / "stages.yaml"
)


def _profile_backup_root() -> str:
    try:
        if str(HERE) not in sys.path:
            sys.path.insert(0, str(HERE))
        from profile_yaml import profile_data  # noqa: E402

        return str(profile_data().get("archive_root") or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def default_backup_root() -> str:
    env = os.environ.get("XFLOW_ARCHIVE_ROOT", "").strip()
    if env:
        return env
    root = _profile_backup_root()
    if root:
        return root
    try:
        cfg = yaml.safe_load(ARCHIVE_CFG.read_text(encoding="utf-8")) or {}
        root = str((cfg.get("archive") or {}).get("root") or "").strip()
        if root:
            return root
    except Exception:  # noqa: BLE001
        pass
    return ""


@dataclass(frozen=True)
class Stage:
    key: str
    aliases: tuple[str, ...]
    writes_phase: str | None
    reset_phase: str | None
    root_names: tuple[str, ...] = ()
    root_globs: tuple[str, ...] = ()
    root_dirs: tuple[str, ...] = ()
    runtime_names: tuple[str, ...] = ()
    runtime_globs: tuple[str, ...] = ()
    runtime_dirs: tuple[str, ...] = ()
    skip_dir_names: tuple[str, ...] = ()


# 各阶段只声明自己的产物；--from N 只删该阶段，不扫下游。
STAGES: tuple[Stage, ...] = (
    Stage(
        key="brief",
        aliases=("1", "brief", "brief", "clarify", "clarified", "spec-check", "check", "brief_locked"),
        writes_phase="brief_locked",
        reset_phase=None,
        root_dirs=("brief", "2-spec-check"),
    ),
    Stage(
        key="contract",
        aliases=("2", "contract", "freeze-contract", "contract", "arch", "contract_frozen"),
        writes_phase="contract_frozen",
        reset_phase="brief_locked",
        root_dirs=("contract",),
    ),
    Stage(
        key="blueprint",
        aliases=("3", "blueprint", "write-blueprint", "blueprint", "detail", "blueprint_ready"),
        writes_phase="blueprint_ready",
        reset_phase="contract_frozen",
        root_dirs=("blueprint",),
    ),
    Stage(
        key="land-source",
        aliases=("4", "land-source", "4code", "code"),
        writes_phase="source_landed",
        reset_phase="blueprint_ready",
        root_dirs=("land-source",),
    ),
    Stage(
        key="replay-table",
        aliases=("5", "replay-table", "test-rule"),
        writes_phase=None,
        reset_phase="source_landed",
        root_dirs=("replay-table",),
    ),
    Stage(
        key="accept-build",
        aliases=("6", "accept-build", "test-verify", "verify", "build_accepted"),
        writes_phase="build_accepted",
        reset_phase="source_landed",
        root_names=("test_verify_report.md", "test_verify_report.html", "verify-repair-record.md", "report_meta.json"),
        root_dirs=("accept-build",),
        runtime_globs=("gates/*/verify", "gates/proto", "gates/localdev"),
    ),
)


def resolve_stage(raw: str) -> Stage:
    key = (raw or "").strip().lower()
    if not key:
        raise ValueError("empty --from")
    for stage in STAGES:
        aliases = {stage.key.lower(), *(a.lower() for a in stage.aliases)}
        if key in aliases:
            return stage
    raise ValueError("unknown stage: %s" % raw)


ANALYSIS_REPORT = {
    "brief": "brief/runtime/analysis/report.md",
    "contract": "contract/runtime/analysis/report.md",
    "blueprint": "blueprint/runtime/analysis/report.md",
    "land-source": "land-source/runtime/analyze_phase1.md",
}

DOWNSTREAM = {
    "brief": ["contract", "blueprint", "land-source", "replay-table", "accept-build"],
    "contract": ["blueprint", "land-source", "replay-table", "accept-build"],
    "blueprint": ["land-source", "replay-table", "accept-build"],
    "land-source": ["replay-table", "accept-build"],
    "replay-table": ["accept-build"],
    "accept-build": [],
}


def canonical_stage(stage: Stage) -> str:
    if stage.key in DOWNSTREAM:
        return stage.key
    aliases = {a.lower() for a in stage.aliases}
    return stage.key


def analysis_report_hash(module_dir: Path, stage: str) -> str:
    rel = ANALYSIS_REPORT.get(stage)
    if not rel:
        return ""
    path = module_dir / rel
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16] if path.is_file() else ""


def clear_lane_done(module_dir: Path, stage: Stage, dry: bool) -> None:
    canon = canonical_stage(stage)
    for name in [canon, *(DOWNSTREAM.get(canon) or [])]:
        folder = module_dir / "runtime" / "lane_done"
        for path in sorted(folder.glob("%s.*.json" % name)):
            print("[lane] clear %s" % path, flush=True)
            if not dry:
                path.unlink()


def mark_stale(module_dir: Path, stage: Stage, dry: bool) -> Path | None:
    canon = canonical_stage(stage)
    downstream = DOWNSTREAM.get(canon) or []
    if not downstream:
        return None
    path = module_dir / "runtime" / "clean_stale.yaml"
    data = {}
    if path.is_file():
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except (OSError, ValueError):
            data = {}
    stages = data.get("stages") or {}
    at = dt.datetime.now().timestamp()
    event_id = uuid.uuid4().hex
    for item in downstream:
        stages[item] = {"from": canon, "at": at, "event_id": event_id,
                        "report_hash": analysis_report_hash(module_dir, item)}
    data = {"version": 1, "stages": stages}
    if not dry:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print("[stale] %s -> %s" % (canon, ",".join(downstream)), flush=True)
    return path


def _read_change_text(path: Path) -> str:
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def default_module(change_yaml: Path = CHANGE_YAML) -> str | None:
    text = _read_change_text(change_yaml)
    for cre in (ID_RE, GAME_ID_RE):
        m = cre.search(text)
        if m:
            return m.group(1)
    return None


def change_meta(module_dir: Path) -> dict:
    """读模块自己的 change.yaml；增量/变种用 delta_of 指向基类模块。"""
    text = _read_change_text(module_dir / "change.yaml") or _read_change_text(CHANGE_YAML)
    m = DELTA_RE.search(text)
    s = SERIES_RE.search(text)
    g = GAME_RE.search(text)
    return {"delta_of": m.group(1) if m else "", "series": s.group(1) if s else "", "game": g.group(1) if g else ""}




def _default_game_dir(meta: dict) -> Path | None:
    try:
        if str(HERE) not in sys.path:
            sys.path.insert(0, str(HERE))
        from profile_yaml import profile_data, layout_path  # noqa: E402

        data = profile_data()
        raw = str(data.get("code_root") or "").strip()
        series = str(meta.get("series") or "").strip()
        game = str(meta.get("game") or "").strip()
        if not raw or not series or not game:
            return None
        code_root = _resolve_repo_path(raw)
        return layout_path(code_root, "game_dir", series=series, game=game)
    except Exception:  # noqa: BLE001
        return None

def _resolve_repo_path(p: str | Path) -> Path:
    path = Path(p)
    return path if path.is_absolute() else resolve_workspace_path(str(path))


def _skip_spec_check_report(path: Path) -> bool:
    return path.name == SPEC_CHECK_REPORT


def _collect_stage_targets(module_dir: Path, stage: Stage) -> list[Path]:
    if stage.key in {"brief", "contract", "blueprint", "land-source", "replay-table"}:
        out = []
        for name in stage.root_dirs or (stage.key,):
            path = module_dir / name
            if path.exists():
                out.append(path)
        return out
    stage_dir = module_dir / stage.key if stage.key == "accept-build" else module_dir
    if stage.key == "accept-build":
        out = [stage_dir] if stage_dir.exists() else []
        for name in stage.root_names:
            path = module_dir / name
            if path.exists():
                out.append(path)
        runtime = module_dir / "runtime"
        for pattern in stage.runtime_globs:
            for path in runtime.glob(pattern):
                out.append(path)
        return out

    out: list[Path] = []
    runtime = module_dir / "runtime"

    def add(path: Path) -> None:
        if path.exists():
            out.append(path)

    for name in stage.root_names:
        add(module_dir / name)
    for pattern in stage.root_globs:
        for p in module_dir.glob(pattern):
            if p.is_file() and stage.key == "brief" and _skip_spec_check_report(p):
                continue
            if p.name in KEEP_DIRS or (p.is_dir() and p.name in KEEP_DIRS):
                continue
            add(p)
    for name in stage.root_dirs:
        if name in KEEP_DIRS:
            continue
        add(module_dir / name)
    for name in stage.runtime_names:
        add(runtime / name)
    for pattern in stage.runtime_globs:
        for p in runtime.glob(pattern):
            add(p)
    for name in stage.runtime_dirs:
        folder = runtime / name
        if stage.skip_dir_names and folder.is_dir():
            for child in folder.iterdir():
                if child.name in stage.skip_dir_names or child.name in KEEP_DIRS:
                    continue
                if child.is_dir():
                    for nested in child.iterdir():
                        if nested.name in stage.skip_dir_names:
                            continue
                        add(nested)
                else:
                    add(child)
            continue
        add(folder)
    return out


def collect_targets(module_dir: Path, from_stage: Stage) -> list[Path]:
    return _collapse_covered(_collect_stage_targets(module_dir, from_stage))


def _collapse_covered(paths: list[Path]) -> list[Path]:
    """Drop files already covered by a parent directory in the same list."""
    resolved = [(p, p.resolve()) for p in paths]
    dirs = [r for p, r in resolved if p.is_dir()]
    kept: list[Path] = []
    for path, res in resolved:
        if any(d != res and _is_relative_to(res, d) for d in dirs):
            continue
        kept.append(path)
    return kept


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def backup_tree(src: Path, dst: Path, dry: bool) -> int:
    if not src.exists():
        return 0
    print("[backup] %s -> %s" % (src, dst), flush=True)
    if not dry:
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
    if src.is_dir():
        return sum(1 for x in src.rglob("*") if x.is_file())
    return 1


def _chmod_writable(path: Path) -> None:
    """删前放开只读生成物，避免半删残留。"""
    try:
        if path.is_dir():
            for root, dirs, files in os.walk(path):
                for name in dirs + files:
                    p = Path(root) / name
                    try:
                        os.chmod(p, p.stat().st_mode | 0o200)
                    except OSError:
                        pass
            os.chmod(path, path.stat().st_mode | 0o200)
        elif path.exists():
            os.chmod(path, path.stat().st_mode | 0o200)
    except OSError:
        pass


def _rm(path: Path, dry: bool) -> None:
    if path.is_file() or path.is_symlink():
        print("[del] %s" % path, flush=True)
        if not dry:
            _chmod_writable(path)
            path.unlink()
        return
    if path.is_dir():
        print("[del-tree] %s/" % path, flush=True)
        if not dry:
            _chmod_writable(path)
            shutil.rmtree(path)
        return
    print("[skip] %s" % path, flush=True)


def _clear_phase_line(path: Path, dry: bool) -> int:
    if not path.is_file():
        print("[skip] no change.yaml to clear phase", flush=True)
        return 0
    text = path.read_text(encoding="utf-8")
    if not PHASE_LINE_RE.search(text):
        print("[phase] no phase field", flush=True)
        return 0
    new_text = PHASE_LINE_RE.sub("", text)
    new_text = re.sub(r"\n{3,}", "\n\n", new_text)
    print("[phase] remove phase field", flush=True)
    if dry:
        return 0
    bak = path.with_suffix(path.suffix + ".bak")
    bak.write_text(text, encoding="utf-8")
    path.write_text(new_text, encoding="utf-8")
    return 0


def _set_phase(value: str, dry: bool) -> int:
    cmd = [sys.executable, str(CHANGE_PHASE), "--set", value, "--path", str(CHANGE_YAML)]
    print("[phase] " + " ".join(cmd), flush=True)
    if dry:
        return 0
    return subprocess.call(cmd)


def _default_active_games(profile: str | None) -> Path | None:
    try:
        import yaml  # type: ignore
    except ImportError:
        return None
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    from bootstrap import workspace_root,  read_project_profile, template_dir  # noqa: E402

    profile = profile or read_project_profile()
    if not profile:
        return None
    bundle = template_dir(profile, "contract", REPO_ROOT) / "bundle.yaml"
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
    return p if p.is_absolute() else resolve_workspace_path(str(p))


def _remove_game_id(active_games: Path, game_id: str, dry: bool) -> None:
    if not active_games.is_file():
        print("[skip] active_games missing: %s" % active_games, flush=True)
        return
    data = json.loads(active_games.read_text(encoding="utf-8"))
    ids = [str(x) for x in (data.get("game_ids") or [])]
    if game_id not in ids:
        print("[skip] game_id %s not in active_games" % game_id, flush=True)
        return
    print("[edit] remove game_id %s from %s" % (game_id, active_games), flush=True)
    if dry:
        return
    data["game_ids"] = [x for x in ids if x != game_id]
    active_games.write_text(
        json.dumps(data, ensure_ascii=False, indent=4) + "\n", encoding="utf-8"
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Clean run artifacts of one flow stage (not downstream)"
    )
    ap.add_argument(
        "--from",
        dest="from_stage",
        default="",
        help="stage whose artifacts to delete: 1..7 / contract / contract_frozen / …；与 --all 二选一",
    )
    ap.add_argument(
        "--all",
        action="store_true",
        help="清理整个模块的全部阶段产物 + runtime + 旧归档 _archive + stable + 全局 _rules（可配合 --with-code）",
    )
    ap.add_argument("--module", default="", help="run module name; default change.yaml id")
    ap.add_argument("--module-dir", default="", help="override module directory")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--backup", action="store_true", help="back up to archive.root (default: no backup)")
    ap.add_argument("--no-backup", action="store_true", help="deprecated no-op; no backup is the default")
    ap.add_argument("--backup-dir", default="", help="override archive.root; must be outside repo")
    ap.add_argument("--no-reset-phase", action="store_true")
    ap.add_argument("--with-code", dest="with_code", action="store_true", default=True, help="also delete the game code dir (default: on; use --no-code to skip)")
    ap.add_argument("--no-code", dest="with_code", action="store_false", help="skip game code deletion")
    ap.add_argument("--game-dir", default="", help="game code dir, e.g. .../game_<series>/<game>_server")
    ap.add_argument("--whole-series", action="store_true", help="allow deleting the whole series dir (explicit)")
    ap.add_argument("--yes", action="store_true", help="confirm code deletion")
    ap.add_argument("--series-dir", default="", help="legacy; only with --whole-series")
    ap.add_argument("--game-id", default="", help="id to drop from active_games.json")
    ap.add_argument("--active-games", default="", help="path to active_games.json")
    ap.add_argument("--profile", default="", help="profile for active_games bundle fallback")
    args = ap.parse_args(argv)

    if args.all:
        stage = Stage(key="all", aliases=("all",), writes_phase=None, reset_phase=None)
    else:
        try:
            stage = resolve_stage(args.from_stage)
        except ValueError as exc:
            print("[ERR] %s" % exc, flush=True)
            print(
                "合法 --from: "
                + ", ".join(s.key for s in STAGES)
                + "（或 1..6 / clarified..build_accepted；或用 --all）",
                flush=True,
            )
            return 2

    if args.module_dir:
        module_dir = _resolve_repo_path(args.module_dir)
    else:
        module = args.module.strip() or default_module()
        if not module:
            print("[ERR] need --module / --module-dir or change.yaml id", flush=True)
            return 2
        module_dir = XTEMP / module

    if not module_dir.is_dir():
        if args.all:
            print("[skip] module-dir missing (already clean): %s" % module_dir, flush=True)
        else:
            print("[ERR] module-dir missing: %s" % module_dir, flush=True)
            return 2

    meta = change_meta(module_dir)
    base_module = meta.get("delta_of", "")
    series = meta.get("series", "") or "unknown"
    baseline_dir = XTEMP / "stable" / series / module_dir.name
    if base_module:
        base_dir = XTEMP / base_module
        base_meta = change_meta(base_dir) if (base_dir / "change.yaml").is_file() else meta
        baseline_base = XTEMP / "stable" / (base_meta.get("series", "") or series) / base_module
    else:
        baseline_base = None
    rules_dir = XTEMP / "_rules"
    targets = [] if (args.all and not module_dir.is_dir()) else ([module_dir] if stage.key == "all" else collect_targets(module_dir, stage))
    print(
        "[reset-run] from=%s reset_phase=%s module=%s dry=%s"
        % (stage.key, stage.reset_phase or "(clear)", module_dir, args.dry_run),
        flush=True,
    )

    series_dir = _resolve_repo_path(args.series_dir) if args.series_dir else None
    game_dir = _resolve_repo_path(args.game_dir) if args.game_dir else None
    code_target = None
    code_stages = {"contract", "blueprint", "land-source", "all"}
    if args.with_code and stage.key in code_stages:
        if game_dir is None:
            game_dir = _default_game_dir(meta)
        if game_dir is not None:
            code_target = game_dir
        elif series_dir is not None and args.whole_series:
            code_target = series_dir
        elif series_dir is not None:
            print("[ERR] refusing to delete whole series: %s" % series_dir, flush=True)
            print("[ERR] pass --game-dir <.../game_<series>/<game>_server> or add --whole-series", flush=True)
            return 2
        else:
            print("[WARN] code dir not found; skip code cleanup", flush=True)
        # 文档约定：--with-code 删除任何代码目录都必须显式 --yes；dry-run 除外。
        if code_target is not None and not args.dry_run and not args.yes:
            print("[plan] delete code dir: %s" % code_target, flush=True)
            print("[ERR] code deletion needs --yes (use --dry-run to inspect)", flush=True)
            return 2
        if code_target is not None:
            print("[plan] delete code dir: %s" % code_target, flush=True)
        if base_module:
            if args.whole_series or (series_dir is not None and code_target == series_dir):
                print(
                    "[ERR] 增量/变种模块 %s 禁止删整条系列；基类 %s 必须保留，请用 --game-dir 只删变种实现"
                    % (module_dir.name, base_module),
                    flush=True,
                )
                return 2
            if code_target is None:
                print(
                    "[ERR] 增量/变种模块 %s 清理代码必须显式 --game-dir，禁止按 --series-dir 推断"
                    % module_dir.name,
                    flush=True,
                )
                return 2
            if "common" in [p.lower() for p in code_target.parts] or code_target.name == "common_game":
                print("[ERR] 拒绝删除基类目录: %s" % code_target, flush=True)
                return 2

    backup_root = None
    if args.backup:
        raw_root = str(args.backup_dir or default_backup_root()).strip()
        if not raw_root:
            print(
                "[ERR] 未配置仓库外备份根：设置 XFLOW_ARCHIVE_ROOT 或传 --backup-dir",
                flush=True,
            )
            return 2
        resolved_root = _resolve_repo_path(raw_root).resolve()
        if resolved_root == REPO_ROOT or REPO_ROOT in resolved_root.parents:
            print("[ERR] 备份根必须在仓库外: %s" % resolved_root, flush=True)
            return 2
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_root = (
            resolved_root
            / ("%s-clean-%s-%s" % (module_dir.name, stage.key, stamp))
        )
        n = backup_tree(module_dir, backup_root / "module", args.dry_run)
        if args.all and baseline_dir.is_dir() and baseline_dir != baseline_base:
            backup_tree(baseline_dir, backup_root / "stable", args.dry_run)
        if args.all and rules_dir.is_dir():
            backup_tree(rules_dir, backup_root / "rules", args.dry_run)
        n_series = 0
        if code_target is not None:
            n_series = backup_tree(code_target, backup_root / "code" / code_target.name, args.dry_run)
        if not args.dry_run:
            backup_root.mkdir(parents=True, exist_ok=True)
            (backup_root / "MANIFEST.md").write_text(
                "\n".join(
                    [
                        "# Archive MANIFEST",
                        "",
                        "| 项 | 值 |",
                        "| --- | --- |",
                        "| time | %s |" % stamp,
                        "| from | %s |" % stage.key,
                        "| module | %s |" % module_dir,
                        "| module_files | %d |" % n,
                        "| code | %s |" % (code_target or "(none)"),
                        "| code_files | %d |" % n_series,
                        "| reset_phase | %s |" % (stage.reset_phase or "(clear)"),
                        "",
                    ]
                ),
                encoding="utf-8",
            )
    else:
        print("[backup] skipped (default: no backup)", flush=True)

    removed = 0
    for path in targets:
        if path.name in KEEP_DIRS:
            print("[keep] %s/" % path.name, flush=True)
            continue
        _rm(path, args.dry_run)
        removed += 1
    if args.all and rules_dir.is_dir():
        _rm(rules_dir, args.dry_run)
        removed += 1
        print("[clean] global _rules removed: %s" % rules_dir, flush=True)
    if args.all and baseline_dir.is_dir() and baseline_dir != baseline_base:
        _rm(baseline_dir, args.dry_run)
        removed += 1
        print("[clean] stable removed: %s" % baseline_dir, flush=True)
    if args.all and baseline_base and baseline_base.is_dir() and baseline_base != baseline_dir:
        print("[keep] base stable: %s" % baseline_base, flush=True)

    if code_target is not None:
        if code_target.is_dir():
            _rm(code_target, args.dry_run)
        game_id = args.game_id.strip() or default_module()
        if game_id:
            ag = _resolve_repo_path(args.active_games) if args.active_games else None
            if ag is None:
                ag = _default_active_games(args.profile or None)
            if ag:
                _remove_game_id(ag, str(game_id), args.dry_run)
            else:
                print("[WARN] active_games.json not found", flush=True)
        elif args.series_dir:
            print("[WARN] --with-code: no --game-id / change.yaml id, skip active_games", flush=True)

    if stage.key == "all":
        legacy = XTEMP / "_archive"
        if legacy.exists():
            _rm(legacy, args.dry_run)

    if not args.no_reset_phase:
        if stage.reset_phase:
            rc = _set_phase(stage.reset_phase, args.dry_run)
            if rc != 0:
                return rc
        else:
            rc = _clear_phase_line(CHANGE_YAML, args.dry_run)
            if rc != 0:
                return rc

    if stage.key != "all":
        clear_lane_done(module_dir, stage, args.dry_run)
        mark_stale(module_dir, stage, args.dry_run)

    print(
        "[OK] from=%s removed=%d backup=%s"
        % (stage.key, removed, backup_root or "(no-backup)"),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
