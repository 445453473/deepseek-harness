# -*- coding: utf-8 -*-
"""按最新 SDD 产物方案清除指定阶段 / 子步 run 产物。

清单：references/yaml/stages.yaml。禁止手删。默认不备份；`--backup` 才写仓库外 archive.root（`XFLOW_ARCHIVE_ROOT` / `profile.archive_root`）。
`--type` 只清子步、不回退 phase。`_meta` / `ref_compare` 永不删。
系列骨架只属于 contract：`--from 2` 整阶段或 `--type scaffold` 才删代码。
删哪些代码只读 code_ownership（contract/runtime/code_ownership.yaml，缺了再调同一套 build）：
new 删可写的本局和 common；existing 只删本局，系列目录只读。禁止在这里重判。
清 4 剥写码、按 game_simple 还原骨架、保留 proto，不整棵删。
"""
from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import importlib.util
import json
import os
import re
import shutil

import yaml
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
SKILL_ROOT = HERE.parent
STAGES_YAML = SKILL_ROOT / "references" / "yaml" / "stages.yaml"
_COMMON = next(p / "scripts" / "common" for p in Path(__file__).resolve().parents if (p / "scripts" / "common").is_dir())
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import resolve_workspace_path, workspace_root  # noqa: E402


def _find_repo_root() -> Path:
    starts = [Path(__file__).parent, Path(__file__).resolve().parent, Path.cwd()]
    seen: set[Path] = set()
    found: list[Path] = []
    for start in starts:
        for p in [start, *start.parents]:
            if p in seen:
                continue
            seen.add(p)
            if ((p / "SKILL.md").is_file() and (p / "scripts").is_dir()):
                found.append(p)
    if not found:
        raise SystemExit("[ERR] cannot find skill package root containing xc/")
    for p in found:
        if (p / "skills" / "reset-run" / "clean-artifact-skill").exists():
            return p
    return found[0]


REPO_ROOT = _find_repo_root()
XTEMP = workspace_root() / "run"
CHANGE_YAML = XTEMP / "change.yaml"
CHANGE_PHASE = REPO_ROOT / "scripts" / "common" / "tool-common-change-phase.py"

ID_RE = re.compile(r"(?m)^\s*id:\s*['\"]?([A-Za-z0-9_][\w-]*)")
GAME_ID_RE = re.compile(r"(?m)^\s*game_id:\s*['\"]?([A-Za-z0-9_][\w-]*)")
LOGIC_GAME_RE = re.compile(r"(?m)^\s*logic_game:\s*['\"]?([A-Za-z0-9_][\w-]*)")
PHASE_LINE_RE = re.compile(r"(?m)^\s*phase\s*:\s*.+$")


def _load_yaml(path: Path) -> dict:
    try:
        import yaml  # type: ignore
    except ImportError as exc:
        raise SystemExit("[ERR] need PyYAML to read %s" % path) from exc
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise SystemExit("[ERR] stages.yaml is not a mapping")
    return data


def _read_text(path: Path) -> str:
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def default_module(change_yaml: Path = CHANGE_YAML) -> str | None:
    text = _read_text(change_yaml)
    for cre in (ID_RE, GAME_ID_RE):
        m = cre.search(text)
        if m:
            return m.group(1)
    return None


def _resolve_repo_path(p: str | Path) -> Path:
    path = Path(p)
    return path if path.is_absolute() else resolve_workspace_path(str(path))


def resolve_stage(cfg: dict, raw: str) -> dict:
    key = (raw or "").strip().lower()
    if not key:
        raise ValueError("empty --from")
    for stage in cfg.get("stages") or []:
        aliases = {str(stage["key"]).lower()}
        aliases.update(str(a).lower() for a in (stage.get("aliases") or []))
        if key in aliases:
            return stage
    raise ValueError("unknown stage: %s" % raw)


def _add(out: list[Path], path: Path) -> None:
    if path.exists():
        out.append(path)


def _collect_rel(module_dir: Path, rels: list[str] | None, glob: bool = False) -> list[Path]:
    out: list[Path] = []
    for rel in rels or []:
        if glob:
            for p in module_dir.glob(rel):
                _add(out, p)
        else:
            _add(out, module_dir / rel)
    return out


def collect_targets(
    module_dir: Path,
    stage: dict,
    *,
    type_name: str = "",
    lane: str = "",
) -> list[Path]:
    keep = set(str(x) for x in (stage.get("keep_dirs") or []))
    out: list[Path] = []

    def take(paths: list[Path]) -> None:
        for p in paths:
            if p.name in keep:
                continue
            out.append(p)

    types = stage.get("types") or {}
    if type_name:
        spec = types.get(type_name)
        if spec is None:
            raise ValueError(
                "unknown --type %s for %s; 合法: %s"
                % (type_name, stage["key"], ", ".join(types) or "(none)")
            )
        if spec.get("with_code"):
            return []
        take(_collect_rel(module_dir, spec.get("names")))
        take(_collect_rel(module_dir, spec.get("dirs")))
        take(_collect_rel(module_dir, spec.get("globs"), glob=True))
        return _collapse_covered(out)

    if lane == "server" and stage["key"] == "blueprint":
        take(_collect_rel(module_dir, ["blueprint/server"]))
        return _collapse_covered(out)
    if lane == "client" and stage["key"] == "blueprint":
        spec = (types.get("client") or {})
        take(_collect_rel(module_dir, spec.get("dirs")))
        take(_collect_rel(module_dir, spec.get("globs"), glob=True))
        return _collapse_covered(out)

    take(_collect_rel(module_dir, stage.get("dirs")))
    take(_collect_rel(module_dir, stage.get("names")))
    take(_collect_rel(module_dir, stage.get("globs"), glob=True))
    take(_collect_rel(module_dir, stage.get("telemetry")))
    for target in stage.get("external_targets") or []:
        if target != "proto_baseline_staging":
            raise ValueError("unknown external target: %s" % target)
        if not (module_dir / "change.yaml").is_file() and default_module() != module_dir.name:
            raise ValueError("无法确认模块的系列身份：%s" % module_dir.name)
        common = REPO_ROOT / "scripts" / "common"
        if str(common) not in sys.path:
            sys.path.insert(0, str(common))
        from tool_da_common import proto_baseline_locations
        loc = proto_baseline_locations(module_dir)
        path = loc["staging"]
        if loc["series"] == "unknown" or not _is_relative_to(path.resolve(), (XTEMP / "stable").resolve()):
            raise ValueError("临时协议基线位置或系列身份无效：%s" % path)
        _add(out, path)
    for rel in stage.get("dirs") or []:
        _add(out, module_dir / (Path(rel).name + "-bak"))
    return _collapse_covered(out)


def _collapse_covered(paths: list[Path]) -> list[Path]:
    resolved = [(p, p.resolve()) for p in paths]
    dirs = [r for p, r in resolved if p.is_dir()]
    kept: list[Path] = []
    seen: set[Path] = set()
    for path, res in resolved:
        if res in seen:
            continue
        if any(d != res and _is_relative_to(res, d) for d in dirs):
            continue
        seen.add(res)
        kept.append(path)
    return kept


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


ARCHIVE_LAYOUT = "<module>/<stage>[/<type 或 lane>]/<YYYYMMDD-HHMMSS>/"

ARCHIVE_README = """# playline-bak-temp

只给人工回看和 review/review_svr compare。生成技能禁止当 input / 冻结源读。

## 目录规范（唯一）

`<module>/<stage>[/<type 或 lane>]/<YYYYMMDD-HHMMSS>/`

- `<module>`：game_id，取 `change.yaml.game_info.game_id`
- `<stage>`：stages.yaml 的 key，`brief` / `contract` / `blueprint` / `land-source` / `replay-table` / `accept-build`；整模块备份用 `all`
- `[<type 或 lane>]`：有 `--type` 或 `--lane` 时才多一层
- `<YYYYMMDD-HHMMSS>`：备份时间戳，同一 stage 多次备份平级并列

只存本次删掉的 targets，不存整模块。禁止写回 playline 仓库 / run / 旁挂 `*-bak`。
默认不备份；清理时加 `--backup` 才写这里。

## 旧格式（只读，不再产生）

| 旧名 | 对应 |
| --- | --- |
| `<module>-clean-<stage>-<stamp>` | `<module>/<stage>/<stamp>` |
| `<module>-<stage>-<stamp>` | 同上 |
| `<module>-clean-all-<stamp>` / `<module>-<stamp>` | `<module>/all/<stamp>` |
| `<module>_round_<stamp>` | `<module>/round/<stamp>` |

迁移（默认干跑只打印计划，确认后加 `--apply`）：

```bash
py -3 skills/reset-run/clean-artifact-skill/scripts/tool-del-clean-artifacts.py --migrate-legacy
py -3 skills/reset-run/clean-artifact-skill/scripts/tool-del-clean-artifacts.py --migrate-legacy --apply
```
"""


def profile_archive_root() -> str:
    env = os.environ.get("XFLOW_ARCHIVE_ROOT", "").strip()
    if env:
        return env
    try:
        spce = json.loads((workspace_root() / "req" / "xc_spce_info.json").read_text(encoding="utf-8"))
        profile = str(spce.get("project_profile") or "").strip()
        if not profile:
            return ""
        from pack import profile_yaml_path

        data = _load_yaml(profile_yaml_path(profile))
        return str((data.get("common") or {}).get("archive_root") or data.get("archive_root") or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def resolve_archive_root(cfg: dict, override: str = "") -> Path:
    raw = (override or profile_archive_root() or str((cfg.get("archive") or {}).get("root") or "")).strip()
    if not raw:
        raise ValueError("archive.root 未配置；设置 XFLOW_ARCHIVE_ROOT 或传 --archive-root，禁止备份到当前目录")
    path = Path(raw)
    if not path.is_absolute():
        path = resolve_workspace_path(raw)
    root = path.resolve()
    for banned in (REPO_ROOT.resolve(), workspace_root().resolve()):
        if _is_relative_to(root, banned):
            raise ValueError("禁止备份到当前仓库内: %s" % root)
    return root


def archive_dir(
    cfg: dict,
    module: str,
    stage_key: str,
    type_name: str,
    lane: str,
    stamp: str,
    override: str = "",
) -> Path:
    dest = resolve_archive_root(cfg, override) / module / stage_key
    extra = (type_name or lane or "").strip()
    if extra:
        dest = dest / extra
    return dest / stamp


LEGACY_TAIL_RE = re.compile(
    r"^(?P<module>[A-Za-z0-9_]+?)-(?:clean-)?(?P<stage>\d+-[a-z-]+|all)-(?P<stamp>\d{8}-\d{6})$"
)
LEGACY_BARE_RE = re.compile(r"^(?P<module>[A-Za-z0-9_]+)-(?P<stamp>\d{8}-\d{6})$")
LEGACY_ROUND_RE = re.compile(r"^(?P<module>[A-Za-z0-9_]+)_round_(?P<stamp>\d{8}_\d{6})$")


def stage_keys(cfg: dict) -> set[str]:
    keys = {str(s.get("key")) for s in (cfg.get("stages") or []) if s.get("key")}
    keys.add("all")
    return keys


def ensure_archive_readme(archive_root: Path, dry: bool = False) -> None:
    if dry:
        return
    readme = archive_root / "README.md"
    if readme.is_file():
        return
    readme.parent.mkdir(parents=True, exist_ok=True)
    readme.write_text(ARCHIVE_README, encoding="utf-8")


def legacy_dest(name: str, known_stages: set[str]) -> tuple[str, str] | None:
    """旧目录名 -> (module, stage/stamp 相对路径)；不认识返回 None。"""
    m = LEGACY_TAIL_RE.match(name)
    if m and m.group("stage") in known_stages:
        return m.group("module"), "%s/%s" % (m.group("stage"), m.group("stamp"))
    m = LEGACY_ROUND_RE.match(name)
    if m:
        stamp = m.group("stamp").replace("_", "-")
        return m.group("module"), "round/%s" % stamp
    m = LEGACY_BARE_RE.match(name)
    if m:
        return m.group("module"), "all/%s" % m.group("stamp")
    return None


def migrate_legacy(archive_root: Path, cfg: dict, apply: bool) -> int:
    """把 archive_root 下旧格式目录挪到 `<module>/<stage>/<stamp>/`；默认只打印计划。"""
    known = stage_keys(cfg)
    entries = sorted(p for p in archive_root.iterdir() if p.is_dir())
    plan: list[tuple[Path, Path]] = []
    skipped: list[Path] = []
    for src in entries:
        hit = legacy_dest(src.name, known)
        if hit is None:
            skipped.append(src)
            continue
        plan.append((src, archive_root / hit[0] / hit[1]))

    print("[migrate-legacy] root=%s plan=%d skip=%d apply=%s"
          % (archive_root, len(plan), len(skipped), apply), flush=True)
    for src, dst in plan:
        print("[plan] %s -> %s" % (src.name, dst.relative_to(archive_root).as_posix()), flush=True)
    for src in skipped:
        print("[skip] unknown layout: %s" % src.name, flush=True)

    if not apply:
        return 0

    moved = 0
    for src, dst in plan:
        if dst.exists():
            print("[ERR] destination exists: %s" % dst, flush=True)
            return 2
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        moved += 1
        print("[move] %s -> %s" % (src.name, dst.relative_to(archive_root).as_posix()), flush=True)
    ensure_archive_readme(archive_root)
    print("[migrate-legacy] moved=%d skipped=%d" % (moved, len(skipped)), flush=True)
    return 0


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


def game_log_dir(module_dir: Path) -> Path:
    """与 flow_log 同一位置：run/logs/<game_id>。"""
    common = REPO_ROOT / "scripts" / "common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    import flow_log
    return flow_log._logs_root(module_dir)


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


def _prune_empty_dirs(root: Path, dry: bool) -> None:
    """删完文件后去掉空目录，避免 runtime/phase_gate 这类空壳留下。"""
    if not root.is_dir():
        return
    dirs = [root, *[x for x in root.rglob("*") if x.is_dir()]]
    for d in sorted(dirs, key=lambda x: len(x.parts), reverse=True):
        try:
            next(d.iterdir())
        except StopIteration:
            print("[rmdir] %s" % d, flush=True)
            if not dry:
                d.rmdir()
        except FileNotFoundError:
            continue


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
    new_text = re.sub(r"\n{3,}", "\n\n", PHASE_LINE_RE.sub("", text))
    print("[phase] remove phase field", flush=True)
    if dry:
        return 0
    path.with_suffix(path.suffix + ".bak").write_text(text, encoding="utf-8")
    path.write_text(new_text, encoding="utf-8")
    return 0


def _set_phase(value: str, dry: bool) -> int:
    cmd = [sys.executable, str(CHANGE_PHASE), "--set", value, "--path", str(CHANGE_YAML)]
    print("[phase] " + " ".join(cmd), flush=True)
    if dry:
        return 0
    return subprocess.call(cmd)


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


def _read_change_field(pattern: re.Pattern[str], json_key: str) -> str:
    text = _read_text(CHANGE_YAML)
    m = pattern.search(text)
    if m:
        return m.group(1)
    info = workspace_root() / "req" / "xc_spce_info.json"
    if info.is_file():
        common = REPO_ROOT / "scripts" / "common"
        if str(common) not in sys.path:
            sys.path.insert(0, str(common))
        from game_identity import load_spce_file
        data = load_spce_file(info)
        game = data.get("game_info") if isinstance(data, dict) else {}
        server = data.get("server") if isinstance(data, dict) else {}
        return str((game or {}).get(json_key) or (server or {}).get(json_key) or "").strip()
    return ""


def _read_logic_series() -> str:
    return _read_change_field(
        re.compile(r"(?m)^\s*logic_series:\s*['\"]?([A-Za-z0-9_][\w-]*)"),
        "logic_series",
    )


def _read_logic_game() -> str:
    return _read_change_field(LOGIC_GAME_RE, "logic_game")


def _family_scaffold_yaml(yaml_path: Path) -> Path:
    """配置的 scaffold.yaml 不存在时，按项目 profile 查家族目录。"""
    if yaml_path.is_file():
        return yaml_path
    try:
        import sys as _sys

        common = _find_repo_root() / "scripts" / "common"
        if str(common) not in _sys.path:
            _sys.path.insert(0, str(common))
        from profile_yaml import project_profile  # type: ignore

        family = project_profile(_find_repo_root())
    except Exception:
        family = ""
    if not family:
        return yaml_path
    try:
        from pack import stage_yaml_path  # type: ignore

        packed = stage_yaml_path(yaml_path.parent.parent.parent, yaml_path.name, family)
        if packed.is_file():
            return packed
    except Exception:
        pass
    return yaml_path


def resolve_client_scaffold_dirs(cfg: dict, module_dir: Path) -> list[Path]:
    spec = cfg.get("scaffold_client") if isinstance(cfg.get("scaffold_client"), dict) else {}
    yaml_rel = str(spec.get("yaml") or "").strip()
    if not yaml_rel:
        return []
    yaml_path = _family_scaffold_yaml(_resolve_repo_path(yaml_rel))
    if not yaml_path.is_file():
        return []
    try:
        data = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return []
    root = str((data.get("scaffold_client") or {}).get("code_root") or "").strip()
    if not root:
        return []
    code_root = _resolve_repo_path(root)
    out: list[Path] = []
    for rel in spec.get("dirs_rel") or []:
        rel = str(rel).replace("<module>", module_dir.name)
        out.append(code_root / rel)
    return out


def resolve_series_dir(cfg: dict, series_dir_arg: str, module_dir: Path) -> Path | None:
    if series_dir_arg:
        return _resolve_repo_path(series_dir_arg)
    real_module = default_module()
    if not real_module or module_dir.name != real_module:
        return None
    series = _read_logic_series()
    if not series:
        return None
    common = REPO_ROOT / "scripts/common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from profile_yaml import profile_data, layout_path
    data = profile_data(REPO_ROOT)
    code_root = str(data.get("code_root") or "").strip()
    if not code_root:
        return None
    root = _resolve_repo_path(code_root).resolve()
    target = layout_path(root, "series_dir", series=series)
    if target is None or target.resolve() == root or root not in target.resolve().parents:
        return None
    return target


def _load_sibling_module(filename: str):
    path = HERE / filename
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location(
        "del_" + path.stem.replace("-", "_"), path
    )
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def code_ownership_doc(module_dir: Path) -> dict | None:
    """清理与写码用同一份归属。优先概要第一步写定的文件，缺文件才调用同一套 build。"""
    if default_module() != module_dir.name:
        return None
    frozen = module_dir / "contract" / "runtime" / "code_ownership.yaml"
    if frozen.is_file():
        doc = yaml.safe_load(frozen.read_text(encoding="utf-8")) or {}
        if isinstance(doc, dict) and doc.get("series_state") in ("new", "existing"):
            return doc
    path = REPO_ROOT / "scripts" / "common" / "tool-common-code-ownership.py"
    spec = importlib.util.spec_from_file_location("code_ownership", path)
    if spec is None or spec.loader is None:
        print("[WARN] code ownership tool missing; keep series", flush=True)
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    try:
        doc = mod.build(REPO_ROOT, module_dir)
    except SystemExit as exc:
        print("[WARN] code ownership: %s" % exc, flush=True)
        return None
    if not isinstance(doc, dict) or doc.get("series_state") not in ("new", "existing"):
        return None
    return doc


def _writable_paths(doc: dict) -> list[Path]:
    src = Path(str(doc.get("src_dir") or ""))
    if not src.is_dir():
        print("[WARN] code_ownership src_dir missing; skip series ownership", flush=True)
        return []
    src = src.resolve()
    readonly = [(src / str(rel)).resolve() for rel in (doc.get("readonly") or []) if str(rel).strip()]
    out: list[Path] = []
    for rel in doc.get("writable") or []:
        rel = str(rel).strip()
        if not rel:
            continue
        path = (src / rel).resolve()
        if not _is_relative_to(path, src):
            print("[WARN] skip ownership path outside src: %s" % rel, flush=True)
            continue
        if any(path == guard or _is_relative_to(path, guard) for guard in readonly):
            print("[WARN] skip writable path inside readonly: %s" % rel, flush=True)
            continue
        out.append(path)
    return out


def extend_game_targets(module_dir: Path, targets: list[Path]) -> list[Path]:
    """new：可写的本局和 common 都删，系列目录里只剩这些时连目录一起删。existing：不加系列代码。"""
    doc = code_ownership_doc(module_dir)
    if not doc:
        return targets
    state = str(doc.get("series_state") or "")
    if state == "existing":
        print("[own] series_state=existing keep readonly series", flush=True)
        return targets
    if state != "new":
        return targets
    writable = _writable_paths(doc)
    if not writable:
        return targets
    print("[own] series_state=new include writable series code", flush=True)
    merged = list(targets)
    for path in writable:
        if path.exists():
            merged.append(path)
    parents = []
    for path in writable:
        if path.parent not in parents:
            parents.append(path.parent)
    if len(parents) == 1:
        series = parents[0]
        src = Path(str(doc.get("src_dir") or "")).resolve()
        children = list(series.iterdir()) if series.is_dir() else []
        covered = bool(children) and all(
            any(child.resolve() == item or _is_relative_to(child.resolve(), item) for item in writable)
            for child in children
        )
        if covered and series != src and _is_relative_to(series, src):
            merged = [item for item in merged if not _is_relative_to(item.resolve(), series.resolve())]
            merged.append(series)
    out: list[Path] = []
    seen: set[str] = set()
    for path in merged:
        key = str(path.resolve()) if path.exists() else str(path)
        if key not in seen:
            seen.add(key)
            out.append(path)
    return out


def resolve_game_code_targets(cfg: dict, module_dir: Path) -> list[Path]:
    """本局代码加模拟器产物；系列公共层是否删除跟 code_ownership 的 writable/readonly。"""
    real_module = default_module()
    if not real_module or module_dir.name != real_module:
        return []
    series = _read_logic_series()
    game = _read_logic_game()
    if not series or not game:
        return []
    common = REPO_ROOT / "scripts/common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from profile_yaml import profile_data
    code_root = str(profile_data(REPO_ROOT).get("code_root") or "").strip()
    if not code_root:
        return []
    mod = _load_sibling_module("tool-del-clean-game-code.py")
    if mod is None:
        print("[WARN] game-code helper missing; skip game code clean", flush=True)
        return []
    root = _resolve_repo_path(code_root)
    try:
        targets = mod.collect(REPO_ROOT, root, series, game, False)
    except ValueError as exc:
        raise SystemExit("[ERR] %s" % exc) from exc
    return [p for p in extend_game_targets(module_dir, targets) if p.exists()]


class _ScaffoldRules:
    """适配 tpl 脚本的 (code_root, rename, ctx) 口径，供本脚本按 (series, game) 调用。"""

    def __init__(self, mod, code_root: Path, rename: dict) -> None:
        self._mod = mod
        self._code_root = code_root
        self._rename = rename

    def _ctx(self, series: str, game: str, game_server: str = "", game_dir: str = "") -> dict:
        layout_path = None
        try:
            common = _find_repo_root() / "scripts" / "common"
            if str(common) not in sys.path:
                sys.path.insert(0, str(common))
            from profile_yaml import layout_path as _lp  # type: ignore

            layout_path = _lp
        except Exception:  # noqa: BLE001
            layout_path = None
        if layout_path is not None:
            game_path = layout_path(self._code_root, "game_dir", series=series, game=game)
            if game_path is not None:
                game_server = game_server or game_path.name
                game_dir = game_dir or game_path.parent.name
        game_server = game_server or ("%s_server" % game)
        game_dir = game_dir or ("game_%s" % series)
        return self._mod._rename_ctx(series, game, game_server, game_dir)

    def _replacements(self, series: str, game: str, game_server: str = "", game_dir: str = ""):
        return self._mod._replacements(
            self._code_root, self._rename, self._ctx(series, game, game_server, game_dir)
        )

    def _path_renames(self, series: str, game: str, game_server: str = "", game_dir: str = ""):
        return self._mod._path_renames(
            self._code_root, self._rename, self._ctx(series, game, game_server, game_dir)
        )

    def _filename_prefix_renames(
        self, series: str, game: str, game_server: str = "", game_dir: str = ""
    ):
        return self._mod._filename_prefix_renames(
            self._code_root, self._rename, self._ctx(series, game, game_server, game_dir)
        )


def _load_scaffold_rules(cfg: dict):
    spec = cfg.get("scaffold_code") if isinstance(cfg.get("scaffold_code"), dict) else {}
    rel = str(spec.get("rules") or "").strip()
    if not rel:
        return None
    path = _resolve_repo_path(rel)
    if not path.is_file():
        return None
    yaml_rel = str(spec.get("yaml") or "").strip()
    bundle = _family_scaffold_yaml(_resolve_repo_path(yaml_rel)) if yaml_rel else None
    if bundle is None or not bundle.is_file():
        return None
    data = _load_yaml(bundle)
    scaffold = (data.get("scaffold") or {}) if isinstance(data, dict) else {}
    common = REPO_ROOT / "scripts/common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from profile_yaml import profile_data
    code_root = str(profile_data(REPO_ROOT).get("code_root") or "").strip()
    if not code_root:
        return None
    mod_spec = importlib.util.spec_from_file_location("scaffold_overlay_rules", path)
    if mod_spec is None or mod_spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(mod_spec)
    mod_spec.loader.exec_module(mod)
    return _ScaffoldRules(mod, _resolve_repo_path(code_root), scaffold.get("rename") or {})


def resolve_template_dir(cfg: dict, series_dir: Path) -> Path | None:
    common = REPO_ROOT / "scripts/common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from profile_yaml import profile_data, reference_root
    data = profile_data(REPO_ROOT)
    code_root = str(data.get("code_root") or "").strip()
    if not code_root:
        return None
    root = _resolve_repo_path(code_root)
    try:
        series_dir.resolve().relative_to(root.resolve())
    except ValueError:
        return None
    templ, declared = reference_root(root)
    return templ if declared else None


def infer_series_game(series_dir: Path) -> tuple[str, str]:
    return _read_logic_series(), _read_logic_game()


def _keep_overlay(path: Path, patterns: list[str]) -> bool:
    name = path.name
    return any(fnmatch.fnmatch(name, pat) for pat in patterns)


def _map_scaffold_rel(rel: Path, path_renames: dict[str, str], prefix_renames: list[tuple[str, str]]) -> Path:
    parts = [path_renames.get(p, p) for p in rel.parts]
    if parts:
        name = parts[-1]
        for old, new in prefix_renames:
            if name.startswith(old):
                parts[-1] = new + name[len(old) :]
                break
    return Path(*parts) if parts else rel


def series_is_scaffold(
    series_dir: Path,
    template_dir: Path | None,
    rules,
    series: str,
    game: str,
) -> bool:
    """只把与 game_simple 零差异（忽略 proto / pb）的系列当脚手架。"""
    if template_dir is None or rules is None:
        return False
    reps = list(rules._replacements(series, game))
    path_renames = dict(rules._path_renames(series, game))
    prefix_renames = list(rules._filename_prefix_renames(series, game))

    def cook(text: str) -> str:
        for old, new in reps:
            text = text.replace(old, new)
        return text

    expected: set[Path] = set()
    for src in template_dir.rglob("*"):
        if not src.is_file():
            continue
        dest = series_dir / _map_scaffold_rel(
            src.relative_to(template_dir), path_renames, prefix_renames
        )
        expected.add(dest.resolve())
        if dest.suffix == ".proto" or _keep_overlay(dest, ["*.pb.h", "*.pb.cc"]):
            continue
        if not dest.is_file():
            return False
        try:
            want = cook(src.read_text(encoding="utf-8"))
            got = dest.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            if src.read_bytes() != dest.read_bytes():
                return False
        else:
            if want != got:
                return False

    for path in series_dir.rglob("*"):
        if not path.is_file() or path.resolve() in expected:
            continue
        if path.suffix == ".proto" or _keep_overlay(path, ["*.pb.h", "*.pb.cc"]):
            continue
        return False
    return True


def _scaffold_identity(series_dir: Path, series: str, game: str) -> tuple[str, str]:
    try:
        common = REPO_ROOT / "scripts" / "common"
        if str(common) not in sys.path:
            sys.path.insert(0, str(common))
        from profile_yaml import layout_path  # noqa: E402

        game_path = layout_path(series_dir.parents[1], "game_dir", series=series, game=game)
        if game_path is not None:
            return game_path.name, game_path.parent.name
    except Exception:  # noqa: BLE001
        pass
    return "%s_server" % game, "game_%s" % series


def strip_code_overlay(
    series_dir: Path,
    template_dir: Path,
    series: str,
    game: str,
    rules,
    keep_patterns: list[str],
    dry: bool,
    identity: tuple[str, str] | None = None,
) -> int:
    """按脚手架还原实现，删写码多出来的文件；proto/pb 不动。返回删除文件数。"""
    game_server, game_dir = identity or _scaffold_identity(series_dir, series, game)
    reps = list(rules._replacements(series, game, game_server, game_dir))
    path_renames = dict(rules._path_renames(series, game, game_server))
    prefix_renames = list(rules._filename_prefix_renames(series, game, game_server))

    def cook(text: str) -> str:
        for old, new in reps:
            text = text.replace(old, new)
        return text

    scaffold_files: set[Path] = set()
    restored = 0
    for src in template_dir.rglob("*"):
        if not src.is_file():
            continue
        dest = series_dir / _map_scaffold_rel(src.relative_to(template_dir), path_renames, prefix_renames)
        scaffold_files.add(dest.resolve())
        if _keep_overlay(dest, keep_patterns):
            print("[keep-proto] %s" % dest, flush=True)
            continue
        print("[restore] %s" % dest, flush=True)
        restored += 1
        if dry:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        raw = src.read_bytes()
        try:
            dest.write_text(cook(raw.decode("utf-8")), encoding="utf-8", newline="\n")
        except UnicodeDecodeError:
            dest.write_bytes(raw)

    deleted = 0
    for path in list(series_dir.rglob("*")):
        if not path.is_file():
            continue
        if _keep_overlay(path, keep_patterns):
            continue
        if path.resolve() in scaffold_files:
            continue
        rel = path.relative_to(series_dir)
        if rel.parts and rel.parts[0].endswith("_server") and rel.parts[0] != (game + "_server"):
            print("[keep-sibling] %s" % path, flush=True)
            continue
        print("[del-4code] %s" % path, flush=True)
        deleted += 1
        if not dry:
            path.unlink()

    if not dry:
        for d in sorted((x for x in series_dir.rglob("*") if x.is_dir()), key=lambda x: len(x.parts), reverse=True):
            try:
                next(d.iterdir())
            except StopIteration:
                d.rmdir()
                print("[rmdir] %s" % d, flush=True)

    print("[overlay] restored=%d deleted=%d" % (restored, deleted), flush=True)
    return deleted


def _want_scaffold(stage: dict, type_name: str) -> bool:
    if type_name == "scaffold":
        return True
    if type_name:
        return False
    return stage.get("key") == "contract"


def _default_active_games(profile: str | None) -> Path | None:
    try:
        import yaml  # type: ignore
    except ImportError:
        return None
    common = REPO_ROOT / "scripts" / "common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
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


def clean_all(module_dir: Path, cfg: dict, args, keep_global: set[str]) -> int:
    """--all：清空模块 run 全部产物；默认同时清空整个系列代码（含所有变种玩法）。

    - 单玩法清理走 tool-del-clean-game-code.py，只删对应游戏目录。
    - --keep-code 可只清 run、不动代码。
    """
    clean_code = not args.keep_code
    change = _load_yaml(CHANGE_YAML) if CHANGE_YAML.is_file() else {}
    if change.get("delta_of") and clean_code:
        print("[ERR] 变种模块禁止 --all 删除系列；请使用 --keep-code", flush=True)
        return 2
    series = _read_logic_series()
    series_dir = resolve_series_dir(cfg, args.series_dir, module_dir)
    if clean_code and series_dir is None:
        print("[ERR] 无法从 profile 解析系列目录；指定 --series-dir 或 --keep-code", flush=True)
        return 2
    dry = args.dry_run
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    archive = None
    if args.backup:
        try:
            archive = archive_dir(cfg, module_dir.name, "all", "", "", stamp, args.archive_root)
        except ValueError as exc:
            print("[ERR] %s" % exc, flush=True)
            return 2

    targets = [p for p in module_dir.iterdir() if p.name not in keep_global]
    logs = game_log_dir(module_dir)
    stable = XTEMP / "stable" / series / module_dir.name if series else None
    print("[clean-all] module=%s targets=%d series=%s code=%s dry=%s"
          % (module_dir, len(targets), series_dir, clean_code, dry), flush=True)

    if args.backup:
        for path in targets:
            backup_tree(path, archive / "run" / path.name, dry)
        if stable and stable.is_dir():
            backup_tree(stable, archive / "stable" / stable.name, dry)
        if series_dir and series_dir.is_dir() and clean_code:
            backup_tree(series_dir, archive / "series" / series_dir.name, dry)
        if logs.is_dir():
            backup_tree(logs, archive / "logs" / module_dir.name, dry)
        ensure_archive_readme(archive.parents[2], dry)

    if args.backup_only:
        if archive is None:
            print("[ERR] --backup-only 没有可备份的目标", flush=True)
            return 2
        print("[backup-only] archive=%s" % archive, flush=True)
        return 0

    for path in targets:
        print("[del] %s" % path, flush=True)
        if not dry:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
    if stable and stable.is_dir():
        print("[del] %s" % stable, flush=True)
        if not dry:
            shutil.rmtree(stable)
    if series_dir and series_dir.is_dir() and clean_code:
        print("[del] series %s (all variants)" % series_dir, flush=True)
        if not dry:
            shutil.rmtree(series_dir)
    if logs.exists():
        _rm(logs, dry)
    if not args.no_reset_phase:
        _clear_phase_line(CHANGE_YAML, dry)
    print("[clean-all] done", flush=True)
    return 0



def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Clean SDD stage artifacts from stages.yaml")
    ap.add_argument("--from", dest="from_stage", default="")
    ap.add_argument("--module", default="")
    ap.add_argument("--module-dir", default="")
    ap.add_argument("--type", dest="type_name", default="", help="子步：logic / proto / delta …")
    ap.add_argument("--lane", default="", help="write-blueprint: server|client")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--backup", action="store_true", help="写入仓库外 archive.root；默认不备份")
    ap.add_argument("--archive-root", default="", help="覆盖 archive.root；必须是仓库外绝对路径")
    ap.add_argument("--no-backup", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--no-reset-phase", action="store_true")
    ap.add_argument("--all", action="store_true", help="清空模块全部阶段产物；默认连系列代码一起清")
    ap.add_argument("--keep-code", action="store_true", help="--all 时保留系列代码")
    ap.add_argument("--with-code", action="store_true", help="仅 --from 2 / --type scaffold：连系列骨架一起清")
    ap.add_argument("--keep-game-code", action="store_true", help="仅 --from 2 / --type scaffold：保留本局代码（默认按配置清）")
    ap.add_argument("--with-client", action="store_true", help="仅 --from 2 / --type scaffold：连客户端骨架一起清（默认不清）")
    ap.add_argument("--series-dir", default="")
    ap.add_argument("--game-id", default="")
    ap.add_argument("--active-games", default="")
    ap.add_argument("--profile", default="")
    ap.add_argument("--migrate-legacy", action="store_true",
                    help="把 archive_root 下旧格式备份目录归一到 <module>/<stage>/<stamp>/")
    ap.add_argument("--apply", action="store_true", help="配合 --migrate-legacy 真正搬目录；缺省只干跑")
    ap.add_argument("--backup-only", action="store_true",
                    help="只备份不删除；隐含 --backup，需指定阶段或 --all")
    args = ap.parse_args(argv)
    if args.backup_only:
        args.backup = True

    cfg = _load_yaml(STAGES_YAML)
    keep_global = set(str(x) for x in (cfg.get("keep_dirs") or ["_meta", "ref_compare"]))

    if args.migrate_legacy:
        try:
            root = resolve_archive_root(cfg, args.archive_root)
        except ValueError as exc:
            print("[ERR] %s" % exc, flush=True)
            return 2
        if not root.is_dir():
            print("[ERR] archive_root missing: %s" % root, flush=True)
            return 2
        return migrate_legacy(root, cfg, args.apply)

    if args.all:
        stage = {"key": "all", "reset_phase": None, "strip_overlay": False}
    else:
        try:
            stage = resolve_stage(cfg, args.from_stage)
        except ValueError as exc:
            print("[ERR] %s" % exc, flush=True)
            keys = ", ".join(s["key"] for s in (cfg.get("stages") or []))
            print("valid --from: " + keys, flush=True)
            return 2

    type_name = (args.type_name or "").strip()
    lane = (args.lane or "").strip().lower()
    if lane and lane not in ("server", "client"):
        print("[ERR] --lane 只接受 server|client", flush=True)
        return 2
    if lane and stage["key"] != "blueprint":
        print("[WARN] --lane 仅 write-blueprint 有效，已忽略", flush=True)
        lane = ""

    if args.module_dir:
        module_dir = _resolve_repo_path(args.module_dir)
    else:
        module = args.module.strip() or default_module()
        if not module:
            print("[ERR] need --module / --module-dir or change.yaml id", flush=True)
            return 2
        module_dir = XTEMP / module

    module_resolved = module_dir.resolve()
    run_resolved = XTEMP.resolve()
    if module_resolved == run_resolved or module_resolved.parent != run_resolved:
        print("[ERR] module-dir 必须是 run 下的单个模块目录", flush=True)
        return 2

    if args.all:
        return clean_all(module_dir, cfg, args, keep_global)

    if not module_dir.is_dir():
        print("[ERR] module-dir missing: %s" % module_dir, flush=True)
        return 2

    try:
        targets = collect_targets(module_dir, stage, type_name=type_name, lane=lane)
    except ValueError as exc:
        print("[ERR] %s" % exc, flush=True)
        return 2

    want_scaffold = _want_scaffold(stage, type_name)
    client_dirs = (
        [p for p in resolve_client_scaffold_dirs(cfg, module_dir) if p.exists()]
        if (want_scaffold and args.with_client) else []
    )
    series_dir = resolve_series_dir(cfg, args.series_dir, module_dir) if want_scaffold else None
    if want_scaffold and stage.get("clean_game_code") and default_module() == module_dir.name and series_dir is None:
        print("[ERR] 无法从 profile 解析系列目录", flush=True)
        return 2
    need_code = bool(want_scaffold and (args.series_dir or series_dir))
    keep_series = False
    if want_scaffold and series_dir and not args.with_code and not args.series_dir:
        keep_series = True
    if want_scaffold and args.keep_game_code and not args.with_code and not args.series_dir:
        keep_series = True
    want_strip = bool(stage.get("strip_overlay")) and not type_name
    strip_series = resolve_series_dir(cfg, args.series_dir, module_dir) if want_strip else None
    if want_strip and default_module() == module_dir.name and strip_series is None:
        print("[ERR] 无法从 profile 解析写码清理目录", flush=True)
        return 2
    if args.with_code and not want_scaffold:
        print(
            "[WARN] --with-code 只清 contract 骨架；%s 不整棵删 src/game_*"
            % stage["key"],
            flush=True,
        )

    print(
        "[clean] from=%s type=%s lane=%s reset_phase=%s module=%s dry=%s"
        % (
            stage["key"],
            type_name or "(all)",
            lane or "(both)",
            "(skip)" if type_name or args.no_reset_phase else (stage.get("reset_phase") or "(clear)"),
            module_dir,
            args.dry_run,
        ),
        flush=True,
    )

    archive = None
    n_client = 0

    strip_plan = None
    if want_strip and strip_series and strip_series.is_dir():
        templ = resolve_template_dir(cfg, strip_series)
        if templ is None:
            print("[ERR] 缺 profile.reference_root，无法还原写码骨架", flush=True)
            return 2
        else:
            series_name, game_name = infer_series_game(strip_series)
            if not series_name or not game_name:
                print("[ERR] 缺少当前系列或游戏身份，无法还原骨架", flush=True)
                return 2
            target_game = game_name
            rules = _load_scaffold_rules(cfg)
            if rules is None:
                print("[ERR] scaffold rules missing", flush=True)
                return 2
            keep_patterns = [
                str(x) for x in (stage.get("keep_overlay") or ["*.proto", "*.pb.h", "*.pb.cc"])
            ]
            scope, scope_templ = strip_series, templ
            if not args.series_dir and not series_is_scaffold(
                strip_series, templ, rules, series_name, game_name
            ):
                common = REPO_ROOT / "scripts/common"
                if str(common) not in sys.path:
                    sys.path.insert(0, str(common))
                from profile_yaml import profile_data, layout_path
                raw_root = str(profile_data(REPO_ROOT).get("code_root") or "")
                game_root = layout_path(_resolve_repo_path(raw_root), "game_dir", series=series_name, game=target_game) if raw_root else None
                game_templ = templ / "simple_server"
                if game_root is not None and game_root.is_dir() and game_templ.is_dir():
                    scope, scope_templ = game_root, game_templ
                    print(
                        "[keep] series common kept; strip game dir only: %s" % game_root,
                        flush=True,
                    )
                else:
                    print(
                        "[skip] land-source overlay: game dir missing %s" % game_root,
                        flush=True,
                    )
                    scope = None
            if scope is not None:
                strip_plan = {
                    "scope": scope,
                    "templ": scope_templ,
                    "series": series_name,
                    "game": target_game,
                    "rules": rules,
                    "keep": keep_patterns,
                }
    will_strip = strip_plan is not None
    game_code_targets: list[Path] = []
    if (
        want_scaffold
        and stage.get("clean_game_code")
        and not args.keep_game_code
        and not args.with_code
    ):
        game_code_targets = resolve_game_code_targets(cfg, module_dir)
    drop_logs = not type_name and stage["key"] == "brief"
    logs = game_log_dir(module_dir) if drop_logs else None
    legacy_logs = module_dir / "runtime" / "logs" if drop_logs else None
    if args.backup and (
        targets or (need_code and series_dir) or will_strip or client_dirs or game_code_targets
        or (logs and logs.is_dir()) or (legacy_logs and legacy_logs.is_dir())
    ):
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        try:
            archive_root = resolve_archive_root(cfg, args.archive_root)
            archive = archive_dir(
                cfg, module_dir.name, stage["key"], type_name, lane, stamp, args.archive_root
            )
        except ValueError as exc:
            print("[ERR] %s" % exc, flush=True)
            return 2
        n = 0
        for path in targets:
            if path.name in keep_global:
                continue
            try:
                rel = path.relative_to(module_dir)
            except ValueError:
                rel = Path("stable") / path.relative_to(XTEMP / "stable")
            n += backup_tree(path, archive / rel, args.dry_run)
        n_series = 0
        if want_scaffold:
            for p in client_dirs:
                n_client += backup_tree(p, archive / "client" / p.parent.name / p.name,
                                        args.dry_run)
        if want_scaffold and series_dir and not keep_series:
            n_series = backup_tree(series_dir, archive / "series" / series_dir.name, args.dry_run)
        elif will_strip:
            scope = strip_plan["scope"]
            n_series = backup_tree(scope, archive / scope.name, args.dry_run)
            series_dir = scope
        n_game_code = 0
        for p in game_code_targets:
            try:
                rel = p.relative_to(REPO_ROOT)
            except ValueError:
                rel = Path("_ext") / p.name
            n_game_code += backup_tree(p, archive / "game_code" / rel, args.dry_run)
        if logs and logs.is_dir():
            n += backup_tree(logs, archive / "logs" / module_dir.name, args.dry_run)
        if legacy_logs and legacy_logs.is_dir():
            n += backup_tree(legacy_logs, archive / "legacy-logs", args.dry_run)
        if not args.dry_run:
            archive.mkdir(parents=True, exist_ok=True)
            ensure_archive_readme(archive_root)
            (archive / "MANIFEST.md").write_text(
                "\n".join(
                    [
                        "# Archive MANIFEST",
                        "",
                        "| 项 | 值 |",
                        "| --- | --- |",
                        "| time | %s |" % stamp,
                        "| from | %s |" % stage["key"],
                        "| type | %s |" % (type_name or "(all)"),
                        "| lane | %s |" % (lane or "(both)"),
                        "| module | %s |" % module_dir.name,
                        "| files | %d |" % n,
                        "| series | %s |" % (series_dir or "(none)"),
                        "| series_files | %d |" % n_series,
                        "| game_code_files | %d |" % n_game_code,
                        "| client_files | %d |" % n_client,
                        "",
                    ]
                ),
                encoding="utf-8",
            )

    if args.backup_only:
        if archive is None:
            print("[ERR] --backup-only 没有可备份的目标", flush=True)
            return 2
        print("[backup-only] archive=%s files=%d" % (archive, n), flush=True)
        return 0

    removed = 0
    for path in targets:
        if path.name in keep_global:
            print("[keep] %s/" % path.name, flush=True)
            continue
        _rm(path, args.dry_run)
        removed += 1
    if logs and logs.exists():
        _rm(logs, args.dry_run)
        removed += 1
    if drop_logs:
        logs_parent = XTEMP / "logs"
        if not args.dry_run and logs_parent.is_dir() and not any(logs_parent.iterdir()):
            logs_parent.rmdir()
    if legacy_logs and legacy_logs.exists():
        _rm(legacy_logs, args.dry_run)
        removed += 1
    if drop_logs:
        governance = XTEMP / "governance"
        if governance.exists():
            _rm(governance, args.dry_run)
            removed += 1
    if not type_name:
        _prune_empty_dirs(module_dir / "runtime", args.dry_run)
        if drop_logs:
            _prune_empty_dirs(module_dir, args.dry_run)

    if strip_plan is not None:
        removed += strip_code_overlay(
            strip_plan["scope"],
            strip_plan["templ"],
            strip_plan["series"],
            strip_plan["game"],
            strip_plan["rules"],
            strip_plan["keep"],
            args.dry_run,
            identity=_scaffold_identity(strip_series, strip_plan["series"], strip_plan["game"]),
        )

    if want_scaffold:
        dropping_series = bool(series_dir) and any(
            series_dir.resolve() == path.resolve() for path in game_code_targets
        )
        if series_dir and series_dir.is_dir() and not keep_series:
            _rm(series_dir, args.dry_run)
            removed += 1
        elif keep_series and dropping_series:
            print("[own] series_state=new drop writable series: %s" % series_dir, flush=True)
        elif keep_series and series_dir:
            print("[keep] series kept: %s" % series_dir, flush=True)
        elif not series_dir:
            print("[skip] series dir unresolved (need real module or --series-dir)", flush=True)
        for p in client_dirs:
            _rm(p, args.dry_run)
            removed += 1
        game_id = args.game_id.strip() or default_module()
        if game_id and (args.series_dir or (default_module() and module_dir.name == default_module())):
            ag = _resolve_repo_path(args.active_games) if args.active_games else None
            if ag is None:
                ag = _default_active_games(args.profile or None)
            if ag:
                _remove_game_id(ag, str(game_id), args.dry_run)
            else:
                print("[WARN] active_games.json not found", flush=True)

    if game_code_targets:
        print("[clean] game code (%d targets)" % len(game_code_targets), flush=True)
        for p in game_code_targets:
            _rm(p, args.dry_run)
            removed += 1

    reset_phase = not args.no_reset_phase and not type_name and not lane
    if reset_phase:
        rp = stage.get("reset_phase")
        if rp:
            rc = _set_phase(str(rp), args.dry_run)
            if rc != 0:
                return rc
        else:
            rc = _clear_phase_line(CHANGE_YAML, args.dry_run)
            if rc != 0:
                return rc

    print("[OK] from=%s removed=%d archive=%s" % (stage["key"], removed, archive or "(no-backup)"), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
