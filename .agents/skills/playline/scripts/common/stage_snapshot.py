# -*- coding: utf-8 -*-

# @xc.asset id: stage-snapshot
# @layer: tool
# @stage: -
# @profile: -
# @purpose: 生成阶段输入/关键产物的文件集合与内容哈希快照
# @owners: tools/common

"""阶段快照：文件路径 + 内容哈希 + 文件集合。"""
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

import hashlib
import json
import sys
from pathlib import Path

import yaml

_COMMON = Path(__file__).resolve().parent
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from profile_yaml import layout_path  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def client_start_record(module_dir: Path, stage: str) -> dict:
    """取本端或双端中最新的开始记录。"""
    runs = module_dir / "runtime/stage_runs"
    records = []
    for suffix, lane in ((".client", "client"), ("", "both")):
        try:
            record = json.loads((runs / (stage + suffix + ".start.json")).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if record.get("lane") == lane and record.get("run_id"):
            records.append(record)
    return max(records, key=lambda record: float(record.get("started_at") or 0), default={})

STAGE_INPUTS = {
    "brief": [
        "brief/source_manifest.json",
        "brief/stages",
    ],
    "contract": [
        "brief/source_manifest.json",
        "brief/stages",
        "contract/runtime/baseline_manifest.yaml",
        "contract/runtime/routes.yaml",
        "contract/runtime/truth_index.yaml",
        "contract/hld_*.md",
        "contract/protocol/*.proto",
    ],
    "blueprint": [
        "brief/source_manifest.json",
        "brief/stages",
        "contract/runtime/baseline_manifest.yaml",
        "blueprint/runtime/code_ownership.yaml",
        "contract/hld_*.md",
        "blueprint/server/dd_*.md",
        "blueprint/server/units.yaml",
        "blueprint/runtime/bindings.yaml",
    ],
    "land-source": [
        "blueprint/server/dd_*.md",
        "blueprint/server/units.yaml",
        "blueprint/runtime/bindings.yaml",
        "contract/hld_flow.md",
        "contract/hld_proto.md",
        "contract/protocol/*.proto",
        "land-source/runtime/analysis/units.yaml",
    ],
    "replay-table": [
        "land-source/runtime/compile_evidence.md",
        "blueprint/runtime/test/7-check/status.json",
        "replay-table/1-so/*debug-Logic*.so",
    ],
    "accept-build": [
        "land-source/reports/coverage_report.md",
        "land-source/runtime/compile_evidence.md",
        "blueprint/runtime/client_change_set.yaml",
        "accept-build/runtime/verify_plan.json",
    ],
}

STAGE_ARTIFACTS = {
    "brief": [
        "brief/stages",
        "brief/source_manifest.json",
    ],
    "contract": [
        "contract/runtime/baseline_manifest.yaml",
        "contract/runtime/routes.yaml",
        "contract/runtime/truth_index.yaml",
        "contract/hld_*.md",
        "contract/protocol",
    ],
    "blueprint": [
        "blueprint/server",
        "blueprint/runtime/bindings.yaml",
        "blueprint/test",
        "blueprint/runtime/test",
    ],
    "land-source": [
        "land-source/ir",
        "land-source/runtime/analyze_phase1.md",
        "land-source/runtime/analysis_findings.json",
    ],
    "replay-table": [
        "replay-table",
        "replay-table/runtime",
        "replay-table/5-run/report.md",
    ],
    "accept-build": [
        "runtime/gates/server",
        "accept-build/runtime",
        "report_meta.json",
        "test_verify_report.md",
        "verify-repair-record.md",
    ],
}

CLIENT_INPUTS = {
    "blueprint": [
        "brief/feature_index.json",
        "brief/stages/*.md",
        "contract/runtime/truth_index.yaml",
        "contract/hld_*.md",
        "contract/protocol/*.proto",
    ],
    "land-source": [
        "blueprint/client/M-client-*.md",
        "blueprint/client/cmd/*.md",
        "blueprint/client/stages/*.md",
        "blueprint/runtime/client_change_set.yaml",
        "blueprint/runtime/client_scope.yaml",
        "blueprint/runtime/client_runtime_acceptance.yaml",
        "contract/runtime/truth_index.yaml",
        "contract/hld_*.md",
        "contract/protocol/*.proto",
    ],
}

CLIENT_ARTIFACTS = {
    "blueprint": [
        "blueprint/client",
    ],
    "land-source": [
        "blueprint/client",
    ],
    "accept-build": [
        "runtime/gates/client",
        "runtime/gates/localdev",
        "accept-build/runtime",
        "report_meta.json",
        "test_verify_report.md",
        "verify-repair-record.md",
    ],
}


def _read_yaml(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
    except (OSError, ValueError):
        return {}


def _module_change(module_dir: Path) -> dict:
    change = _read_yaml(module_dir / "change.yaml")
    if change:
        return change
    return _read_yaml(workspace_root() / "run" / "change.yaml")


def _client_res_id(module_dir: Path) -> str:
    change = _module_change(module_dir)
    return str((change.get("game_info") or {}).get("client_res_id") or "").strip()


def _client_code_root(module_dir: Path) -> Path | None:
    change = _module_change(module_dir)
    info = change.get("project_info") or {}
    raw = str(info.get("client_code_root") or "").strip()
    if not raw:
        profile = str(change.get("project_profile") or "").strip()
        if profile:
            try:
                from profile_yaml import profile_data
                raw = str((profile_data(ROOT) or {}).get("client_code_root") or "").strip()
            except Exception:  # noqa: BLE001
                raw = ""
    if not raw:
        return None
    path = Path(raw)
    return path if path.is_absolute() else resolve_workspace_path(raw)


def _code_root(module_dir: Path) -> tuple[Path | None, str]:
    change = _module_change(module_dir)
    info = change.get("project_info") or {}
    raw = str(info.get("server_code_root") or "").strip()
    series = str((change.get("game_info") or {}).get("logic_series") or "").strip()
    if not raw:
        return None, series
    root = Path(raw)
    return (root if root.is_absolute() else resolve_workspace_path(raw)), series


def _expand(module_dir: Path, patterns: list[str]) -> list[Path]:
    out: list[Path] = []
    for raw in patterns:
        p = module_dir / raw
        if p.is_dir():
            out.extend(x for x in p.rglob("*") if x.is_file())
        else:
            out.extend(x for x in module_dir.glob(raw) if x.is_file())
    return sorted({x.resolve() for x in out})


def _entries(module_dir: Path, paths: list[Path]) -> list[dict]:
    entries = []
    for path in paths:
        try:
            name = path.relative_to(module_dir.resolve()).as_posix()
        except ValueError:
            name = path.as_posix()
        entries.append({"path": name, "sha256": content_hash(path)})
    return entries


def content_hash(path: Path) -> str:
    data = path.read_bytes()
    if path.suffix.lower() == ".md":
        data = data.removeprefix(b"\xef\xbb\xbf")
    return hashlib.sha256(data).hexdigest()


def _tooling_path(name: str) -> bool:
    """技能和工具源码不是模块产物。旧快照里夹进的这些路径不参与是否变化。"""
    text = str(name or "").replace("\\", "/")
    return "/skills/" in text or "/scripts/" in text


def _product_files(files: list) -> list[dict]:
    return [item for item in files if isinstance(item, dict) and not _tooling_path(str(item.get("path") or ""))]


def snapshot_matches(module_dir: Path, saved: dict, current: dict) -> bool:
    if saved.get("hash") == current.get("hash"):
        return True
    saved_files = saved.get("files", [])
    old_files = _product_files(saved_files if isinstance(saved_files, list) else [])
    new_files = _product_files(current.get("files", []) if isinstance(current.get("files", []), list) else [])
    old = {x.get("path"): x.get("sha256") for x in old_files}
    new = {x.get("path"): x.get("sha256") for x in new_files}
    if not old or old.keys() != new.keys():
        return False
    if len(old_files) == len(saved_files) and _hash(saved_files) != saved.get("hash"):
        return False
    for name, expected in old.items():
        if expected == new[name]:
            continue
        path = Path(name)
        path = path if path.is_absolute() else module_dir / path
        if path.suffix.lower() != ".md" or not path.is_file():
            return False
        data = path.read_bytes().removeprefix(b"\xef\xbb\xbf")
        if hashlib.sha256(b"\xef\xbb\xbf" + data).hexdigest() != expected:
            return False
    return True


def _hash(entries: list[dict]) -> str:
    h = hashlib.sha256()
    for item in entries:
        h.update(item["path"].encode("utf-8"))
        h.update(b"\0")
        h.update(item["sha256"].encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()


def snapshot(module_dir: Path, stage: str, lane: str = "both") -> dict:
    if lane == "client" and stage in CLIENT_INPUTS:
        inputs = _expand(module_dir, CLIENT_INPUTS[stage])
    else:
        inputs = _expand(module_dir, STAGE_INPUTS.get(stage, []))
    server_artifacts = _expand(module_dir, STAGE_ARTIFACTS.get(stage, []))
    client_artifacts = _expand(module_dir, CLIENT_ARTIFACTS.get(stage, []))
    if lane == "both":
        inputs.extend(_expand(module_dir, CLIENT_INPUTS.get(stage, [])))
    if lane == "client":
        artifacts = client_artifacts
    elif lane == "server":
        artifacts = server_artifacts
    else:
        artifacts = server_artifacts + client_artifacts
    if stage == "land-source" and lane in ("server", "both"):
        code_root, series = _code_root(module_dir)
        if code_root is not None and series:
            series_dir = layout_path(code_root, "series_dir", series=series) or (code_root / "src" / ("game_%s" % series))
            if series_dir.is_dir():
                code = sorted(x.resolve() for x in series_dir.rglob("*")
                              if x.is_file() and x.suffix.lower() in (".h", ".hpp", ".cpp", ".cc"))
                inputs.extend(code)
                artifacts.extend(code)
    if stage == "land-source" and lane in ("client", "both"):
        client_root = _client_code_root(module_dir)
        if client_root is not None:
            res_bundle = _client_res_id(module_dir) or module_dir.name
            module_assets = client_root / "assets" / res_bundle
            if module_assets.is_dir():
                client_files = sorted(x.resolve() for x in module_assets.rglob("*") if x.is_file())
                inputs.extend(client_files)
                artifacts.extend(client_files)
            fgui_assets = client_root / "fgui_game" / ("fgui_game_%s" % res_bundle) / "assets"
            if fgui_assets.is_dir():
                fgui_files = sorted(x.resolve() for x in fgui_assets.rglob("*") if x.is_file())
                inputs.extend(fgui_files)
                artifacts.extend(fgui_files)
    input_entries = _entries(module_dir, sorted(set(inputs)))
    artifact_entries = _entries(module_dir, sorted(set(artifacts)))
    return {
        "inputs": {"files": input_entries, "hash": _hash(input_entries)},
        "artifacts": {"files": artifact_entries, "hash": _hash(artifact_entries)},
    }
