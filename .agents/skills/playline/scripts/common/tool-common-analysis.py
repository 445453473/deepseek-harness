#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-analysis
# @layer: tool
# @stage: -
# @profile: -
# @purpose: 通用分析步骤：分片准备、findings 合并、阶段闸门校验
# @owners: tools/common

"""通用分析步骤。

只做三件事：
  prepare  按 stages.yaml 生成分片清单、输入、检查项和分片模板
  merge    合并 shards/*.json，去重分类，写 report / findings / fix_plan
  check    校验报告、findings、分片覆盖和 P0；--gate 失败时 exit 1

分析 Agent 只读；修复由各阶段原修复链执行。本脚本不含玩法判定。

用法:
  py -3 tool-common-analysis.py prepare --stage blueprint --module-dir run/<module>
  py -3 tool-common-analysis.py merge   --stage blueprint --module-dir run/<module>
  py -3 tool-common-analysis.py check   --stage blueprint --module-dir run/<module> --gate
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
from bootstrap import resolve_module_dir as bootstrap_module_dir, resolve_workspace_path, workspace_relative, workspace_root  # noqa: E402

import argparse
import copy
import fnmatch
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import yaml
from profile_yaml import layout_path, resolve_skill_yaml, step_waived
from stage_snapshot import content_hash
import requirement_cards as cards
from game_identity import apply_game_config

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = Path(__file__).resolve().parent / "analysis" / "stages.yaml"
CHANGE = workspace_root() / "run" / "change.yaml"
SPCE = workspace_root() / "req" / "xc_spce_info.json"

KINDS = {"requirement", "design", "contract", "code"}
SEVERITIES = ("P0", "P1", "P2")
SOURCE_STATUS = {"mapped", "reuse", "framework", "generated", "waiver"}
EVIDENCE_RE = re.compile(r"^(?:\S+:\d+|\S+#\S+|未落)$")
SPEC_LINE_EVIDENCE = re.compile(r"^\S+:\d+$")


def read_text(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def read_yaml(path: Path) -> dict:
    if not path.is_file():
        return {}
    return yaml.safe_load(read_text(path)) or {}


def read_json(path: Path) -> dict:
    return json.loads(read_text(path)) if path.is_file() else {}


def read_analysis_json(path: Path) -> dict:
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("JSON 对象含重复键：%s" % key)
            result[key] = value
        return result

    return json.loads(read_text(path), object_pairs_hook=unique_pairs)


def dump_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def rel(path: Path) -> str:
    return workspace_relative(path)


def cell(value) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def change_data() -> dict:
    return read_yaml(CHANGE)


def analysis_identity(module_dir: Path) -> dict:
    local = module_dir / "change.yaml"
    sources = []
    for path in (local, CHANGE):
        if path.is_file():
            change = read_yaml(path)
            if not isinstance(change, dict) or not isinstance(change.get("game_info", {}), dict):
                raise ValueError("change.yaml 的 game_info 格式无效：%s" % path)
            info = change.get("game_info") or {}
            sources.append((str(path), {key: str(info.get(key) or "").strip()
                                       for key in ("game_id", "logic_series", "logic_game")}))
    fixed = SPCE
    if fixed.is_file():
        data = json.loads(read_text(fixed))
        if not isinstance(data, dict):
            raise ValueError("固定身份格式无效")
        if not isinstance(data.get("game_info", {}), dict) or not isinstance(data.get("server", {}), dict):
            raise ValueError("固定身份格式无效")
        data = apply_game_config(data, ROOT)
        server, info = data.get("server") or {}, data.get("game_info") or {}
        if not isinstance(server, dict) or not isinstance(info, dict):
            raise ValueError("固定身份格式无效")
        identity_view = {
            "game_id": str(data.get("game_id") or info.get("game_id") or "").strip(),
            "logic_series": str(server.get("logic_series") or info.get("logic_series") or "").strip(),
            "logic_game": str(server.get("logic_game") or info.get("logic_game") or "").strip(),
        }
        if not identity_view["logic_series"] or not identity_view["logic_game"]:
            raise ValueError("固定身份玩法配置缺失或无效：%s" % fixed)
        sources.append((str(fixed), identity_view))
    for key in ("game_id", "logic_series", "logic_game"):
        values = {value[key] for _, value in sources if value[key]}
        changes = [value[key] for name, value in sources if name != str(fixed)]
        if len(values) > 1 or (len(changes) > 1 and len(set(changes)) > 1):
            raise ValueError("身份来源不一致：%s（%s）" % (key, "、".join(name for name, value in sources if value[key])))
    return sources[0][1] if sources else {key: "" for key in ("game_id", "logic_series", "logic_game")}


def resolve_layer_config(args) -> Path | None:
    raw = str(getattr(args, "layer_config", "") or "").strip()
    if raw:
        p = Path(raw)
        return p if p.is_absolute() else resolve_workspace_path(raw)
    profile = str(change_data().get("project_profile") or "").strip()
    if not profile:
        return None
    from pack import knowledge_root

    p = knowledge_root(profile) / "analysis_layers.yaml"
    return p if p.is_file() else None


def resolve_module_dir(raw: str) -> Path:
    if raw:
        p = Path(raw)
        return p if p.is_absolute() else bootstrap_module_dir(raw)
    game = str((change_data().get("game_info") or {}).get("game_id") or "").strip()
    if not game:
        raise SystemExit("FAIL 缺 --module-dir，且 change.yaml 无 game_info.game_id")
    return (workspace_root() / "run" / str(game)).resolve()


def stage_skill_root(stage: str, config: Path = DEFAULT_CONFIG) -> Path | None:
    """当前阶段的 skill 目录。各阶段在 stages.yaml 的 skill_root，不扫其他阶段。"""
    try:
        cfg = load_stage(stage, config)
    except SystemExit:
        return None
    rel = str(cfg.get("skill_root") or "").strip().replace("\\", "/")
    if not rel:
        return None
    path = (ROOT / rel).resolve()
    skills = (ROOT / "skills").resolve()
    if not path.is_dir() or path == skills or skills not in path.parents:
        return None
    return path


def load_stage(stage: str, config: Path) -> dict:
    doc = read_yaml(config)
    stages = doc.get("stages") or {}
    if stage not in stages:
        raise SystemExit("FAIL 未知分析阶段：%s（可选：%s）" % (stage, ", ".join(stages)))
    cfg = dict(stages[stage])
    cfg["stage"] = stage
    return cfg


def stage_paths(module_dir: Path, cfg: dict, analysis_dir: str = "") -> dict:
    stage_dir = module_dir / cfg["stage_dir"]
    analysis = stage_dir / "runtime" / "analysis"
    if analysis_dir:
        analysis = Path(analysis_dir).resolve()
        module = module_dir.resolve()
        if analysis == module or analysis in module.parents or module in analysis.parents:
            raise SystemExit("FAIL 独立分析目录不得与模块目录重叠")
        if analysis.exists() and (not analysis.is_dir() or
                (not (analysis / "units.yaml").is_file() and any(analysis.iterdir()))):
            raise SystemExit("FAIL 独立分析目录非空且缺清单，保留原内容")
    return {
        "module_dir": module_dir,
        "stage_dir": stage_dir,
        "analysis": analysis,
        "shards": analysis / "shards",
        "units": analysis / "units.yaml",
        "report": analysis / "report.md" if analysis_dir else module_dir / cfg.get("report", "%s/runtime/analysis/report.md" % cfg["stage_dir"]),
        "findings": analysis / "findings.json" if analysis_dir else module_dir / cfg.get("findings", "%s/runtime/analysis/findings.json" % cfg["stage_dir"]),
        "fix_plan": analysis / "fix_plan.md" if analysis_dir else module_dir / cfg.get("fix_plan", "%s/runtime/analysis/fix_plan.md" % cfg["stage_dir"]),
        "source_slices": analysis / "source_slices.yaml" if analysis_dir else stage_dir / "runtime/source_slices.yaml",
        "check": analysis / "check.md",
    }


def _cfg_context(cfg: dict) -> list:
    return cfg.get("context") or []


def _cfg_search(cfg: dict) -> list:
    return cfg.get("lookup_paths") or []


def missing_declared_inputs(module_dir: Path, cfg: dict) -> list[str]:
    """context 与 lookup_paths 都必须存在。检索路径不因此变成整份必读。"""
    missing = []
    for raw in list(_cfg_context(cfg)) + list(_cfg_search(cfg)):
        if not resolve_input(module_dir, str(raw)).exists():
            missing.append(str(raw))
    return list(dict.fromkeys(missing))


def context_inputs(module_dir: Path, cfg: dict) -> tuple[list[str], list[str]]:
    present, missing = [], []
    for raw in _cfg_context(cfg):
        p = resolve_input(module_dir, raw)
        (present if p.exists() else missing).append(raw)
    return present, missing


def resolve_input(module_dir: Path, raw: str) -> Path:
    """输入路径解析：绝对路径原样；否则先按 module_dir 解析，再回退仓库根。"""
    p = Path(raw)
    if p.is_absolute():
        return p
    cand = module_dir / raw
    if cand.exists():
        return cand
    text = str(raw).replace("\\", "/").lstrip("./")
    if text.startswith(("frameworks/", "specs/", "template/", "kb/")):
        try:
            from pack import knowledge_root

            from pack import flatten_pack_rel

            packed = knowledge_root() / flatten_pack_rel(text)
            if packed.exists():
                return packed
        except (FileNotFoundError, ValueError, OSError):
            pass
    return resolve_workspace_path(raw)


_TEXT_SUFFIXES = {".md", ".yaml", ".yml", ".json"}


def stable_bytes(path: Path) -> bytes:
    """内容哈希用字节：文本文件剥掉 UTF-8 BOM，避免编码统一把分片判 stale。"""
    data = path.read_bytes()
    if path.suffix.lower() in _TEXT_SUFFIXES and data.startswith(b"\xef\xbb\xbf"):
        return data[3:]
    return data


_SEMANTIC_PARSE_LIMIT = 64 * 1024


def semantic_bytes(path: Path) -> bytes:
    """语义字节：yaml/json 按键排序后再哈希，避免仅顺序/空白变化触发整片失效。

    大文件（> 64KB）直接走字节：解析 398KB 的 manifest 比省下的顺序抖动值钱得多。
    不做按 mtime 的缓存——同一秒内改写会读到旧内容，正确性优先。
    """
    name = path.name.lower()
    if name.endswith((".yaml", ".yml", ".json")):
        try:
            size = path.stat().st_size
        except OSError:
            return stable_bytes(path)
        if size > _SEMANTIC_PARSE_LIMIT:
            return stable_bytes(path)
        try:
            if name.endswith(".json"):
                data = json.loads(path.read_text(encoding="utf-8-sig", errors="replace"))
            else:
                import yaml as _yaml
                data = _yaml.safe_load(path.read_text(encoding="utf-8-sig", errors="replace"))
            return json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")
        except Exception:
            pass
    return stable_bytes(path)


def inputs_hash(module_dir: Path, inputs: list[str], checklist: list[str]) -> str:
    """按内容哈希：路径先归一为仓库相对形式，再去重排序，逐个读内容。"""
    h = hashlib.sha256()
    h.update("\n".join(checklist).encode("utf-8"))
    entries: dict[str, Path] = {}
    for raw in inputs:
        rp = resolve_input(module_dir, raw)
        key = rel(rp) if rp.exists() else str(raw)
        entries.setdefault(key, rp)
    for key in sorted(entries):
        p = entries[key]
        h.update(key.encode("utf-8"))
        if p.is_file():
            h.update(semantic_bytes(p))
        elif p.is_dir():
            for f in sorted(x for x in p.rglob("*") if x.is_file()):
                h.update(rel(f).encode("utf-8"))
                h.update(semantic_bytes(f))
    return h.hexdigest()[:16]


def dependency_input_hash(module_dir: Path, inputs: list[str], checklist: list[str]) -> str:
    """按已解析路径和内容计算依赖快照。"""
    h = hashlib.sha256()
    h.update("\n".join(checklist).encode("utf-8"))
    resolved = {str(resolve_input(module_dir, str(raw)).resolve()) for raw in inputs}
    for raw in sorted(resolved):
        p = Path(raw)
        h.update(raw.encode("utf-8"))
        if p.is_file():
            h.update(b"\0file\0")
            h.update(semantic_bytes(p))
        elif p.is_dir():
            h.update(b"\0dir\0")
            for child in sorted(x for x in p.rglob("*") if x.is_file()):
                h.update(child.relative_to(p).as_posix().encode("utf-8"))
                h.update(semantic_bytes(child))
        else:
            h.update(b"\0missing\0")
    return h.hexdigest()[:16]


def dependency_file_hashes(module_dir: Path, inputs: list[str]) -> dict[str, str]:
    paths = sorted({str(resolve_input(module_dir, str(raw)).resolve()) for raw in inputs})
    return {raw: dependency_input_hash(module_dir, [raw], []) for raw in paths}


def changed_declared_dependencies(module_dir: Path, unit: dict) -> dict:
    old = unit.get("dependency_file_hashes")
    if not isinstance(old, dict) or not unit.get("dependency_changes_known"):
        return {}
    current = dependency_file_hashes(module_dir, list(old))
    return {path: {"before": digest, "after": current[path]}
            for path, digest in old.items() if digest != current[path]}


def initial_snapshot_issues(module_dir: Path, paths: dict, unit: dict, data: dict, result_path: Path | None = None, *, provenance_only: bool = False) -> list[str]:
    """首次结果只能使用读取前登记且仍一致的文件快照。"""
    path = paths["shards"] / "_initial" / (str(unit["id"]) + ".json")
    try:
        snapshot = read_analysis_json(path)
        if not isinstance(snapshot, dict) or snapshot.get("shard") != unit["id"] or snapshot.get("stage") != "blueprint":
            raise ValueError("身份不一致")
        if data.get("initial_snapshot_sha256") != file_sha256(path):
            raise ValueError("结果未绑定读取前快照")
        files = snapshot.get("files")
        if not isinstance(files, dict) or not files or any(not isinstance(name, str) or not isinstance(digest, str) for name, digest in files.items()):
            raise ValueError("快照文件清单为空")
        candidates = snapshot.get("candidate_files", {})
        if not isinstance(candidates, dict):
            raise ValueError("候选清单格式无效")
        frozen = {}
        for name, digest in files.items():
            item = Path(name)
            if item.is_dir():
                # 旧目录摘要不能证明某个子文件的读取版本。
                continue
            frozen[str(item.resolve())] = digest
        additions = data.get("initial_snapshot_additions", [])
        if not isinstance(additions, list) or any(not isinstance(x, str) for x in additions):
            raise ValueError("追加快照摘要格式无效")
        if len(set(additions)) != len(additions):
            raise ValueError("追加快照摘要重复")
        directory = path.parent
        for digest in additions:
            if not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError("追加快照摘要无效")
            extra = directory / (str(unit["id"]) + "." + digest + ".json")
            if file_sha256(extra) != digest:
                raise ValueError("追加快照已变化")
            doc = read_analysis_json(extra)
            if not isinstance(doc, dict) or doc.get("stage") != "blueprint" or doc.get("shard") != unit["id"] or doc.get("base_sha256") != data.get("initial_snapshot_sha256"):
                raise ValueError("追加快照身份不匹配")
            added_files = doc.get("files")
            if not isinstance(added_files, dict) or not added_files or any(not isinstance(k, str) or not isinstance(v, str) for k, v in added_files.items()):
                raise ValueError("追加快照文件清单无效")
            for name, value in added_files.items():
                if name in frozen and frozen[name] != value:
                    raise ValueError("同一文件快照版本冲突：%s" % name)
                frozen[name] = value
        if snapshot.get("unknown_source_contract") == 1 and not provenance_only:
            for raw in data.get("unknowns", []):
                if isinstance(raw, dict) and raw.get("disposition") in ("accepted", "not_applicable"):
                    cite = raw.get("evidence")
                    match = re.fullmatch(r"(.+):(\d+)", cite) if isinstance(cite, str) else None
                    if not match:
                        raise ValueError("已处置 unknown 缺读取快照内文件行依据")
                    source = resolve_input(module_dir, match.group(1)).resolve()
                    if str(source) not in frozen:
                        raise ValueError("unknown 依据未在读取前快照登记：%s" % cite)
                    lines = read_text(source).splitlines()
                    if frozen[str(source)] != dependency_file_hashes(module_dir, [str(source)])[str(source)] or not 1 <= int(match.group(2)) <= len(lines) or not lines[int(match.group(2)) - 1].strip():
                        raise ValueError("unknown 依据已变更或行无效：%s" % cite)
        if provenance_only:
            return []
        deps = shard_dependencies(module_dir, result_path or Path(unit["output"]), list(unit.get("shard_inputs") or []))
        deps = dependency_snapshot_paths(deps, data)
        checked = data.get("checked_files", [])
        if not isinstance(checked, list) or any(not isinstance(x, str) or not x.strip() for x in checked):
            raise ValueError("checked_files 必须是路径列表")
        deps.extend(checked)
        for raw in deps:
            dep = resolve_input(module_dir, raw).resolve()
            if not dep.is_file() or str(dep) not in frozen:
                raise ValueError("依赖未在读取前快照登记：%s" % raw)
            if frozen[str(dep)] != dependency_file_hashes(module_dir, [str(dep)])[str(dep)]:
                raise ValueError("读取后输入已变化：%s" % raw)
        for finding in data.get("findings", []):
            raw = finding.get("evidence") if isinstance(finding, dict) else None
            for value in raw if isinstance(raw, list) else [raw]:
                for cite in evidence_citations(value):
                    match = re.fullmatch(r"(.+):(\d+)(?:-(\d+))?", cite)
                    if match:
                        source = resolve_input(module_dir, match.group(1))
                        start, end = int(match.group(2)), int(match.group(3) or match.group(2))
                        if not source.is_file() or start < 1 or end < start or end > len(read_text(source).splitlines()):
                            raise ValueError("finding 依据行号无效：%s" % cite)
        return []
    except (OSError, ValueError, TypeError) as exc:
        return ["%s: 首次分析缺有效读取快照：%s" % (unit.get("id"), exc)]


def first_result_pending(args, unit: dict) -> bool:
    return (args.stage == "blueprint" and unit.get("dependency_scope") == "declared"
            and not unit.get("dependency_changes_known") and not unit.get("result_sha256"))


def initial_provenance_issues(module_dir: Path, paths: dict, unit: dict, data: dict, stage: str) -> list[str]:
    if stage != "blueprint" or unit.get("dependency_scope") != "declared" or not data.get("initial_snapshot_sha256"):
        return []
    return initial_snapshot_issues(module_dir, paths, unit, data, provenance_only=True)


def closed_unknown_anchors(module_dir: Path, data: dict) -> list[dict]:
    anchors = []
    for raw in data.get("unknowns", []):
        if not isinstance(raw, dict) or raw.get("disposition") not in ("accepted", "not_applicable"):
            continue
        cite = raw.get("evidence")
        match = re.fullmatch(r"(.+):(\d+)", cite) if isinstance(cite, str) else None
        if not match:
            raise ValueError("已处置 unknown 缺文件行依据")
        path = resolve_input(module_dir, match.group(1)).resolve()
        lines = read_text(path).splitlines()
        line = int(match.group(2))
        fragment = raw.get("evidence_text")
        if fragment is None and 1 <= line <= len(lines):
            fragment = lines[line - 1]
        if not isinstance(fragment, str) or not fragment.strip():
            raise ValueError("已处置 unknown 缺依据原文")
        parts = fragment.splitlines()
        if line < 1 or lines[line - 1:line - 1 + len(parts)] != parts or sum(lines[i:i + len(parts)] == parts for i in range(len(lines) - len(parts) + 1)) != 1:
            raise ValueError("已处置 unknown 依据原文不唯一或与行号不一致")
        anchors.append({"unknown": normalize_shard_unknown(raw), "path": str(path), "text": fragment})
    return anchors


def closed_unknown_anchor_issues(module_dir: Path, unit: dict, data: dict) -> list[str]:
    if "closed_unknown_anchors" not in unit:
        return []
    anchors = unit["closed_unknown_anchors"]
    if not isinstance(anchors, list):
        return ["已处置 unknown 依据快照格式无效"]
    problems = []
    rows = [normalize_shard_unknown(raw) for raw in data.get("unknowns", []) if isinstance(raw, dict) and raw.get("disposition") in ("accepted", "not_applicable")]
    for row in rows:
        found = [a for a in anchors if isinstance(a, dict) and a.get("unknown") == row]
        if len(found) != 1 or rows.count(row) != 1:
            problems.append("已处置 unknown 依据未唯一绑定：%s" % row.get("item"))
            continue
        try:
            lines = read_text(resolve_input(module_dir, found[0]["path"])).splitlines()
            fragment = found[0]["text"]
            parts = fragment.splitlines()
            if not parts or not fragment.strip() or sum(lines[i:i + len(parts)] == parts for i in range(len(lines) - len(parts) + 1)) != 1:
                raise ValueError("依据已变更或不唯一")
        except (OSError, KeyError, TypeError, ValueError):
            problems.append("已处置 unknown 依据已变更或不唯一：%s" % row.get("item"))
    return problems


def dependency_snapshot_paths(deps: list[str], data: dict) -> list[str]:
    regions = data.get("dependency_regions") or []
    return list(deps) + [item["file"] for item in regions
                         if isinstance(item, dict) and isinstance(item.get("file"), str) and item["file"].strip()]


def sorted_shard_paths(paths):
    return sorted(paths, key=lambda path: path.name)


def compute_merge_hash(shards: list[dict], shards_dir: Path) -> str:
    h = hashlib.sha256()
    for s in shards:
        h.update(json.dumps(s, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    for path in sorted_shard_paths(shards_dir.glob("*.json")):
        if path.name != "_template.json":
            h.update(path.read_bytes())
    return h.hexdigest()[:16]


def analysis_config_hash(cfg: dict) -> str:
    raw = json.dumps(cfg, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def output_binding_issues(data: dict, paths: dict, cfg: dict) -> list[str]:
    binding = data.get("output_sha256")
    if not isinstance(binding, dict) or set(binding) != {"units", "report", "fix_plan", "config"}:
        return ["findings 缺同代摘要：请先备份旧分析目录，再重新 prepare、分析并 merge"]
    issues = []
    if binding.get("config") != analysis_config_hash(cfg):
        issues.append("分析配置与同代摘要不一致：需重新 prepare、分析并 merge")
    for key in ("units", "report", "fix_plan"):
        try:
            digest = hashlib.sha256(paths[key].read_bytes()).hexdigest()
        except OSError as exc:
            issues.append("%s 无法读取：%s" % (key, exc))
            continue
        if binding.get(key) != digest:
            if key == "units":
                issues.append("units 与 findings 同代摘要不一致：保留现有结果，核对清单和分析依据")
            else:
                issues.append("%s 与 findings 同代摘要不一致：需核对并重新 merge" % key)
    return issues


def publication_conflicts(paths: dict) -> list[str]:
    """发布前证明现有输出归属本工具：仅上一轮同代摘要一致的产物才允许覆盖。

    找不到提交记录、缺 hashes、或文件已被外部改动，一律拒绝覆盖并保留原文件，
    不猜测来源、不自动备份/删除。首轮（无 findings.json）只允许创建缺失文件；
    已存在却无提交记录的 report/fix_plan 视为外部文件，拒绝覆盖。
    """
    issues: list[str] = []
    findings_path = paths["findings"]
    record = None
    if findings_path.is_file():
        try:
            doc = read_analysis_json(findings_path)
        except (OSError, ValueError) as exc:
            return ["已存在 findings.json 无法读取，来源无法确认，拒绝覆盖：%s（%s）" % (findings_path, exc)]
        binding = doc.get("output_sha256") if isinstance(doc, dict) else None
        if not isinstance(binding, dict) or not {"units", "report", "fix_plan", "config"} <= set(binding):
            return ["已存在 findings.json 缺少同代提交摘要，来源无法确认；请先备份并移走旧报告后再 merge：%s" % findings_path]
        record = binding
    for key in ("report", "fix_plan"):
        target = paths[key]
        if not target.is_file():
            continue
        if record is None:
            issues.append("%s 已存在但无工具提交记录，视为外部文件，拒绝覆盖：%s" % (key, target))
        elif record.get(key) != file_sha256(target):
            issues.append("%s 已被外部修改，拒绝覆盖：%s" % (key, target))
    return issues


def publish_analysis(outputs: list[tuple[Path, bytes]]) -> None:
    prepared = []
    try:
        for path, content in outputs:
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".analysis-", delete=False) as stream:
                prepared.append((Path(stream.name), path))
                stream.write(content)
        for temporary, path in prepared:
            os.replace(temporary, path)
    finally:
        for temporary, _ in prepared:
            temporary.unlink(missing_ok=True)


GENERATION_SCHEMA = 1
GENERATION_NAME = "generation.json"
GENERATION_PENDING_NAME = "generation.pending.json"
GENERATION_SNAPSHOT_DIR = "_generation"
GENERATION_KEYS = ("units", "report", "fix_plan", "findings")


def generation_path(paths: dict) -> Path:
    return paths["analysis"] / GENERATION_NAME


def generation_pending_path(paths: dict) -> Path:
    return paths["analysis"] / GENERATION_PENDING_NAME


def generation_snapshot_dir(paths: dict, run_id: str) -> Path:
    return paths["analysis"] / GENERATION_SNAPSHOT_DIR / str(run_id)


def generation_file_digests(paths: dict) -> dict:
    return {key: file_sha256(paths[key]) for key in GENERATION_KEYS}


def compute_generation_id(scope: str, config_sha256: str, files: dict) -> str:
    """代际提交标识（commit id）：由作用域、配置和四文件摘要决定，改名 run_id 写入记录。"""
    core = {"schema": GENERATION_SCHEMA, "scope": str(scope or "full"),
            "config_sha256": str(config_sha256 or ""),
            "files": {key: str((files or {}).get(key) or "") for key in GENERATION_KEYS}}
    raw = json.dumps(core, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def build_generation_record(paths: dict, cfg: dict, scope: str) -> dict:
    config = analysis_config_hash(cfg)
    files = generation_file_digests(paths)
    return {"schema": GENERATION_SCHEMA, "run_id": compute_generation_id(scope, config, files),
            "scope": str(scope or "full"), "config_sha256": config, "files": files}


def read_generation(paths: dict):
    path = generation_path(paths)
    if not path.is_file():
        return None
    try:
        doc = read_analysis_json(path)
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def _valid_generation_record(record) -> bool:
    if not isinstance(record, dict):
        return False
    if type(record.get("schema")) is not int or record["schema"] != GENERATION_SCHEMA:
        return False
    if not isinstance(record.get("run_id"), str) or not re.fullmatch(r"[0-9a-f]{16}", record["run_id"]):
        return False
    if not isinstance(record.get("scope"), str) or not record["scope"]:
        return False
    if not isinstance(record.get("config_sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", record["config_sha256"]):
        return False
    files = record.get("files")
    if not isinstance(files, dict) or set(files) != set(GENERATION_KEYS):
        return False
    return all(isinstance(files[key], str) and re.fullmatch(r"[0-9a-f]{64}", files[key]) for key in GENERATION_KEYS)


def _record_run_id(record) -> str:
    if isinstance(record, dict) and isinstance(record.get("run_id"), str) and record["run_id"]:
        return record["run_id"]
    return ""


def generation_issues(paths: dict, cfg: dict, units: dict) -> list[str]:
    """fail-closed：缺记录、失效或半写一律失败，不复用旧结果。"""
    path = generation_path(paths)
    if not path.is_file():
        if generation_pending_path(paths).is_file():
            return ["分析代已失效（清单已变更）：需重新 merge 或 --recover 重建代际记录"]
        return ["缺代际提交记录 generation.json：需重新 merge（或按既有 output_sha256 迁移一次）"]
    try:
        record = read_analysis_json(path)
    except (OSError, ValueError) as exc:
        return ["generation.json 无法读取：%s；需重新 merge 或 --recover" % exc]
    if not _valid_generation_record(record):
        return ["generation.json 格式无效：需重新 merge 或 --recover"]
    issues: list[str] = []
    scope = str(units.get("scope") or "full")
    if record["scope"] != scope:
        issues.append("generation.json: scope 与当前清单不一致：需重新 merge 或 --recover")
    config = analysis_config_hash(cfg)
    if record["config_sha256"] != config:
        issues.append("generation.json: 分析配置与代际记录不一致：需重新 merge 或 --recover")
    actual = {}
    for key in GENERATION_KEYS:
        if not paths[key].is_file():
            issues.append("generation.json: 缺 %s 文件：需重新 merge 或 --recover" % key)
            actual[key] = ""
            continue
        actual[key] = file_sha256(paths[key])
        if actual[key] != record["files"][key]:
            issues.append("generation.json: %s 与代际记录摘要不一致：需重新 merge 或 --recover" % key)
    if record["run_id"] != compute_generation_id(scope, config, actual):
        issues.append("generation.json: run_id 与当前提交不一致：需重新 merge 或 --recover")
    return issues


def verify_generation(paths: dict, record: dict) -> list[str]:
    """提交前重新读取四文件与 findings 同代摘要，核对一致后才写记录。"""
    issues: list[str] = []
    try:
        digests = generation_file_digests(paths)
    except OSError as exc:
        return ["写入后无法读取四文件：%s" % exc]
    for key in GENERATION_KEYS:
        if digests[key] != record["files"].get(key):
            issues.append("%s 写入后摘要不一致" % key)
    try:
        payload = read_analysis_json(paths["findings"])
    except (OSError, ValueError) as exc:
        return issues + ["findings.json 写入后无法读取：%s" % exc]
    binding = payload.get("output_sha256") if isinstance(payload, dict) else None
    if not isinstance(binding, dict):
        return issues + ["findings.json 写入后缺同代摘要"]
    if binding.get("config") != record["config_sha256"]:
        issues.append("findings.json 同代配置与代际记录不一致")
    for key in ("units", "report", "fix_plan"):
        if binding.get(key) != record["files"].get(key):
            issues.append("%s 与 findings 同代摘要不一致" % key)
    return issues


def snapshot_generation(paths: dict, run_id: str) -> Path:
    """快照四文件到 _generation/<run_id>/；已存在不覆盖，不删除未知文件。"""
    target = generation_snapshot_dir(paths, run_id)
    if target.exists():
        return target
    target.mkdir(parents=True, exist_ok=True)
    for key in GENERATION_KEYS:
        source = paths[key]
        if source.is_file():
            dest = target / source.name
            if not dest.exists():
                dest.write_bytes(source.read_bytes())
    return target


def snapshot_record_generation(paths: dict, record: dict) -> str:
    if not _valid_generation_record(record):
        raise ValueError("当前代际记录无效，禁止覆盖旧证据")
    run_id = record["run_id"]
    if run_id != compute_generation_id(record["scope"], record["config_sha256"], record["files"]):
        raise ValueError("当前代际标识与记录不一致，禁止覆盖旧证据")
    snapshot = snapshot_generation(paths, run_id)
    for key in GENERATION_KEYS:
        saved = snapshot / paths[key].name
        if not saved.is_file() or file_sha256(saved) != record["files"][key]:
            raise ValueError("旧代快照缺失或摘要不一致：%s" % saved)
    return run_id


def snapshot_current_generation(paths: dict) -> str:
    record = read_generation(paths)
    if record is None and not generation_path(paths).exists():
        pending = generation_pending_path(paths)
        if pending.exists():
            record = read_analysis_json(pending)
            if not _valid_generation_record(record):
                raise ValueError("待恢复代际记录无效，禁止覆盖旧证据")
            if not generation_snapshot_dir(paths, record["run_id"]).is_dir():
                raise ValueError("待恢复代快照缺失，禁止覆盖旧证据")
            return snapshot_record_generation(paths, record)
        return ""
    return snapshot_record_generation(paths, record)


def invalidate_generation(paths: dict) -> None:
    """改清单前先快照上一代，再把 generation.json 移到 pending，使 check fail-closed。"""
    gen = generation_path(paths)
    if not gen.is_file():
        snapshot_current_generation(paths)
        return
    snapshot_current_generation(paths)
    os.replace(gen, generation_pending_path(paths))


GENERATION_KEEP = 2


def prune_generation_snapshots(paths: dict, keep_ids: set[str] | None = None) -> None:
    """只保留最近两代快照；当前代和显式保留的代不删。"""
    root = paths["analysis"] / GENERATION_SNAPSHOT_DIR
    if not root.is_dir():
        return
    keep = {str(item) for item in (keep_ids or set()) if item}
    current = read_generation(paths)
    if isinstance(current, dict) and current.get("run_id"):
        keep.add(str(current["run_id"]))
    snapshots = [path for path in root.iterdir() if path.is_dir()]
    snapshots.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    kept = 0
    for path in snapshots:
        if path.name in keep or kept < GENERATION_KEEP:
            kept += 1
            keep.add(path.name)
            continue
        shutil.rmtree(path, ignore_errors=True)


def write_generation(paths: dict, record: dict) -> None:
    content = (json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    publish_analysis([(generation_path(paths), content)])
    generation_pending_path(paths).unlink(missing_ok=True)
    prune_generation_snapshots(paths, {str(record.get("run_id") or "")})


def recover_generation(paths: dict, cfg: dict, run_id: str) -> dict:
    """按 _generation/<run_id>/ 事务式恢复：先备份当前代，校验通过才提交记录，失败回滚。

    缺快照/不完整/非法 id 直接报错，不动任何文件。恢复期间不动当前 generation.json，
    只有重建并校验通过后才原子写记录；失败则把四文件和记录还原到恢复前状态。
    """
    if not run_id:
        raise ValueError("缺恢复代标识")
    if not re.fullmatch(r"[0-9a-f]{16}", run_id):
        raise ValueError("恢复代标识无效：%s" % run_id)
    source = generation_snapshot_dir(paths, run_id)
    if not source.is_dir():
        raise ValueError("缺该代快照：%s" % source)
    missing = [paths[key].name for key in GENERATION_KEYS if not (source / paths[key].name).is_file()]
    if missing:
        raise ValueError("该代快照不完整：%s" % ", ".join(missing))
    gen = generation_path(paths)
    pending = generation_pending_path(paths)
    # 备份当前代：四文件与当前 generation.json 原样保留，恢复期间不改动。
    backup_files = {key: (paths[key].read_bytes() if paths[key].is_file() else None) for key in GENERATION_KEYS}
    backup_gen = gen.read_bytes() if gen.is_file() else None
    if gen.exists():
        snapshot_record_generation(paths, read_generation(paths))
    elif pending.exists():
        snapshot_current_generation(paths)

    def rollback() -> None:
        outputs = []
        for key in GENERATION_KEYS:
            data = backup_files[key]
            if data is None:
                paths[key].unlink(missing_ok=True)
            else:
                outputs.append((paths[key], data))
        if outputs:
            publish_analysis(outputs)
        if backup_gen is None:
            gen.unlink(missing_ok=True)
        elif not gen.is_file() or gen.read_bytes() != backup_gen:
            publish_analysis([(gen, backup_gen)])

    try:
        publish_analysis([(paths[key], (source / paths[key].name).read_bytes()) for key in GENERATION_KEYS])
        units = read_yaml(paths["units"])
        scope = (units or {}).get("scope") if isinstance(units, dict) else ""
        record = build_generation_record(paths, cfg, scope)
        issues = verify_generation(paths, record)
        if record["run_id"] != run_id:
            issues.append("恢复快照与请求的代标识不一致")
        if issues:
            raise ValueError("恢复后核对失败：%s" % "；".join(issues))
    except (OSError, ValueError) as exc:
        try:
            rollback()
        except (OSError, ValueError) as rollback_exc:
            raise ValueError("恢复失败且回滚失败：%s；回滚错误：%s" % (exc, rollback_exc)) from exc
        raise ValueError("恢复失败已回滚当前代：%s" % exc) from exc

    # 校验通过才提交；提交失败同样回滚。
    content = (json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    try:
        publish_analysis([(gen, content)])
    except OSError as exc:
        try:
            rollback()
        except (OSError, ValueError) as rollback_exc:
            raise ValueError("恢复提交失败且回滚失败：%s；回滚错误：%s" % (exc, rollback_exc)) from exc
        raise ValueError("恢复提交失败已回滚当前代：%s" % exc) from exc
    pending.unlink(missing_ok=True)
    return record


def source_hash(paths: list[str]) -> str:
    h = hashlib.sha256()
    for raw in sorted(paths):
        p = Path(raw)
        if p.is_file():
            h.update(str(p.resolve()).encode("utf-8"))
            h.update(stable_bytes(p))
    return h.hexdigest()[:16]


_SOURCE_HASH_RE = re.compile(r"[0-9a-f]{16}")


def code_source_files(units: dict) -> list[str]:
    return source_files(str(units.get("code_root") or ""), str(units.get("series") or ""),
                        str(units.get("game") or ""))


def code_source_current(units: dict) -> str:
    return source_hash(code_source_files(units))


def stored_source_snapshot(unit: dict) -> list[str] | None:
    """已登记的片级源码子集（含已删除路径，用于探测删除）。"""
    snapshot = unit.get("source_snapshot") if isinstance(unit, dict) else None
    if isinstance(snapshot, list) and all(isinstance(x, str) and x.strip() for x in snapshot):
        return [norm_path(x) for x in snapshot]
    return None


def source_snapshot_matches(unit: dict, current_set: set) -> bool:
    snapshot = unit.get("source_snapshot") if isinstance(unit, dict) else None
    old_hash = str((unit or {}).get("source_snapshot_hash") or "")
    if not isinstance(snapshot, list) or not _SOURCE_HASH_RE.fullmatch(old_hash):
        return False
    present = [p for p in snapshot if p in current_set]
    return len(present) == len(snapshot) and source_hash(present) == old_hash


def shard_source_subset(unit: dict, data: dict, source_set: set, code_root: str) -> list[str]:
    """本片归属源码集：source_map ∪ checked_files ∪ findings 证据，限本系列源码。"""
    files: set[str] = set()

    def normalized(raw) -> str:
        if not isinstance(raw, str) or not raw.strip():
            return ""
        path = norm_source_path(raw, code_root) if code_root else norm_path(raw)
        return path if path in source_set else ""

    rows = data.get("source_map") if isinstance(data, dict) else None
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict) and row.get("file"):
            path = normalized(row["file"])
            if path:
                files.add(path)
    checked = data.get("checked_files") if isinstance(data, dict) else None
    for raw in checked if isinstance(checked, list) else []:
        path = normalized(raw)
        if path:
            files.add(path)
    findings = data.get("findings") if isinstance(data, dict) else None
    for finding in findings if isinstance(findings, list) else []:
        if not isinstance(finding, dict):
            continue
        evidence = finding.get("evidence")
        for value in (evidence if isinstance(evidence, list) else [evidence]):
            for cite in evidence_citations(value):
                path = normalized(_EVIDENCE_LOC.sub("", cite).strip())
                if path:
                    files.add(path)
    return sorted(files)


def code_source_current_issues(units: dict, shards: list) -> list[str]:
    """片级子集版本事实校验：只报源码子集/文件集变化，不做业务影响判断。"""
    if str(units.get("scope") or "full") != "full":
        return []
    current_files = code_source_files(units)
    current_set = {norm_path(x) for x in current_files}
    recorded_set = {norm_source_path(x, str(units.get("code_root") or "")) for x in (units.get("source_files") or [])}
    issues = []
    if current_set != recorded_set:
        issues.append("源码文件集已变化：需重新 prepare + 分析")
    for unit in shards:
        if not isinstance(unit, dict):
            continue
        sid = unit.get("id") or "?"
        snapshot = unit.get("source_snapshot")
        old_hash = str(unit.get("source_snapshot_hash") or "")
        if not isinstance(snapshot, list) or any(not isinstance(x, str) for x in snapshot):
            if str(units.get("source_hash") or "") and source_hash(current_files) != str(units.get("source_hash") or ""):
                issues.append("%s: 源码内容已变化且缺片级快照，需 targeted 复核（源码作候选、真实行号）" % sid)
            continue
        present = [p for p in snapshot if p in current_set]
        missing = [p for p in snapshot if p not in current_set]
        if missing or not _SOURCE_HASH_RE.fullmatch(old_hash) or source_hash(present) != old_hash:
            issues.append("%s: 源码内容已变化且未经 targeted 复核（源码作候选、真实行号）" % sid)
    return issues


def legacy_inputs_hash(module_dir: Path, inputs: list[str], checklist: list[str]) -> str:
    """旧口径（含 BOM 原始字节）。只用于兼容已落盘分片的 inputs_hash 过渡。"""
    h = hashlib.sha256()
    h.update("\n".join(checklist).encode("utf-8"))
    entries: dict[str, Path] = {}
    for raw in inputs:
        rp = resolve_input(module_dir, raw)
        key = rel(rp) if rp.exists() else str(raw)
        entries.setdefault(key, rp)
    for key in sorted(entries):
        p = entries[key]
        h.update(key.encode("utf-8"))
        if p.is_file():
            h.update(p.read_bytes())
        elif p.is_dir():
            for f in sorted(x for x in p.rglob("*") if x.is_file()):
                h.update(rel(f).encode("utf-8"))
                h.update(f.read_bytes())
    return h.hexdigest()[:16]


def accepted_hashes(module_dir: Path, inputs: list[str], checklist: list[str]) -> set[str]:
    """当前口径 + 旧 BOM 口径都算命中：编码统一不触发重跑，内容变更仍会失效。"""
    return {
        inputs_hash(module_dir, inputs, checklist),
        legacy_inputs_hash(module_dir, inputs, checklist),
    }


def current_inputs_hash(module_dir: Path, shard: dict, checklist: list[str]) -> str:
    """分片失效口径：只算本片 subject（shard_inputs），缺省回退全部 inputs。"""
    subject = list(shard.get("shard_inputs") or shard.get("inputs") or [])
    return inputs_hash(module_dir, subject, checklist)


_EVIDENCE_SPLIT = re.compile(r"[；;，,、]+")
_EVIDENCE_LOC = re.compile(r"(?:#\S+|:\d+(?:-\d+)?)$")


def evidence_citations(raw: str) -> list[str]:
    """一条证据里用分号或逗号拼起来的多处引用，拆成单条。"""
    text = str(raw or "").strip()
    if not text or text == "未落":
        return []
    return [part.strip() for part in _EVIDENCE_SPLIT.split(text) if part.strip() and part.strip() != "未落"]


def evidence_files(raw: str) -> list[str]:
    """证据只留下文件路径。行号、行号范围和 #符号 不进依赖快照。"""
    out = []
    for cite in evidence_citations(raw):
        path = _EVIDENCE_LOC.sub("", cite).strip()
        if path and path != "未落":
            out.append(path)
    return out


def omit_waived_step(module_dir: Path, path: Path) -> bool:
    """已豁免的 dd_step 不进分析分片，也不当同级输入。文件在磁盘上也不拉全量重分析。"""
    return path.is_file() and step_waived(path.name, module_dir)


def stage_peer_files(module_dir: Path, cfg: dict) -> list[str]:
    """peer_glob 命中的同级文档。分片把这整份名单都写进 dependency_files 时，未引用的不算依赖。"""
    patterns = cfg.get("peer_glob") or []
    if isinstance(patterns, str):
        patterns = [patterns]
    found: list[str] = []
    for pattern in patterns:
        found.extend(rel(path) for path in sorted(module_dir.glob(str(pattern)))
                     if path.is_file() and not omit_waived_step(module_dir, path))
    return list(dict.fromkeys(found))


def cite_inputs(module_dir: Path, stage: str, inputs: list) -> list[str]:
    """blueprint 允许点名另一篇详设或概要，但不把它们放进每片必读名单。"""
    allowed = [str(item) for item in inputs]
    if stage != "blueprint":
        return allowed
    for pattern in ("blueprint/server/dd_*.md", "contract/hld_*.md"):
        allowed.extend(rel(path) for path in sorted(module_dir.glob(pattern))
                       if path.is_file() and not omit_waived_step(module_dir, path))
    stages = module_dir / "brief" / "stages"
    if stages.is_dir():
        allowed.append(rel(stages))
    baseline = module_dir / "contract" / "runtime" / "baseline_manifest.yaml"
    if baseline.is_file():
        allowed.append(rel(baseline))
    return list(dict.fromkeys(allowed))


def blanket_peer_files(module_dir: Path, cfg: dict, stage: str) -> list[str]:
    """枚举同级文件供调用方使用。"""
    peers = stage_peer_files(module_dir, cfg)
    if peers or stage != "blueprint":
        return peers
    return cite_inputs(module_dir, stage, [])


def shard_dependencies(module_dir: Path, out_path: Path, subject: list[str],
                        tracked_inputs: list[str] | None = None, *, region_evidence: bool = False,
                        evidence_anchors: list | None = None,
                        peer_files: list[str] | None = None) -> list[str]:
    """依赖来自 subject、配置指定的输入、声明依赖和证据。

    Agent 声明的 dependency_files 均为依赖；checked_files 只是阅读记录。
    """
    deps = set(subject)
    deps.update(tracked_inputs or [])
    if out_path.is_file():
        try:
            data = json.loads(out_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        findings = data.get("findings") if isinstance(data.get("findings"), list) else []
        declared = data.get("dependency_files") or []
        declared_items = [str(item).strip() for item in declared if str(item).strip()] if isinstance(declared, list) else []
        deps.update(declared_items)
        for index, finding in enumerate(findings):
            evidence = finding.get("evidence") or [] if isinstance(finding, dict) else []
            for ev in evidence if isinstance(evidence, list) else [evidence]:
                ev = str(ev).strip()
                if not ev:
                    continue
                anchor = evidence_anchors[index] if evidence_anchors and index < len(evidence_anchors) else None
                for cite in evidence_citations(ev):
                    if not region_evidence or not evidence_in_declared_region(module_dir, cite, data, anchor):
                        deps.update(evidence_files(cite))
    return sorted(d for d in deps if d)


def evidence_in_declared_region(module_dir: Path, evidence: str, data: dict, anchor=None) -> bool:
    match = re.fullmatch(r"(.+):(\d+)", evidence)
    if not match:
        return False
    path = resolve_input(module_dir, match.group(1)).resolve()
    if not path.is_file():
        return False
    lines = read_text(path).splitlines()
    line = int(match.group(2))
    old_text = anchor.get("text") if isinstance(anchor, dict) and anchor.get("evidence") == evidence else None
    if anchor is not None and not old_text:
        return False
    if old_text is not None and (not 1 <= line <= len(lines) or lines[line - 1] != old_text):
        return False
    for item in data.get("dependency_regions") or []:
        if not isinstance(item, dict) or not isinstance(item.get("file"), str) or not isinstance(item.get("text"), str):
            continue
        if resolve_input(module_dir, item["file"]).resolve() != path:
            continue
        selected = item["text"].splitlines()
        matches = [i for i in range(len(lines) - len(selected) + 1) if selected and lines[i:i + len(selected)] == selected]
        if len(matches) != 1:
            continue
        if matches[0] <= line - 1 < matches[0] + len(selected):
            return True
    return False


def configured_inputs(module_dir: Path, cfg: dict, shard: dict, present: list[str]) -> list[str]:
    peers = []
    patterns = cfg.get("peer_glob") or []
    if isinstance(patterns, str):
        patterns = [patterns]
    for pattern in patterns:
        peers.extend(rel(p) for p in sorted(module_dir.glob(str(pattern)))
                     if p.is_file() and not omit_waived_step(module_dir, p))
    inputs = present + list(shard.get("inputs") or []) + peers
    return list(dict.fromkeys(str(resolve_input(module_dir, p).resolve()) for p in inputs))


def cross_step_groups(module_dir: Path, inputs: list[str]) -> tuple[dict[str, set[str]], str]:
    """读取已登记的跨步骤分组；无法确认时返回空分组。"""
    runtime = module_dir / "blueprint" / "runtime"
    result = runtime / "cross_step_result.md"
    manifest = runtime / "run_manifest.yaml"
    start = module_dir / "runtime" / "stage_runs" / "blueprint.start.json"
    try:
        doc = read_yaml(manifest)
        run = str(read_json(start).get("run_id") or "")
        artifacts = doc.get("artifacts") or {}
        if not run or str((doc.get("meta") or {}).get("run_id") or "") != run:
            return {}, "跨步骤运行标识缺失或不匹配"
        text = read_text(result)
        blocks = re.findall(r"```json\s*\n(.*?)\n```", text, re.S | re.I)
        data = json.loads(blocks[-1]) if blocks else {}
        if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("files"), list) or not isinstance(data.get("groups"), list):
            return {}, "跨步骤结果缺结构化分组"
        paths = [Path(x).resolve() for x in inputs]
        steps = {p for p in paths if p.name.startswith("dd_step_") and p.suffix == ".md"}
        declared = [(module_dir / x).resolve() for x in data["files"] if isinstance(x, str)]
        if len(declared) != len(data["files"]) or len(set(declared)) != len(declared) or set(declared) != steps:
            return {}, "跨步骤文件清单不完整"
        recorded = {}
        for raw, expected in artifacts.items():
            p = Path(raw)
            candidates = [p] if p.is_absolute() else [workspace_root() / p, ROOT / p, module_dir / p]
            found = False
            for candidate in candidates:
                if candidate.is_file():
                    recorded[candidate.resolve()] = str(expected)
                    found = True
                    break
            if not found:
                return {}, "跨步骤登记输入缺失"
        if recorded.get(result.resolve()) != content_hash(result):
            return {}, "跨步骤结果未登记或已变更"
        # Step 内容允许在返修期间变化；其余已登记输入变化时不再复用分组。
        for p in steps:
            if not p.is_file() or p not in recorded:
                return {}, "跨步骤输入未登记"
        shared_inputs = [p for p in paths if p not in steps]
        if any(not (all(child.resolve() in recorded for child in p.rglob("*") if child.is_file())
                    if p.is_dir() else p in recorded) for p in shared_inputs):
            return {}, "跨步骤共享输入未登记"
        for p, expected in recorded.items():
            if p not in steps and content_hash(p) != expected:
                return {}, "跨步骤共享输入已变更"
        graph = {str(p): {str(p)} for p in steps}
        for group in data["groups"]:
            if not isinstance(group, list) or len(group) < 2 or not all(isinstance(x, str) for x in group):
                return {}, "跨步骤分组格式错误"
            members = {(module_dir / x).resolve() for x in group}
            if len(members) != len(group) or any(p not in paths for p in members) or not members.intersection(steps) or (members - steps and not (members - steps).issubset(recorded)):
                return {}, "跨步骤分组引用未知文件"
            for p in members:
                graph.setdefault(str(p), {str(p)}).update(str(q) for q in members)
        for start_path in list(graph):
            visited = set()
            pending = [start_path]
            while pending:
                item = pending.pop()
                if item in visited:
                    continue
                visited.add(item)
                pending.extend(graph.get(item, set()) - visited)
            graph[start_path] = visited
        return graph, ""
    except (OSError, ValueError, TypeError, yaml.YAMLError):
        return {}, "跨步骤结果无法读取"


def tracked_analysis_inputs(module_dir: Path, cfg: dict, inputs: list[str], subject: list[str], graph: dict[str, set[str]]) -> list[str]:
    if not cfg.get("track_all_inputs"):
        return []
    if not graph or len(subject) != 1:
        return inputs
    target = str(resolve_input(module_dir, subject[0]).resolve())
    if target not in graph or not Path(target).name.startswith("dd_step_"):
        return inputs
    return [raw for raw in inputs if not Path(raw).name.startswith("dd_step_") or str(Path(raw).resolve()) in graph[target]]


def dependencies_current(module_dir: Path, deps: list[str], checklist: list[str], stored: str) -> bool:
    """仅按已记录内容哈希判断依赖是否变化。"""
    return bool(stored) and str(stored) == dependency_input_hash(module_dir, deps, checklist)


def declared_dependency_issues(module_dir: Path, data: dict, inputs: list[str]) -> list[str]:
    """仅校验 Agent 已声明的依赖路径；不推断语义或补造依赖。"""
    if "dependency_files" not in data:
        return []
    declared = data["dependency_files"]
    if not isinstance(declared, list):
        return ["dependency_files 必须是列表"]
    allowed = [resolve_input(module_dir, str(path)).resolve() for path in inputs]
    issues = []
    for raw in declared:
        if not isinstance(raw, str) or not raw.strip():
            issues.append("dependency_files 路径为空或类型错误")
            continue
        path = resolve_input(module_dir, raw)
        resolved = path.resolve()
        inside = any(resolved == item or (item.is_dir() and item in resolved.parents) for item in allowed)
        if not inside:
            issues.append("dependency_files 不在本片 inputs：%s" % raw)
        elif path.is_dir():
            continue
        elif not path.is_file():
            issues.append("dependency_files 文件不存在：%s" % raw)
    return issues


def dependency_region_issues(module_dir: Path, data: dict, inputs: list[str], *, check_content: bool = True) -> list[str]:
    regions = data.get("dependency_regions", [])
    if not isinstance(regions, list):
        return ["dependency_regions 必须是列表"]
    allowed = [resolve_input(module_dir, str(raw)).resolve() for raw in inputs]
    issues = []
    for item in regions:
        if not isinstance(item, dict) or any(not isinstance(item.get(k), str) or not item[k].strip() for k in ("file", "relation", "text")):
            issues.append("依赖片段缺文件、关系或原文")
            continue
        path = resolve_input(module_dir, item["file"]).resolve()
        if not path.is_file() or not any(path == p or (p.is_dir() and p in path.parents) for p in allowed):
            issues.append("依赖片段文件不在输入或不存在：%s" % item["file"])
        elif check_content:
            lines = read_text(path).splitlines()
            selected = item["text"].splitlines()
            matches = sum(lines[i:i + len(selected)] == selected for i in range(len(lines) - len(selected) + 1))
            if not selected or matches != 1:
                issues.append("依赖片段原文不存在或不唯一：%s" % item["file"])
    return issues


def required_dependency_issues(module_dir: Path, data: dict, unit: dict) -> list[str]:
    if unit.get("dependency_scope") != "declared":
        return []
    declared = data.get("dependency_files")
    if not isinstance(declared, list) or not declared:
        return ["缺实际依赖清单"]
    paths = {resolve_input(module_dir, raw).resolve() for raw in declared if isinstance(raw, str) and raw.strip()}
    if any(resolve_input(module_dir, raw).resolve() not in paths for raw in unit.get("shard_inputs") or []):
        return ["实际依赖清单缺本分片输入"]
    return []



def deps_not_newer(module_dir: Path, out_path: Path, deps: list[str]) -> bool:
    """分片产物比它依赖的文件都新 = 结论仍代表当前输入，避免 evidence 抖动重复归档。"""
    try:
        out_m = out_path.stat().st_mtime
    except OSError:
        return False
    for raw in deps:
        p = resolve_input(module_dir, raw)
        if p.is_file() and p.stat().st_mtime > out_m + 1:
            return False
    return True


def hash_matches(module_dir: Path, inputs: list[str], checklist: list[str], stored: str) -> bool:
    return str(stored or "") in accepted_hashes(module_dir, inputs, checklist)


HASH_VERSION = 2


def shard_hash_matches(
    module_dir: Path,
    subject: list[str],
    inputs: list[str],
    checklist: list[str],
    stored: str,
    legacy: bool = False,
) -> bool:
    """分片失效只看本片 subject（shard_inputs）。

    * 默认只算 subject：context 变更不再触发整片重跑，也不再每片重复哈希 500KB context。
    * `legacy=True` 仅用于旧 units.yaml（没有 hash_version）：兼容历史按全量 inputs 落的 hash。
    """
    stored = str(stored or "")
    if not stored:
        return False
    if stored in accepted_hashes(module_dir, subject, checklist):
        return True
    if not legacy:
        return False
    return stored in accepted_hashes(module_dir, inputs, checklist)


def restore_archived_shard(
    shards_dir: Path,
    sid: str,
    module_dir: Path,
    subject: list[str],
    inputs: list[str],
    checklist: list[str],
    legacy: bool = False,
) -> dict:
    """输入回到旧版时，从 _stale 恢复同 subject 快照；deps 由调用方按恢复后的证据重算。"""
    stale_dir = shards_dir / "_stale"
    if not stale_dir.is_dir():
        return {}
    for path in sorted(stale_dir.glob("%s*.json" % sid)):
        try:
            data = read_analysis_json(path)
        except (OSError, ValueError):
            continue
        if not data or str(data.get("shard") or "") != sid:
            continue
        if not shard_hash_matches(module_dir, subject, inputs, checklist,
                                  data.get("inputs_hash"), legacy=legacy):
            continue
        if data.get("dependency_files") or data.get("findings") or data.get("checked_files"):
            # 旧分片没有可独立验证的依赖快照时，不因主体相同恢复跨文件结论。
            continue
        target = shards_dir / ("%s.json" % sid)
        try:
            with target.open("xb") as stream:
                stream.write(path.read_bytes())
        except FileExistsError:
            return {}
        return data
    return {}


def latest_archived_shard(shards_dir: Path, sid: str) -> Path | None:
    """结果文件已经不在时，仍指向上一轮归档，避免被当成首次整篇分析。"""
    stale_dir = shards_dir / "_stale"
    if not stale_dir.is_dir():
        return None
    pattern = re.compile(r"^%s(?:\.\d+)?\.json$" % re.escape(sid))
    found = [path for path in stale_dir.iterdir() if path.is_file() and pattern.match(path.name)]
    if not found:
        return None
    return max(found, key=lambda path: path.stat().st_mtime)


def archive_stale_shard(path: Path, shards_dir: Path) -> Path:
    """独占创建旧结果副本；主 Agent 顺序提交，外部编辑仅作尽力冲突检测。"""
    stale_dir = shards_dir / "_stale"
    stale_dir.mkdir(parents=True, exist_ok=True)
    data = path.read_bytes()
    index = 0
    while True:
        name = path.name if not index else "%s.%d%s" % (path.stem, index, path.suffix)
        target = stale_dir / name
        try:
            with target.open("xb") as stream:
                stream.write(data)
            return target
        except FileExistsError:
            index += 1


def remove_unchanged(path: Path, expected: bytes) -> None:
    """只移除提交前仍与已备份内容相同的文件；外部编辑冲突须人工处理。"""
    if path.read_bytes() != expected:
        raise ValueError("分片在提交期间变化，保留文件：%s" % path)
    path.unlink()


def merge_targeted_review(previous: dict, plan: dict, review: dict, current_hash: str) -> dict:
    """仅转写已确认的复核结论；未点名的旧结论原样保留。"""
    if not isinstance(plan.get("scope"), str) or not plan["scope"].strip():
        raise ValueError("缺定点复核范围")
    if not any(plan.get(key) for key in ("finding_indexes", "unknown_indexes", "region_indexes", "dependency_file_indexes")) and plan.get("impact_confirmed") is not True:
        raise ValueError("空复核清单缺受影响功能确认")
    result = copy.deepcopy(previous)
    for name, decision_key, index_key in (("findings", "finding_decisions", "finding_indexes"),
                                           ("unknowns", "unknown_decisions", "unknown_indexes")):
        old = previous.get(name)
        indexes = plan.get(index_key)
        decisions = review.get(decision_key)
        if not isinstance(old, list) or not isinstance(indexes, list) or not isinstance(decisions, list):
            raise ValueError("复核清单或决定格式错误：%s" % name)
        if any(type(i) is not int or i < 0 or i >= len(old) for i in indexes) or len(set(indexes)) != len(indexes):
            raise ValueError("复核索引无效：%s" % name)
        by_index = {}
        for decision in decisions:
            if not isinstance(decision, dict) or type(decision.get("index")) is not int:
                raise ValueError("复核决定缺索引：%s" % name)
            i = decision["index"]
            if i in by_index or i not in indexes or decision.get("status") not in ("resolved", "retained", "updated"):
                raise ValueError("复核决定重复或越界：%s" % name)
            if not isinstance(decision.get("evidence"), str) or not decision["evidence"].strip():
                raise ValueError("复核决定缺依据：%s" % name)
            if decision["status"] == "updated" and not isinstance(decision.get("item"), dict):
                raise ValueError("复核更新缺结果：%s" % name)
            if name == "findings" and decision["status"] == "updated" and decision["item"].get("evidence") != decision["evidence"]:
                raise ValueError("更新问题依据与复核依据不一致")
            by_index[i] = decision
        if set(by_index) != set(indexes):
            raise ValueError("复核决定未覆盖：%s" % name)
        result[name] = [copy.deepcopy(by_index[i]["item"] if i in by_index and by_index[i]["status"] == "updated" else item)
                        for i, item in enumerate(old)
                        if i not in by_index or by_index[i]["status"] != "resolved"]
        if name == "unknowns" and previous.get("stage") == "blueprint":
            revision = hashlib.sha256((str(plan.get("previous_sha256") or "") + "\0" +
                                       str(review.get("plan_sha256") or "")).encode("utf-8")).hexdigest()
            pos = 0
            for i in range(len(old)):
                if i in by_index and by_index[i]["status"] == "resolved":
                    continue
                if i in by_index:
                    result[name][pos]["review_revision"] = revision
                pos += 1
        if name == "findings":
            pos = 0
            for i in range(len(old)):
                if i in by_index and by_index[i]["status"] == "resolved":
                    continue
                if i in by_index and by_index[i]["status"] == "retained":
                    result[name][pos]["evidence"] = by_index[i]["evidence"]
                pos += 1
    new_findings = review.get("new_findings", [])
    if not isinstance(new_findings, list) or any(not isinstance(item, dict) for item in new_findings):
        raise ValueError("新增发现格式错误")
    result["findings"].extend(copy.deepcopy(new_findings))
    for key in ("dependency_files", "checked_files"):
        additions = review.get(key, [])
        if not isinstance(additions, list) or any(not isinstance(item, str) or not item.strip() for item in additions):
            raise ValueError("复核依赖格式错误：%s" % key)
        result[key] = list(dict.fromkeys((previous.get(key) or []) + additions))
    old_files = previous.get("dependency_files", [])
    file_indexes = plan.get("dependency_file_indexes", [])
    file_decisions = review.get("dependency_file_decisions", [])
    if not isinstance(old_files, list) or not isinstance(file_indexes, list) or not isinstance(file_decisions, list):
        raise ValueError("复核文件依赖格式错误")
    if any(type(i) is not int or i < 0 or i >= len(old_files) for i in file_indexes) or len(set(file_indexes)) != len(file_indexes):
        raise ValueError("复核文件依赖索引无效")
    removed = set()
    for decision in file_decisions:
        if not isinstance(decision, dict) or type(decision.get("index")) is not int or decision["index"] in removed or decision["index"] not in file_indexes:
            raise ValueError("复核文件依赖决定无效")
        if decision.get("status") != "removed" or not isinstance(decision.get("evidence"), str) or not decision["evidence"].strip():
            raise ValueError("复核文件依赖缺删除决定或依据")
        removed.add(decision["index"])
    if removed != set(file_indexes):
        raise ValueError("复核文件依赖决定未覆盖")
    removed_files = {old_files[i] for i in removed}
    result["dependency_files"] = [raw for raw in result["dependency_files"] if raw not in removed_files]
    old_regions = previous.get("dependency_regions", [])
    replacements = review.get("region_decisions", [])
    region_indexes = plan.get("region_indexes", [])
    if not isinstance(old_regions, list) or not isinstance(replacements, list) or not isinstance(region_indexes, list):
        raise ValueError("复核片段格式错误")
    if any(type(i) is not int or i < 0 or i >= len(old_regions) for i in region_indexes) or len(set(region_indexes)) != len(region_indexes):
        raise ValueError("复核片段计划索引无效")
    region_map = {}
    for decision in replacements:
        if not isinstance(decision, dict) or type(decision.get("index")) is not int or decision["index"] in region_map or decision["index"] not in region_indexes:
            raise ValueError("复核片段索引无效")
        if decision.get("status") not in ("removed", "updated") or not isinstance(decision.get("evidence"), str) or not decision["evidence"].strip():
            raise ValueError("复核片段决定缺状态或依据")
        if decision["status"] == "updated" and not isinstance(decision.get("item"), dict):
            raise ValueError("复核片段更新缺结果")
        region_map[decision["index"]] = decision
    if set(region_map) != set(region_indexes):
        raise ValueError("复核片段决定未覆盖")
    result["dependency_regions"] = [copy.deepcopy(region_map[i]["item"] if i in region_map and region_map[i]["status"] == "updated" else item)
                                    for i, item in enumerate(old_regions)
                                    if i not in region_map or region_map[i]["status"] != "removed"]
    additions = review.get("dependency_regions", [])
    if not isinstance(additions, list) or any(not isinstance(item, dict) for item in additions):
        raise ValueError("新增依赖片段格式错误")
    result["dependency_regions"].extend(copy.deepcopy(additions))
    result["inputs_hash"] = current_hash
    return result


def finding_evidence_anchors(module_dir: Path, data: dict) -> list[dict]:
    anchors = []
    for finding in data.get("findings") or []:
        evidence = str(finding.get("evidence") or "") if isinstance(finding, dict) else ""
        match = re.fullmatch(r"(.+):(\d+)", evidence)
        text = ""
        if match:
            path = resolve_input(module_dir, match.group(1))
            if path.is_file():
                lines = read_text(path).splitlines()
                line = int(match.group(2))
                if 1 <= line <= len(lines):
                    text = lines[line - 1]
        anchors.append({"evidence": evidence, "text": text})
    return anchors


def unreviewed_evidence_issues(module_dir: Path, previous: dict, indexes: list, anchors: list) -> list[str]:
    issues = []
    for i, finding in enumerate(previous.get("findings") or []):
        if i in indexes:
            continue
        evidence = str(finding.get("evidence") or "") if isinstance(finding, dict) else ""
        match = re.fullmatch(r"(.+):(\d+)", evidence)
        if not match:
            issues.append("旧问题 %d 的依据无法定位，须定点复核" % i)
            continue
        path = resolve_input(module_dir, match.group(1))
        lines = read_text(path).splitlines() if path.is_file() else []
        line = int(match.group(2))
        anchor = anchors[i] if i < len(anchors) and isinstance(anchors[i], dict) else {}
        if anchor.get("evidence") != evidence or not anchor.get("text") or not 1 <= line <= len(lines) or lines[line - 1] != anchor["text"]:
            issues.append("旧问题 %d 的依据已漂移或缺快照，须定点复核" % i)
    return issues


def is_generated_source(relative: Path, game_dir: Path | None) -> bool:
    """协议后缀或玩法 version 目录直属 cpp；名称大小写不敏感。"""
    if relative.name.lower().endswith((".pb.h", ".pb.cc")):
        return True
    return bool(game_dir and relative.suffix.lower() == ".cpp" and
                tuple(part.lower() for part in relative.parent.parts) ==
                tuple(part.lower() for part in (game_dir / "version").parts))


def partition_source_files(code_root: str, series: str, game: str = "") -> tuple[list[str], set[str]]:
    if not code_root or not series:
        return [], set()
    root = Path(code_root).resolve()
    series_dir = (layout_path(root, "series_dir", series=series) or (root / "src" / ("game_%s" % series))).resolve()
    if not series_dir.is_dir() or not series_dir.is_relative_to(root):
        return [], set()
    game_path = layout_path(root, "game_dir", series=series, game=game) if game else None
    if game and game_path is None:
        game_path = series_dir / (game + "_server")
    game_path = game_path.resolve() if game_path else None
    game_relative = game_path.relative_to(root) if game_path and game_path.is_relative_to(series_dir) else None
    sources = []
    generated = set()
    for path in sorted(series_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in (".h", ".hpp", ".cpp", ".cc"):
            continue
        target = path.resolve()
        if not target.is_relative_to(series_dir):
            continue
        if is_generated_source(target.relative_to(root), game_relative):
            generated.add(str(target))
        else:
            sources.append(str(target))
    return sources, generated


def source_files(code_root: str, series: str, game: str = "") -> list[str]:
    return partition_source_files(code_root, series, game)[0]


def generated_source_files(code_root: str, series: str, game: str = "") -> set[str]:
    return partition_source_files(code_root, series, game)[1]


def build_shards(module_dir: Path, cfg: dict) -> list[dict]:
    spec = cfg.get("shards") or {}
    kind = spec.get("kind")
    shards: list[dict] = []
    if kind == "files":
        source = module_dir / str(spec.get("source") or "")
        pattern = str(spec.get("glob") or "*.md")
        used_ids = set()
        for path in sorted(source.glob(pattern)):
            if path.is_file() and not omit_waived_step(module_dir, path):
                sid = path.stem
                if sid in used_ids:
                    raise SystemExit("FAIL 分片文件名重复：%s" % sid)
                used_ids.add(sid)
                shards.append({"id": sid, "title": sid, "inputs": [rel(path)]})
    elif kind == "catalog":
        stage_dir = str(cfg.get("stage_dir") or "")
        if not stage_dir:
            raise SystemExit("FAIL 分片配置缺 stage_dir")
        seen_ids = set()
        for source in spec.get("sources") or []:
            skill_dir = Path(str(source.get("skill_dir") or ""))
            if not skill_dir.is_absolute():
                skill_dir = ROOT / skill_dir
            catalog_path = resolve_skill_yaml(skill_dir, str(source.get("yaml") or ""))
            if not catalog_path.is_file():
                raise SystemExit("FAIL 分片目录配置不存在：%s" % catalog_path)
            doc = read_yaml(catalog_path)
            rows = doc.get("modules") or []
            if source.get("output_key"):
                rows = [{"type": source.get("id"), "output": doc.get(source["output_key"])}]
            for item in rows:
                if not isinstance(item, dict):
                    continue
                raw_output = item.get("output")
                values = raw_output if isinstance(raw_output, list) else [raw_output]
                values = [str(value) for value in values if isinstance(value, str) and value]
                paths = ["%s/%s" % (stage_dir, value.lstrip("/")) for value in values if "<" not in value]
                if any(Path(path).is_absolute() or ".." in Path(path).parts for path in paths):
                    raise SystemExit("FAIL 分片输出路径越界：%s" % catalog_path)
                if values and not paths:
                    paths = ["%s/%s" % (stage_dir, value.split("<", 1)[0].rstrip("/"))
                             for value in values if "/" in value.split("<", 1)[0]]
                if not paths:
                    raise SystemExit("FAIL 分片目录缺可解析输出：%s" % catalog_path)
                sid = str(item.get("type") or "").strip()
                if not sid:
                    raise SystemExit("FAIL 分片目录缺 type：%s" % catalog_path)
                if sid in seen_ids:
                    raise SystemExit("FAIL 分片 type 重复：%s" % sid)
                seen_ids.add(sid)
                shards.append({"id": sid, "title": sid, "inputs": paths, "required": paths})
        peers = []
        patterns = cfg.get("peer_glob") or []
        if isinstance(patterns, str):
            patterns = [patterns]
        for pattern in patterns:
            peers.extend(rel(path) for path in sorted(module_dir.glob(str(pattern)))
                         if path.is_file() and not omit_waived_step(module_dir, path))
        if cfg.get("dependency_scope") != "declared":
            for shard in shards:
                shard["inputs"] = list(dict.fromkeys(shard["inputs"] + peers))
    elif kind == "modules":
        for item in spec.get("modules") or []:
            files = [module_dir / str(f) for f in (item.get("files") or [])]
            files = [f for f in files if f.exists()]
            if files:
                shards.append({
                    "id": str(item.get("id") or ""),
                    "title": str(item.get("title") or item.get("id") or ""),
                    "inputs": [rel(f) for f in files],
                })
    else:
        raise SystemExit("FAIL stages.yaml 缺合法 shards.kind（files|modules）")
    return shards


def required_shard_issues(module_dir: Path, shards: list[dict]) -> list[str]:
    issues = []
    for shard in shards:
        for raw in shard.get("required") or []:
            path = module_dir / raw
            if not path.exists() or (path.is_file() and path.stat().st_size == 0) or (path.is_dir() and not any(path.iterdir())):
                issues.append("缺分片必需输入：%s" % raw)
    return issues


def code_root(module_dir: Path, explicit: str) -> str:
    explicit = str(explicit or "").strip()
    if explicit:
        p = Path(explicit)
        return str(p if p.is_absolute() else resolve_workspace_path(explicit))
    change = module_dir / "change.yaml"
    info = read_yaml(change if change.is_file() else CHANGE).get("project_info") or {}
    raw = str(info.get("server_code_root") or "").strip()
    if not raw:
        return ""
    p = Path(raw)
    return str(p if p.is_absolute() else resolve_workspace_path(raw))


def expand_layers(cfg: dict, shard_ids: list[str]) -> tuple[list[dict], dict[str, dict], set[str], list[str]]:
    layers_cfg = cfg.get("layers") or []
    layers: list[dict] = []
    layout: dict[str, dict] = {}
    unmatched: list[str] = []
    core: set[str] = {str(x) for x in (cfg.get("core_shards") or [])}
    for idx, raw in enumerate(layers_cfg):
        if not isinstance(raw, dict):
            continue
        lid = str(raw.get("id") or "layer-%d" % (idx + 1))
        patterns = [str(x) for x in (raw.get("shards") or [])]
        matched = [
            sid for sid in shard_ids
            if any(fnmatch.fnmatch(sid, pat) for pat in patterns)
        ]
        for pat in patterns:
            if not any(fnmatch.fnmatch(sid, pat) for sid in shard_ids):
                unmatched.append("%s:%s" % (lid, pat))
        for sid in matched:
            layout.setdefault(sid, {"layer": lid, "wave": idx})
        if lid == "core":
            core.update(matched)
        layers.append({
            "id": lid,
            "wave": idx,
            "shards": matched,
            "depends_on": [str(x) for x in (raw.get("depends_on") or [])],
        })
    fallback_wave = len(layers)
    for sid in shard_ids:
        layout.setdefault(sid, {"layer": "", "wave": fallback_wave})
    return layers, layout, core, unmatched


def _core_contract_changed(module_dir: Path, core_ids: set[str], old_by_id: dict, checklist: list[str]) -> bool:
    for sid in core_ids:
        old = old_by_id.get(sid) or {}
        subject = list(old.get("shard_inputs") or [])
        if not subject or not old.get("inputs_hash"):
            continue
        if inputs_hash(module_dir, subject, checklist) != str(old.get("inputs_hash")):
            return True
    return False


def prepare(args) -> int:
    module_dir = resolve_module_dir(args.module_dir)
    if not module_dir.is_dir():
        print("FAIL 模块目录不存在：%s" % module_dir)
        return 2
    cfg = load_stage(args.stage, Path(args.config))
    code_root_value = code_root(module_dir, args.code_root) if cfg.get("code") else ""
    if cfg.get("code") and str(args.scope or "full") == "full" and not code_root_value:
        print("FAIL 缺源码根 code_root：请传入 --code-root 或配置 project_info.server_code_root")
        return 2
    try:
        identity = analysis_identity(module_dir)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        print("FAIL 身份无法读取：%s" % exc)
        return 1
    missing_required = missing_declared_inputs(module_dir, cfg)
    if missing_required:
        print("FAIL 缺必需分析输入：" + ", ".join(missing_required))
        return 2
    layer_cfg_path = resolve_layer_config(args)
    if layer_cfg_path and not layer_cfg_path.is_file() and str(getattr(args, "layer_config", "") or "").strip():
        print("[WARN] layer-config 不存在：%s，按平铺执行" % layer_cfg_path, flush=True)
    if layer_cfg_path and layer_cfg_path.is_file():
        overlay = read_yaml(layer_cfg_path)
        for key in ("layers", "core_shards", "invalidate"):
            if key in overlay:
                cfg[key] = overlay[key]
    paths = stage_paths(module_dir, cfg, getattr(args, "analysis_dir", ""))
    old_units = {}
    if paths["units"].is_file():
        old_units = analysis_units(paths, args.stage, code=bool(cfg.get("code")), args=args)
        if old_units is None:
            return 1
        if cfg.get("code") and old_units["scope"] != str(args.scope or "full"):
            print("FAIL scope 已变化（%s → %s），不能复用旧分片；须重新分析，保留原结果" %
                  (old_units["scope"], args.scope or "full"))
            return 1
    elif cfg.get("code") and (any(path.name != "_template.json" for path in paths["shards"].glob("*.json")) or
          any((paths["shards"] / "_stale").glob("*.json"))):
        print("FAIL 旧分片缺 scope 清单，不能确认范围；须重新分析，保留原结果")
        return 1
    shards = build_shards(module_dir, cfg)
    if cfg.get("code"):
        current_ids = {str(shard["id"]) for shard in shards}
        orphaned = [path for path in sorted_shard_paths(paths["shards"].glob("*.json"))
                    if path.name != "_template.json" and path.stem not in current_ids]
        if orphaned:
            print("FAIL 旧分片不在当前清单，已保留原文件；须先核实并受控迁移：%s" %
                  ", ".join(str(path) for path in orphaned))
            return 1
    missing_shards = required_shard_issues(module_dir, shards)
    if missing_shards:
        print("FAIL " + "；".join(missing_shards))
        return 2
    for path in sorted_shard_paths(paths["shards"].glob("*.json")):
        if path.name == "_template.json":
            continue
        try:
            data = read_analysis_json(path)
            if not isinstance(data, dict):
                raise ValueError("JSON 顶层必须是对象")
        except (OSError, ValueError) as exc:
            print("FAIL 分片 JSON 无法读取：%s；%s" % (path, exc))
            return 1
    try:
        units_before = paths["units"].read_bytes() if paths["units"].is_file() else None
    except OSError as exc:
        print("FAIL 无法读取分片清单：%s" % exc)
        return 1
    if not shards:
        print("FAIL 没有可分析的分片：%s/%s" % (cfg.get("shards", {}).get("source", ""), cfg.get("shards", {}).get("glob", "")))
        return 2
    shard_ids = [str(s.get("id")) for s in shards]
    if args.stage == "blueprint" and not cfg.get("layers"):
        cfg["layers"], cfg["core_shards"] = design_layers(shard_ids)
        cfg.setdefault("invalidate", {"mode": "self_plus_core"})
    layers, shard_layout, core_set, layer_unmatched = expand_layers(cfg, shard_ids)
    for item in layer_unmatched:
        print("[WARN] layer 配置未匹配到分片：%s" % item, flush=True)
    for sid in sorted(core_set - set(shard_ids)):
        print("[WARN] core_shards 指向不存在的分片：%s" % sid, flush=True)
    invalidate_mode = str((cfg.get("invalidate") or {}).get("mode") or "self_plus_core")
    if invalidate_mode != "self_plus_core":
        print("[WARN] invalidate.mode=%s 未实现，按 self_plus_core 执行" % invalidate_mode, flush=True)
        invalidate_mode = "self_plus_core"

    paths["shards"].mkdir(parents=True, exist_ok=True)
    old_by_id = {str(s.get("id")): s for s in (old_units.get("shards") or []) if isinstance(s, dict)}
    stale: list[str] = []
    kept: list[str] = []
    source_reviews: list[str] = []
    archived_sources = []

    present, missing = context_inputs(module_dir, cfg)
    lookup_paths = [str(raw) for raw in _cfg_search(cfg)
                    if resolve_input(module_dir, raw).exists()]
    checklist = list(cfg.get("checklist") or [])
    graph, graph_reason = ({}, "")
    declared_scope = cfg.get("dependency_scope") == "declared"
    if declared_scope and args.stage in ("contract", "blueprint"):
        for shard in shards:
            path = paths["shards"] / (shard["id"] + ".json")
            old = old_by_id.get(shard["id"])
            if not path.is_file() or not old:
                continue
            data, errors = shard_structure_issues(module_dir, path, old, args.stage, checklist)
            formatting = [error for error in errors if not any(marker in error for marker in
                          ("输入已变更", "inputs_hash 不一致", "依赖片段原文不存在或不唯一"))]
            if formatting:
                print("FAIL 分片格式未通过，保留原结果并先执行 check-shards 修格式：%s；%s" % (shard["id"], "；".join(formatting)))
                return 1
            if (args.stage == "blueprint" and not old.get("result_sha256") and
                    (data.get("findings") or data.get("unknowns")) and
                    current_inputs_hash(module_dir, old, checklist) != str(old.get("inputs_hash") or "")):
                print("FAIL 主体已变化且旧结果缺绑定快照，保留原文件：%s" % path)
                return 1
    if args.stage == "blueprint" and cfg.get("track_all_inputs") and not declared_scope and shards and not missing:
        graph, graph_reason = cross_step_groups(module_dir, configured_inputs(module_dir, cfg, shards[0], present))
        if graph_reason:
            print("[WARN] %s；按全部输入复检" % graph_reason)
    peers = stage_peer_files(module_dir, cfg)
    shared_hash = inputs_hash(module_dir, present, checklist) if args.stage == "contract" else ""
    shared_unchanged = args.stage != "contract" or declared_scope or old_units.get("shared_context_hash") == shared_hash
    series = identity["logic_series"]
    game = identity["logic_game"]
    is_code_full = bool(cfg.get("code")) and str(args.scope or "full") == "full"
    current_src_files = source_files(code_root_value, series, game) if code_root_value else []
    current_src_hash = source_hash(current_src_files) if code_root_value else ""
    prior_src_hash = str((old_units or {}).get("source_hash") or "")
    # 代级源码快照：有上一代就沿用旧值，不在 prepare 里刷新掩盖未复核；只有全新一轮才落当前值。
    units_source_hash = prior_src_hash if (is_code_full and _SOURCE_HASH_RE.fullmatch(prior_src_hash)) else current_src_hash
    prior_src_files = list((old_units or {}).get("source_files") or [])
    current_source_set = {norm_path(x) for x in current_src_files}
    prior_source_set = {norm_path(x) for x in prior_src_files}
    # 新增源码或“无人归属”的源码被删除 → 无法映射到分片，保守要求逐片复核。
    global_source_review = False
    if is_code_full and old_units:
        prior_owned: set[str] = set()
        for row in (old_units.get("shards") or []):
            if isinstance(row, dict):
                snap = stored_source_snapshot(row)
                if snap is not None:
                    prior_owned.update(snap)
        if (current_source_set - prior_source_set) or ((prior_source_set - current_source_set) - prior_owned):
            global_source_review = True
    units = {
        "version": 1,
        # 2 = 分片失效只看 shard_inputs；旧 units 没有该字段，走 legacy 兼容分支
        "hash_version": HASH_VERSION,
        "stage": args.stage,
        "module": identity["game_id"] or module_dir.name,
        "identity": identity,
        "module_dir": str(module_dir),
        "stage_dir": str(paths["stage_dir"]),
        "analysis_dir": str(paths["analysis"]),
        "scope": str(args.scope or "full"),
        "code_root": code_root_value,
        "series": series,
        "game": game,
        "source_files": current_src_files,
        "source_hash": units_source_hash,
        "high_risk_only": bool(cfg.get("high_risk_only")),
        "context": present,
        "lookup_paths": lookup_paths,
        "shared_context_hash": shared_hash,
        "missing_context": missing,
        "checklist": checklist,
        "layers": layers,
        "invalidate": {"mode": invalidate_mode},
        "shards": [],
    }
    if old_units and "identity" not in old_units:
        units.pop("identity")
        print("[WARN] 旧清单没有身份快照；沿用旧兼容行为，不能证明原始身份")
    core_changed = _core_contract_changed(module_dir, core_set, old_by_id, checklist)
    for shard in shards:
        inputs = configured_inputs(module_dir, cfg, shard, present)
        subject = list(shard["inputs"])
        new_hash = inputs_hash(module_dir, subject, checklist)
        out_path = paths["shards"] / ("%s.json" % shard["id"])
        old = old_by_id.get(shard["id"]) or {}
        previous_output = str(old.get("previous_output") or "")
        if not out_path.is_file() and shared_unchanged and not cfg.get("track_all_inputs"):
            restored = restore_archived_shard(
                paths["shards"], shard["id"], module_dir, subject, inputs, checklist
            )
            if restored:
                old = restored
                old.pop("dependency_snapshot", None)
        tracked_inputs = [] if declared_scope else tracked_analysis_inputs(module_dir, cfg, inputs, subject, graph)
        deps = shard_dependencies(module_dir, out_path, subject, tracked_inputs,
                                  region_evidence=declared_scope and old.get("dependency_tracking_version") == 1,
                                  evidence_anchors=old.get("finding_evidence_anchors"),
                                  peer_files=peers)
        new_deps_hash = dependency_input_hash(module_dir, subject + tracked_inputs, checklist) if tracked_inputs else dependency_input_hash(module_dir, deps, checklist)
        old_snapshot = str(old.get("dependency_snapshot") or "")
        snapshot_ok = dependencies_current(module_dir, deps, checklist, old_snapshot)
        old_files = old.get("dependency_file_hashes")
        old_files_known = bool(old.get("dependency_changes_known"))
        if declared_scope and isinstance(old_files, dict) and old_files_known:
            current_files = dependency_file_hashes(module_dir, list(old_files))
            changed_files = sorted(path for path in old_files if old_files[path] != current_files[path])
        else:
            changed_files = []
        old_result = read_json(out_path) if out_path.is_file() else {}
        dependency_unit = {"dependency_scope": cfg.get("dependency_scope"), "shard_inputs": subject}
        valid_deps = not declared_scope or not (required_dependency_issues(module_dir, old_result, dependency_unit)
                                                    + declared_dependency_issues(module_dir, old_result, inputs)
                                                    + dependency_region_issues(module_dir, old_result, inputs))
        if declared_scope and old.get("dependency_scope") != "declared" and old_snapshot and valid_deps:
            old_deps = shard_dependencies(module_dir, out_path, subject, old.get("tracked_inputs") or [],
                                          peer_files=peers)
            if dependencies_current(module_dir, old_deps, checklist, old_snapshot):
                old_snapshot = dependency_input_hash(module_dir, deps, checklist)
                snapshot_ok = True
        subject_current = shard_hash_matches(
            module_dir, subject, inputs, checklist, old.get("inputs_hash"),
            legacy=int(old_units.get("hash_version") or 1) < HASH_VERSION,
        )
        # 声明依赖：跨文件变化只记 dependency_changes。整片作废会让复检重写结论，
        # 新结论又引用刚改过的文件，prepare 再整片打回，死循环。
        cross_file_only = declared_scope and subject_current and valid_deps and out_path.is_file() and bool(old)
        if declared_scope:
            # 声明依赖的阶段只看本片正文。共享 units/bindings 或路径写法变化不把全部片打成失效。
            base_reusable = bool(old) and out_path.is_file() and subject_current
        else:
            base_reusable = (
                shared_unchanged
                and bool(old)
                and (args.stage != "contract" or not declared_scope or old.get("dependency_scope") == "declared")
                and valid_deps
                and (not cfg.get("track_all_inputs") or set(old.get("inputs") or []) == set(inputs))
                and subject_current
                and (cross_file_only or (snapshot_ok if old_snapshot else
                     (not tracked_inputs and not old_result.get("dependency_files") and out_path.is_file()
                      and deps_not_newer(module_dir, out_path, deps))))
                and out_path.is_file()
                and not (core_changed and shard["id"] in core_set)
            )
        source_current = True
        old_source_snapshot: list[str] = []
        old_source_hash = ""
        if is_code_full and old:
            stored = stored_source_snapshot(old)
            if stored is None:
                old_source_snapshot = shard_source_subset(old, old_result, prior_source_set or current_source_set, code_root_value)
            else:
                old_source_snapshot = stored
            raw_hash = str(old.get("source_snapshot_hash") or "")
            old_source_hash = raw_hash if _SOURCE_HASH_RE.fullmatch(raw_hash) else ""
            if not old_source_hash:
                # 旧清单无片级快照：回退代级比较判定本片是否需复核
                source_current = bool(prior_src_hash) and prior_src_hash == current_src_hash
                if source_current:
                    old_source_hash = source_hash([p for p in old_source_snapshot if p in current_source_set])
            else:
                present = [p for p in old_source_snapshot if p in current_source_set]
                missing = [p for p in old_source_snapshot if p not in current_source_set]
                source_current = (not missing) and source_hash(present) == old_source_hash
            if global_source_review and out_path.is_file():
                source_current = False
        # 源码子集变但其余都还能复用时，保留旧分片结果供 targeted 复核源码；不归档、不删除、不刷新快照。
        source_review = is_code_full and bool(old) and out_path.is_file() and base_reusable and not source_current
        reusable = base_reusable and source_current
        if reusable:
            kept.append(shard["id"])
        elif source_review:
            stale.append(shard["id"])
            source_reviews.append(shard["id"])
        else:
            stale.append(shard["id"])
            if out_path.is_file():
                original = out_path.read_bytes()
                if old.get("result_sha256") and hashlib.sha256(original).hexdigest() != old["result_sha256"]:
                    print("FAIL 旧分片与分析快照不一致，保留原文件：%s" % out_path)
                    return 1
                try:
                    previous_output = str(archive_stale_shard(out_path, paths["shards"]).resolve())
                except OSError as exc:
                    print("FAIL 归档分片失败，保留原文件：%s" % exc)
                    return 1
                archived_sources.append((out_path, original))
            if not previous_output or not Path(previous_output).is_file():
                archived = latest_archived_shard(paths["shards"], shard["id"])
                if archived is not None:
                    previous_output = str(archived.resolve())
        if reusable:
            previous_output = retire_missing_stale_previous(previous_output, old, out_path)
        analysis_inputs_hash = str(old.get("analysis_inputs_hash") or "") if reusable else dependency_input_hash(module_dir, inputs, checklist)
        layout = shard_layout.get(shard["id"]) or {"layer": "", "wave": len(layers)}
        shard_row = {
            "id": shard["id"],
            "title": shard["title"],
            "layer": layout["layer"],
            "wave": layout["wave"],
            "shard_inputs": list(shard["inputs"]),
            "inputs": inputs,
            "tracked_inputs": tracked_inputs,
            "dependency_scope": cfg.get("dependency_scope", ""),
            "inputs_hash": new_hash,
            "deps_hash": new_deps_hash,
            "analysis_inputs_hash": analysis_inputs_hash,
            "dependency_snapshot": old_snapshot if reusable and old_snapshot else "",
            "dependency_file_hashes": old_files if isinstance(old_files, dict) else {},
            "dependency_changes": changed_files,
            "dependency_changes_known": old_files_known,
            "dependency_tracking_version": old.get("dependency_tracking_version", 0),
            "output": str(out_path.resolve()),
            "previous_output": previous_output if not reusable or (isinstance(old_result.get("targeted_receipt"), dict) and previous_output) else "",
            "finding_evidence_anchors": old.get("finding_evidence_anchors", []) if old else [],
            "result_sha256": old.get("result_sha256", ""),
            "checklist": checklist,
        }
        if is_code_full:
            shard_row["source_snapshot"] = old_source_snapshot if (reusable or source_review) else []
            shard_row["source_snapshot_hash"] = old_source_hash if (reusable or source_review) else ""
            shard_row["source_review"] = bool(source_review)
        units["shards"].append(shard_row)

    units["stale"] = stale
    units["kept"] = kept
    try:
        for path, original in archived_sources:
            if path.read_bytes() != original:
                raise ValueError("分片在提交期间变化，保留文件：%s" % path)
        current_units = paths["units"].read_bytes() if paths["units"].is_file() else None
        if current_units != units_before:
            raise ValueError("清单在提交期间变化，保留文件")
        new_units = yaml.safe_dump(units, allow_unicode=True, sort_keys=False).encode("utf-8")
        if new_units != current_units:
            invalidate_generation(paths)
        publish_analysis([(paths["units"], new_units)])
        for path, original in archived_sources:
            remove_unchanged(path, original)
    except (OSError, ValueError) as exc:
        print("FAIL prepare：%s" % exc)
        return 1
    template = {
        "shard": shards[0]["id"],
        "stage": args.stage,
        "inputs_hash": units["shards"][0]["inputs_hash"],
        "checked": checklist,
        "checked_files": [],
        "dependency_files": [units["shards"][0]["shard_inputs"][0]] if cfg.get("dependency_scope") == "declared" else [],
        "dependency_regions": [],
        "source_map": [{
            "file": "src/game_<series>/<game>_server/xxx.cpp",
            "status": "mapped|reuse|framework|generated|waiver",
            "dd_refs": ["blueprint/server/dd_data.md#Symbol"],
            "reuse_basis": "",
            "waiver": "",
        }],
        "unknowns": [{"item": "无法判定的口径", "disposition": "accepted|needs_input|not_applicable", "reason": "依据"}],
        "findings": [{
            "atom_id": "AT-ST-xxx-yyy",
            "kind": "design",
            "severity": "P1",
            "evidence": "blueprint/server/dd_data.md:42",
            "detail": "问题事实",
            "fixable": True,
            "suggest": "修复建议",
        }],
    }
    dump_json(paths["shards"] / "_template.json", template)

    lines = ["# 分析计划（%s）" % args.stage, "", "| # | 分片 | 输入数 | 输出 |", "| --- | --- | --- | --- |"]
    for idx, shard in enumerate(units["shards"], 1):
        lines.append("| %d | %s | %d | %s |" % (idx, cell(shard["id"]), len(shard["inputs"]), cell(shard["output"])))
    lines += [
        "",
        "## 派发",
        "",
        "- 每个分片派 1 个只读分析 Agent；每批最多 %d 个，超出分批。禁止调用 workflow 池化。"
        % (16 if args.stage == "brief" else 8),
        "- 每次派出前运行 `py -3 <技能包根>/scripts/common/tool-common-dispatch-budget.py take --module-dir run/<module> --stage <stage> --key analyst:<分片id> --limit 5`，非 0 即停。同一分片累计派出达到 5 次即停，本步失败。",
        "- 创建失败因为并发上限、且子 Agent 未启动时，运行同一脚本的 `release` 退回本次计数，结束本轮；下一轮再派剩余分片。",
        "- 派出后结束本轮，等子 Agent 完成通知；禁止 sleep、poll、反复 wait。",
        "- 派出后禁止 `send_message` 续聊，禁止 `Get-ChildItem` 轮询 shards 目录。回派必须新派干净子会话。",
        "- 累计 20 分钟该分片 output 仍不存在时，中断该子 Agent 后按同一标准 Prompt 新派 1 次；output 已存在但子 Agent 仍未返回时，中断并保留已落盘文件，由主流程核对该分片。",
        "- 子 Agent 返回后核对该分片 output 文件存在。缺失可重派，但同一分片累计派出不得超过 5 次。",
        "- 分析 Agent 只读本分片 `inputs`，禁止读取其它分片或其它 stages 文件。",
        "- Agent 只读 `inputs` 与 `code_root`（land-source）；只允许写本分片 `output`，禁止修改业务/上游/其它文件。",
        "- 输出固定写到 `output`，必须原样回填 `inputs_hash`，字段见 `shards/_template.json`。",
        "- `brief_locked` 必须覆盖 `checklist`；`unknowns` 必须逐项处置（accepted / needs_input / not_applicable + reason）。",
        "- 全部分片完成后先跑 `check-shards`，通过后再 `merge`；修复由阶段原修复链执行。",
    ]
    skill_root = stage_skill_root(args.stage)
    if skill_root:
        lines.append("- 查本阶段命令和说明只扫 `%s`，禁止扫其他阶段的 skill 目录。"
                     % skill_root.relative_to(ROOT).as_posix())
    if missing:
        lines += ["", "## 缺失上下文（只提示，不阻断）", ""] + ["- %s" % m for m in missing]
    paths["analysis"].mkdir(parents=True, exist_ok=True)
    (paths["analysis"] / "plan.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("OK prepare stage=%s shards=%d stale=%d kept=%d dir=%s" % (args.stage, len(units["shards"]), len(stale), len(kept), paths["analysis"]))
    if stale:
        print("STALE " + ",".join(stale))
    if source_reviews:
        print("SOURCE-REVIEW " + ",".join(source_reviews) + "（源码已变化：保留旧结果，须对源码走 targeted 或重新分析）")
    review = [sid for sid in stale if any(str(row.get("id") or "") == sid and str(row.get("previous_output") or "") for row in units["shards"])]
    if review:
        if args.stage == "brief":
            print("REVIEW " + ",".join(review) + "（按新指纹重写分片结果，禁止走 targeted）")
        else:
            print("REVIEW " + ",".join(review) + "（禁止整篇重写，走 targeted）")
    return 0


def normalize_evidence(raw: object) -> str:
    if isinstance(raw, list):
        return next((x for x in (normalize_evidence(item) for item in raw) if x != "未落"), "未落")
    text = str(raw or "").strip()
    if not text:
        return "未落"
    if EVIDENCE_RE.match(text):
        return text
    m = re.search(r"([^\s;；,，、（）()]+?:\d+)", text)
    if m:
        return m.group(1)
    m = re.search(r"([^\s;；,，、（）()]+?#[^\s;；,，、（）()]+)", text)
    if m:
        return m.group(1)
    return "未落"



def _norm_check(value: str) -> str:
    return re.sub(r"[\s，。；、,.;:：()（）\[\]【】]+", "", str(value or ""))


def normalize_shard_unknown(raw):
    if isinstance(raw, dict):
        item = str(raw.get("item") or raw.get("topic") or raw.get("id") or "").strip()
        disposition = str(raw.get("disposition") or "accepted").strip()
        if disposition not in ("accepted", "needs_input", "not_applicable"):
            disposition = "accepted"
        reason = str(raw.get("reason") or raw.get("detail") or raw.get("need") or "分析分片未给出原因").strip()
        result = {"item": item or "未命名待确认项", "disposition": disposition, "reason": reason}
        if "review_revision" in raw:
            result["review_revision"] = raw["review_revision"]
        if "evidence" in raw:
            result["evidence"] = raw["evidence"]
        return result
    return {"item": str(raw or "未命名待确认项"), "disposition": "accepted", "reason": "分析分片以文本登记"}


def shard_unknown_issues(raw, where: str) -> list[str]:
    if not isinstance(raw, (str, dict)):
        return ["%s: unknown 须为文本或对象" % where]
    if isinstance(raw, str) and not raw.strip():
        return ["%s: unknown 文本为空" % where]
    if isinstance(raw, dict):
        if "evidence" in raw and not isinstance(raw["evidence"], str):
            return ["%s: unknown evidence 必须是文本" % where]
        if "evidence_text" in raw and not isinstance(raw["evidence_text"], str):
            return ["%s: unknown evidence_text 必须是文本" % where]
        if "review_revision" in raw and (not isinstance(raw["review_revision"], str) or not re.fullmatch(r"[0-9a-f]{64}", raw["review_revision"])):
            return ["%s: unknown review_revision 格式错误" % where]
        for field in ("item", "topic", "id", "reason", "detail", "need"):
            if field in raw and not isinstance(raw[field], str):
                return ["%s: unknown %s 必须是文本" % (where, field)]
    if isinstance(raw, dict) and not any(isinstance(raw.get(key), str) and raw[key].strip() for key in ("item", "topic", "id")):
        return ["%s: unknown 缺项目" % where]
    if isinstance(raw, dict) and "disposition" in raw and raw["disposition"] not in ("accepted", "needs_input", "not_applicable"):
        return ["%s: unknown disposition 无效：%r" % (where, raw["disposition"])]
    return []


def design_unknown_structure_issues(raw, where: str) -> list[str]:
    if (not isinstance(raw, dict) or raw.get("disposition") not in ("accepted", "needs_input", "not_applicable")
            or not isinstance(raw.get("item"), str) or not raw["item"].strip()
            or not isinstance(raw.get("reason"), str) or not raw["reason"].strip()):
        return ["%s: unknown 须含 item / reason 与有效 disposition" % where]
    return []


def source_map_input_issues(row, where: str) -> list[str]:
    if not isinstance(row, dict):
        return ["%s: source_map 项必须是对象" % where]
    issues = []
    for key in ("file", "status", "reuse_basis", "waiver"):
        if key in row and not isinstance(row[key], str):
            issues.append("%s: source_map.%s 必须是文本" % (where, key))
    if "dd_refs" in row and (not isinstance(row["dd_refs"], list) or any(not isinstance(item, str) for item in row["dd_refs"])):
        issues.append("%s: source_map.dd_refs 必须是文本列表" % where)
    return issues



def normalize_finding(raw: dict, shard_id: str) -> dict:
    severity = raw.get("severity") if "severity" in raw else raw.get("priority")
    sev = str(severity).strip() if isinstance(severity, str) else ""
    sev = {"high": "P1", "major": "P1", "medium": "P2", "low": "P2", "P3": "P2"}.get(sev, sev)
    kind = str(raw.get("kind") or raw.get("type") or "design").strip()
    if kind not in KINDS:
        kind = "design"
    detail = str(raw.get("detail") or raw.get("desc") or raw.get("issue") or raw.get("summary") or raw.get("title") or raw.get("message") or raw.get("problem") or "").strip()
    if not detail:
        detail = " ".join(str(raw.get(k) or "").strip() for k in ("item", "impact") if str(raw.get(k) or "").strip())
    suggest = str(raw.get("suggest") or "").strip()
    fixable = raw.get("fixable")
    if isinstance(fixable, str):
        fixable = fixable.strip().lower() in ("1", "true", "yes", "y")
    elif not isinstance(fixable, bool):
        fixable = bool(suggest)
    evidence = raw.get("evidence")
    all_evidence = evidence if isinstance(evidence, list) else [evidence]
    all_evidence = [x for x in (normalize_evidence(item) for item in all_evidence) if x != "未落"]
    return {
        "shard": shard_id,
        "atom_id": str(raw.get("atom_id") or raw.get("atom") or ""),
        "kind": kind,
        "severity": sev,
        "evidence": normalize_evidence(evidence),
        "evidence_all": all_evidence,
        "detail": detail,
        "fixable": fixable,
        "suggest": suggest,
        "status": "open",
    }


def finding_severity_issues(raw: dict, where: str) -> list[str]:
    values = []
    for field in ("severity", "priority"):
        if field in raw:
            value = normalize_finding({"severity": raw[field]}, "")["severity"]
            if value not in SEVERITIES:
                return ["%s: 非法 %s=%r" % (where, field, raw[field])]
            values.append(value)
    if not values:
        return ["%s: 缺 severity / priority" % where]
    if len(set(values)) > 1:
        return ["%s: severity 与 priority 冲突" % where]
    return []


def spec_line_evidence_issues(raw: dict, where: str, stage: str) -> list[str]:
    """brief 的 finding.evidence 只接受单个 文件:行，避免复核后再因格式返工。"""
    if stage != "brief" or not isinstance(raw, dict) or "evidence" not in raw:
        return []
    value = raw.get("evidence")
    if isinstance(value, str) and SPEC_LINE_EVIDENCE.fullmatch(value.strip()):
        return []
    return ["%s: brief evidence 必须是单个 文件:行，收到 %r" % (where, value)]


def finding_input_issues(raw: dict, where: str) -> list[str]:
    issues = finding_severity_issues(raw, where)
    for field in ("kind", "type"):
        if field in raw and (not isinstance(raw[field], str) or raw[field].strip() not in KINDS):
            issues.append("%s: 非法 %s=%r" % (where, field, raw[field]))
    if isinstance(raw.get("kind"), str) and isinstance(raw.get("type"), str) and raw["kind"].strip() != raw["type"].strip():
        issues.append("%s: kind 与 type 冲突" % where)
    if "fixable" in raw:
        value = raw["fixable"]
        if not isinstance(value, bool) and not (isinstance(value, str) and value.strip().lower() in ("1", "0", "true", "false", "yes", "no", "y", "n")):
            issues.append("%s: 非法 fixable=%r" % (where, value))
    if "suggest" in raw and not isinstance(raw["suggest"], str):
        issues.append("%s: suggest 必须是文本" % where)
    if "evidence" in raw:
        value = raw["evidence"]
        parts = value if isinstance(value, list) else [value]
        if not parts or any(not isinstance(part, str) or not part.strip() or
                            (part.strip() != "未落" and (not evidence_citations(part) or
                             any(normalize_evidence(cite) == "未落" for cite in evidence_citations(part))))
                            for part in parts):
            issues.append("%s: 非法 evidence=%r" % (where, value))
    return issues


def validate_findings(findings: list[dict], where: str, issues: list[str]) -> None:
    for item in findings:
        if item["kind"] not in KINDS:
            issues.append("%s: 非法 kind=%r" % (where, item["kind"]))
        if item["severity"] not in SEVERITIES:
            issues.append("%s: 非法 severity=%r" % (where, item["severity"]))
        if not EVIDENCE_RE.match(item["evidence"]):
            issues.append("%s: evidence 不是 文件:行 / 文件#符号 / 未落：%r" % (where, item["evidence"]))
        if not item["detail"]:
            issues.append("%s: detail 为空" % where)


def norm_path(raw: str) -> str:
    p = Path(raw)
    return str((p if p.is_absolute() else resolve_workspace_path(raw)).resolve())


def norm_source_path(raw: str, code_root: str) -> str:
    text = str(raw).replace("\\", "/")
    p = Path(text)
    if not p.is_absolute() and re.match(r"^[A-Za-z]:/", text):
        return text
    return str((p if p.is_absolute() else Path(code_root) / p).resolve())


def canonical_evidence(module_dir: Path, raw: object) -> str:
    text = str(raw or "").strip().replace("\\", "/")
    root = str(ROOT).replace("\\", "/")
    if text.startswith(root + "/"):
        text = text[len(root) + 1:]
    prefix = "run/%s/" % module_dir.name
    if text.startswith(prefix):
        text = text[len(prefix):]
    return text


def finding_key(module_dir: Path, item: dict) -> tuple:
    return (item["atom_id"], item["kind"], canonical_evidence(module_dir, item["evidence"]), item["detail"])


def finding_conflicts(decisions: list[dict]) -> list[str]:
    conflicts = []
    if len({decision["fixable"] for decision in decisions}) > 1:
        conflicts.append("fixable")
    return conflicts


def add_merged_finding(module_dir: Path, seen: dict, raw: dict, shard_id: str, expected: dict) -> None:
    item = normalize_finding(raw, shard_id)
    canonical = canonical_evidence(module_dir, item["evidence"])
    owner_name = Path(canonical.split(":", 1)[0]).name
    if owner_name.startswith("dd_") and owner_name.endswith(".md") and owner_name[:-3] in expected:
        item["shard"] = owner_name[:-3]
    key = finding_key(module_dir, item)
    source = {"shard": shard_id, "finding": copy.deepcopy(raw)}
    previous = seen.get(key)
    if previous is None:
        item["sources"] = [source]
        seen[key] = item
    else:
        evidence = list(dict.fromkeys(previous["evidence_all"] + item["evidence_all"]))
        sources = previous["sources"] + [source]
        if SEVERITIES.index(item["severity"]) < SEVERITIES.index(previous["severity"]):
            previous.update(item)
        previous["evidence_all"] = evidence
        previous["sources"] = sources


def finish_merged_findings(seen: dict) -> list[dict]:
    findings = list(seen.values())
    for item in findings:
        decisions = [normalize_finding(source["finding"], source["shard"]) for source in item["sources"]]
        conflicts = finding_conflicts(decisions)
        if conflicts:
            item["conflicts"] = conflicts
            item["fixable"] = False
        if conflicts or len(item["sources"]) > 1:
            item["suggest"] = ""
    findings.sort(key=lambda x: (SEVERITIES.index(x["severity"]), x["shard"], x["kind"], x["atom_id"], x["evidence"]))
    for idx, item in enumerate(findings, 1):
        item["id"] = "F-%03d" % idx
    return findings


def canonical_atoms(module_dir: Path) -> set[str]:
    spec = module_dir / "brief"
    if (spec / "source_manifest.json").is_file():
        return {card["id"] for doc in cards.read_delivery(spec) for card in doc["cards"]}
    feature_index = module_dir / "brief" / "feature_index.json"
    if feature_index.is_file():
        try:
            data = json.loads(feature_index.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        out = {str(atom.get("id") or "").strip()
               for stage in (data.get("stages") or [])
               for atom in (stage.get("atoms") or [])}
        out.discard("")
        if out:
            return out
    spec_items = module_dir / "brief" / "runtime" / "spec_items.json"
    if spec_items.is_file():
        try:
            data = json.loads(spec_items.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        out = {str(item.get("id") or "").strip() for item in (data.get("items") or [])}
        out.discard("")
        return out
    return set()


def _dd_ref_exists(module_dir: Path, ref: str) -> bool:
    file_part, _, symbol = ref.partition("#")
    file_part = file_part.strip()
    symbol = symbol.strip()
    if not file_part or not file_part.endswith(".md"):
        return False
    candidates = [
        module_dir / file_part,
        module_dir / "blueprint" / "server" / file_part,
        module_dir / "blueprint" / "server" / Path(file_part).name,
    ]
    target = next((p for p in candidates if p.is_file()), None)
    if target is None:
        return False
    if symbol:
        text = target.read_text(encoding="utf-8", errors="replace")
        if not re.search(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(symbol), text):
            return False
    return True


def merge_source_map(rows: list[dict], code_root: str = "") -> list[dict]:
    return [copy.deepcopy(row) for row in rows if isinstance(row, dict) and row.get("file")]


def source_map_with_shard(row: dict, shard: str) -> dict:
    item = copy.deepcopy(row)
    if "shard" in item or "source_row" in item:
        item = {"file": row.get("file"), "status": row.get("status"), "dd_refs": row.get("dd_refs"),
                "reuse_basis": row.get("reuse_basis"), "waiver": row.get("waiver"), "source_row": copy.deepcopy(row)}
    item["shard"] = shard
    return item


def shard_checked_map_issues(data: dict, code_root: str, where: str) -> list[str]:
    files = data.get("checked_files")
    rows = data.get("source_map")
    if not isinstance(files, list) or not isinstance(rows, list):
        return []
    mapped = {norm_source_path(row["file"], code_root) for row in rows
              if isinstance(row, dict) and isinstance(row.get("file"), str) and row["file"].strip()}
    return ["%s: checked_files 未进入本片 source_map：%s" % (where, raw)
            for raw in files if isinstance(raw, str) and raw.strip()
            and norm_source_path(raw, code_root) not in mapped]


def source_slice_issues(module_dir: Path, units: dict, shard_data: dict[str, dict], *, required: bool = False, stage_dir: str = "land-source", slice_path: Path | None = None) -> list[str]:
    path = slice_path or module_dir / stage_dir / "runtime/source_slices.yaml"
    if not path.is_file():
        if required or any(data.get("source_scope") == "empty" for data in shard_data.values()):
            return ["缺源码切片：%s" % path]
        return []
    try:
        document = read_review_manifest(path)
        slices = document.get("slices") if isinstance(document, dict) else None
        if not isinstance(slices, dict) or any(not isinstance(sid, str) or not isinstance(files, list) or
                any(not isinstance(item, str) or not item.strip() for item in files) for sid, files in slices.items()):
            raise ValueError("切片格式无效")
        root = str(units.get("code_root") or "")
        source_set = {norm_source_path(p, root) for p in units.get("source_files") or []}
        ids = {str(row.get("id")) for row in units.get("shards") or [] if isinstance(row, dict)}
        issues = []
        if required and not source_set:
            issues.append("source_slices 缺非生成源码分母")
        if required and set(slices) != ids:
            issues.append("source_slices 分片集合不一致：缺 %s；多 %s" %
                          (sorted(ids - set(slices)), sorted(set(slices) - ids)))
        for sid, data in shard_data.items():
            if data.get("source_scope") == "empty" and sid not in slices:
                issues.append("source_slices[%s] 缺空切片依据" % sid)
        assigned: set[str] = set()
        for sid, files in slices.items():
            if sid not in ids:
                issues.append("source_slices[%s] 未登记分片" % sid)
            normalized = [norm_source_path(raw, root) for raw in files]
            required_files = set(normalized)
            if required:
                if len(normalized) != len(required_files):
                    issues.append("source_slices[%s] 重复分配源码" % sid)
                outside = required_files - source_set
                if outside:
                    issues.append("source_slices[%s] 不在源码分母：%s" % (sid, ", ".join(sorted(outside))))
                assigned.update(required_files)
            data = shard_data.get(sid, {})
            rows = data.get("source_map")
            mapped = {norm_source_path(row["file"], root) for row in rows if isinstance(row, dict)
                      and isinstance(row.get("file"), str) and row["file"].strip()} if isinstance(rows, list) else set()
            checked = data.get("checked_files")
            checked_set = {norm_source_path(raw, root) for raw in checked if isinstance(raw, str) and raw.strip()} if isinstance(checked, list) else set()
            if not files:
                if data.get("source_scope") != "empty" or rows != [] or checked != []:
                    issues.append("source_slices[%s] 空切片须声明 source_scope=empty 且源码列表为空" % sid)
            elif data.get("source_scope") == "empty":
                issues.append("source_slices[%s] 非空切片不能声明 empty" % sid)
            missing = required_files - mapped
            if missing:
                issues.append("source_slices[%s] 未覆盖：%s" % (sid, ", ".join(sorted(missing))))
            missing_checked = (required_files & source_set) - checked_set
            if missing_checked:
                issues.append("source_slices[%s] checked_files 未声明：%s" % (sid, ", ".join(sorted(missing_checked))))
        if required and source_set - assigned:
            issues.append("source_slices 未分配源码：%s" % ", ".join(sorted(source_set - assigned)))
        return issues
    except (OSError, ValueError, yaml.YAMLError) as exc:
        return ["源码切片无效：%s" % exc]


def formal_source_slices(cfg: dict, stage: str, units: dict) -> bool:
    spec = cfg.get("shards") or {}
    return (stage == "land-source" and bool(cfg.get("code")) and units.get("scope") == "full"
            and spec.get("kind") == "files" and spec.get("source") == "blueprint/server"
            and spec.get("glob") == "dd_*.md")


def validate_source_map(module_dir: Path, rows: list[dict], source_set: set[str],
                        canonical: set[str], where: str, issues: list[str], code_root: str = "",
                        generated_set: set[str] | None = None) -> set[str]:
    seen: set[str] = set()
    files: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            issues.append("%s: source_map 项必须是对象" % where)
            continue
        raw_file = str(row.get("file") or "").strip()
        status = str(row.get("status") or "")
        if not raw_file:
            issues.append("%s: source_map 缺 file" % where)
            continue
        resolved = norm_source_path(raw_file, code_root) if code_root else norm_path(raw_file)
        if status == "generated" and generated_set is not None and resolved not in generated_set:
            issues.append("%s: generated 不是本系列生成文件 %s" % (where, raw_file))
        if source_set and resolved not in source_set and not (status == "generated" and resolved in (generated_set or set())):
            issues.append("%s: source_map 含非本源文件 %s" % (where, raw_file))
        if status not in SOURCE_STATUS:
            issues.append("%s: 非法 source_map status=%r" % (where, status))
        seen.add(resolved)
        files.add(resolved)
        refs = row.get("dd_refs") or []
        if status == "mapped" and not refs:
            issues.append("%s: mapped 缺 dd_refs：%s" % (where, raw_file))
        if not isinstance(refs, list):
            issues.append("%s: dd_refs 必须是列表：%s" % (where, raw_file))
            refs = []
        for ref in refs:
            if not isinstance(ref, str) or not ref.strip():
                issues.append("%s: dd_refs 有空项：%s" % (where, raw_file))
                continue
            value = ref.strip()
            if value.startswith("AT-"):
                if not canonical or value not in canonical:
                    issues.append("%s: dd_refs 引用未知 canonical 原子：%s" % (where, value))
                continue
            if "#" not in value:
                issues.append("%s: dd_refs 必须是 文件#符号 或 canonical AT-*：%s" % (where, value))
                continue
            if value.endswith("#"):
                issues.append("%s: dd_refs 缺符号：%s" % (where, value))
            elif not _dd_ref_exists(module_dir, value):
                issues.append("%s: dd_refs 指向的详设/符号不存在：%s" % (where, value))
        basis = str(row.get("reuse_basis") or "").strip()
        if status in ("reuse", "framework", "generated") and not basis:
            issues.append("%s: %s 缺 reuse_basis：%s" % (where, status, raw_file))
        elif status in ("reuse", "framework") and basis and not re.match(
                r"^([^:\s]+:\d+(?::\d+)?|[A-Za-z_][\w:<>~]*)$", basis):
            issues.append("%s: reuse_basis 需为 文件:行 或复用符号：%s" % (where, basis))
        if status == "waiver" and not str(row.get("waiver") or "").strip():
            issues.append("%s: waiver 缺 waiver 依据：%s" % (where, raw_file))
    return files


def shard_structure_issues(module_dir: Path, path: Path, unit: dict, stage: str,
                           checklist: list[str], *, allow_stale: bool = False) -> tuple[dict, list[str]]:
    issues: list[str] = []
    if not path.is_file():
        return {}, ["缺分片结果：%s（应写入 %s）" % (unit.get("id"), path.resolve())]
    try:
        data = read_analysis_json(path)
    except (OSError, ValueError) as exc:
        return {}, ["%s: JSON 无法读取：%s" % (path.name, exc)]
    if not isinstance(data, dict):
        return {}, ["%s: JSON 顶层必须是对象" % path.name]
    for key in ("shard", "stage", "inputs_hash", "checked", "unknowns", "findings"):
        if key not in data:
            issues.append("%s: 缺字段 %s" % (path.name, key))
    if str(data.get("shard") or "") != str(unit.get("id") or ""):
        issues.append("%s: shard 与 units 不一致" % path.name)
    if str(data.get("stage") or "") != stage:
        issues.append("%s: stage 与 %s 不一致" % (path.name, stage))
    allowed = cite_inputs(module_dir, stage, list(unit.get("inputs") or []))
    issues.extend("%s: %s" % (path.name, x) for x in
                  declared_dependency_issues(module_dir, data, allowed))
    issues.extend("%s: %s" % (path.name, x) for x in required_dependency_issues(module_dir, data, unit))
    if unit.get("dependency_scope") == "declared" or "dependency_regions" in data:
        issues.extend("%s: %s" % (path.name, x) for x in dependency_region_issues(module_dir, data, allowed, check_content=not allow_stale))
    if stage == "contract" and "checked_files" in data:
        files = data["checked_files"]
        if not isinstance(files, list):
            issues.append("%s: checked_files 必须是列表" % path.name)
        else:
            allowed = [resolve_input(module_dir, str(raw)).resolve() for raw in unit.get("inputs") or []]
            for raw in files:
                if not isinstance(raw, str) or not raw.strip():
                    issues.append("%s: checked_files 路径为空或类型错误" % path.name)
                    continue
                checked_path = resolve_input(module_dir, raw).resolve()
                if not checked_path.is_file() or not any(
                    checked_path == item or (item.is_dir() and item in checked_path.parents)
                    for item in allowed
                ):
                    issues.append("%s: checked_files 不在本片 inputs 或文件不存在：%s" % (path.name, raw))
    has_prior = bool(str(unit.get("previous_output") or "")) or bool(data.get("findings") or data.get("checked"))
    action = refresh_action(has_prior, stage)
    if allow_stale and str(data.get("inputs_hash") or "") != str(unit.get("inputs_hash") or ""):
        issues.append("%s: 旧结果摘要与清单不一致" % path.name)
    if not allow_stale and current_inputs_hash(module_dir, unit, checklist) != str(unit.get("inputs_hash") or ""):
        issues.append("%s: 输入已变更，%s" % (path.name, action))
    if not allow_stale and not shard_hash_matches(module_dir, list(unit.get("shard_inputs") or []),
                              list(unit.get("inputs") or []), checklist, data.get("inputs_hash")):
        issues.append("%s: inputs_hash 不一致，%s" % (path.name, action))
    checked = data.get("checked")
    if not isinstance(checked, list):
        issues.append("%s: checked 必须是列表" % path.name)
    else:
        checked_keys = {_norm_check(x) for x in checked}
        missing = [x for x in checklist if _norm_check(x) not in checked_keys]
        if missing:
            issues.append("%s: checked 未覆盖检查项：%s" % (path.name, "、".join(missing)))
    for key in ("unknowns", "findings"):
        if not isinstance(data.get(key), list):
            issues.append("%s: %s 必须是列表" % (path.name, key))
    if isinstance(data.get("unknowns"), list):
        for raw in data["unknowns"]:
            issues.extend(shard_unknown_issues(raw, path.name))
    if stage == "blueprint" and isinstance(data.get("unknowns"), list):
        for raw in data["unknowns"]:
            issues.extend(design_unknown_structure_issues(raw, path.name))
    if isinstance(data.get("findings"), list):
        for raw in data["findings"]:
            if not isinstance(raw, dict):
                issues.append("%s: finding 必须是对象" % path.name)
                continue
            input_issues = finding_input_issues(raw, path.name)
            issues.extend(input_issues)
            issues.extend(spec_line_evidence_issues(raw, path.name, stage))
            if not input_issues:
                validate_findings([normalize_finding(raw, str(unit.get("id") or ""))], path.name, issues)
    return data, issues


def refresh_action(has_prior: bool, stage: str = "") -> str:
    """已有旧结论时禁止把哈希失效说成整篇重分析，否则会和「禁止整篇重写」对打成死循环。"""
    if has_prior and stage == "brief":
        return "已有旧结论，prepare 只做一次并按新指纹重写分片结果，禁止走 targeted，禁止整篇被拒后再 prepare"
    if has_prior:
        return "已有旧结论，prepare 只做一次并按 REVIEW 走 targeted 写回 inputs_hash，禁止整篇重写，禁止整篇被拒后再 prepare"
    return "需重新 prepare + 分析"


def previous_under_stale(previous_path: Path) -> bool:
    return "_stale" in previous_path.parts


def registered_result_intact(unit: dict, path: Path | None) -> bool:
    """当前分片字节仍等于清单登记的 result_sha256。"""
    digest = str((unit or {}).get("result_sha256") or "")
    if path is None or not path.is_file() or not digest:
        return False
    return file_sha256(path) == digest


def retire_missing_stale_previous(previous_output: str, unit: dict, out_path: Path) -> str:
    """可复用分片的 _stale 已被收口删掉时，清单不再指向不存在的归档。"""
    if not previous_output:
        return previous_output
    previous_path = Path(previous_output)
    if previous_path.is_file() or not previous_under_stale(previous_path):
        return previous_output
    if registered_result_intact(unit, out_path):
        return ""
    return previous_output


def full_rewrite_issue(unit: dict, data: dict, path: Path | None = None, stage: str = "") -> str:
    """已有旧结论时，整篇重写会在修复后再次把全部分片打成重跑。复检只能走 targeted。"""
    if stage == "brief":
        return ""
    if (not unit.get("previous_output") and unit.get("dependency_scope") == "declared" and unit.get("result_sha256") and path and path.is_file()
            and file_sha256(path) != unit["result_sha256"]):
        return "%s: 分片与已登记结果快照不一致，须定点复核" % (unit.get("id") or "?")
    if unit.get("source_review"):
        # 源码变化分片在 targeted 复核前 source_review 为真、previous_output 可能为空；
        # 此时整篇写入没有旧结果快照可比对，必须要求带有效 targeted_receipt，否则 fail-closed 拒绝。
        src_receipt = data.get("targeted_receipt") if isinstance(data, dict) else None
        src_previous = str(unit.get("previous_output") or "")
        src_previous_path = Path(src_previous) if src_previous else None
        if not (isinstance(src_receipt, dict) and str(src_receipt.get("previous_sha256") or "")
                and src_previous_path is not None and src_previous_path.is_file()
                and src_receipt["previous_sha256"] == file_sha256(src_previous_path)):
            return "%s: 源码变化分片须走 targeted 定点复核，禁止整篇覆盖" % (unit.get("id") or "?")
    if not str(unit.get("previous_output") or ""):
        return ""
    receipt = data.get("targeted_receipt") if isinstance(data, dict) else None
    previous_path = Path(str(unit["previous_output"]))
    try:
        previous = read_analysis_json(previous_path)
        if (isinstance(previous, dict) and (previous.get("findings") or previous.get("unknowns"))):
            if (not path or not path.is_file() or not unit.get("result_sha256") or
                    file_sha256(path) != unit["result_sha256"] or not isinstance(receipt, dict) or
                    receipt.get("previous_sha256") != file_sha256(previous_path)):
                return "%s: 旧结论缺有效定点复核提交，保留旧结果" % (unit.get("id") or "?")
    except (OSError, ValueError):
        if previous_under_stale(previous_path) and registered_result_intact(unit, path):
            return ""
        return "%s: 旧分析结果无法确认" % (unit.get("id") or "?")
    if isinstance(receipt, dict) and str(receipt.get("previous_sha256") or ""):
        return ""
    return "%s: 已有旧结论，禁止整篇重写；修复复检只走 targeted" % (unit.get("id") or "?")


class SourceSnapshotError(ValueError):
    pass


def analysis_units(paths: dict, stage: str, *, code: bool = False, args=None) -> dict | None:
    try:
        if not paths["units"].is_file():
            raise ValueError("文件不存在")
        units = read_review_manifest(paths["units"])
        if not isinstance(units, dict):
            raise ValueError("顶层必须是对象")
        shards = units.get("shards")
        if not isinstance(shards, list) or not shards or any(not isinstance(row, dict) for row in shards):
            raise ValueError("shards 必须是非空对象列表")
        ids = [row.get("id") for row in shards]
        if any(not isinstance(sid, str) or not sid.strip() for sid in ids) or len(set(ids)) != len(ids):
            raise ValueError("shards 的 id 缺失或重复")
        for key in ("checklist", "context", "source_files"):
            if key in units and (not isinstance(units[key], list) or any(not isinstance(value, str) for value in units[key])):
                raise ValueError("%s 必须是文本列表" % key)
        for row in shards:
            for key in ("inputs", "shard_inputs", "tracked_inputs"):
                if key in row and (not isinstance(row[key], list) or any(not isinstance(value, str) for value in row[key])):
                    raise ValueError("shards.%s 必须是文本列表" % key)
        if "stage" in units and units["stage"] != stage:
            raise ValueError("stage 与当前阶段不一致")
        if units.get("module_dir") and Path(units["module_dir"]).resolve() != paths["module_dir"].resolve():
            raise ValueError("module_dir 与当前模块不一致")
        if units.get("analysis_dir") and Path(units["analysis_dir"]).resolve() != paths["analysis"].resolve():
            raise ValueError("analysis_dir 与旧清单不一致")
        if args is not None and getattr(args, "analysis_dir", "") and (
                not units.get("analysis_dir") or not units.get("module_dir")):
            raise ValueError("独立分析清单缺目录绑定")
        if args is not None and code:
            explicit_root = str(getattr(args, "code_root", "") or "")
            configured_root = code_root(paths["module_dir"], explicit_root)
            if configured_root and Path(configured_root).resolve() != Path(str(units.get("code_root") or "")).resolve():
                raise ValueError("code_root 与旧清单不一致；请使用独立目录重新分析")
            scope = getattr(args, "scope", None)
            if scope and scope != units.get("scope"):
                raise ValueError("scope 与旧清单不一致；请使用独立目录重新分析")
        if "module" in units and (not isinstance(units["module"], str) or not units["module"].strip()):
            raise ValueError("module 必须是非空文本")
        current = analysis_identity(paths["module_dir"])
        if "identity" in units:
            saved = units["identity"]
            if not isinstance(saved, dict) or set(saved) != set(current) or any(not isinstance(value, str) for value in saved.values()):
                raise ValueError("身份快照格式无效")
            for key, old in (("game_id", "module"), ("logic_series", "series"), ("logic_game", "game")):
                expected = saved[key] or (paths["module_dir"].name if key == "game_id" else "")
                if old not in units or units[old] != expected:
                    raise ValueError("身份快照与 %s 不一致" % old)
            changed = [key for key in current if saved[key] != current[key]]
        else:
            changed = [key for key, old in (("game_id", "module"), ("logic_series", "series"), ("logic_game", "game"))
                       if (old not in units and current[key]) or (old in units and str(units[old] or "") !=
                       (current[key] or (paths["module_dir"].name if key == "game_id" else "")))]
        if changed:
            raise ValueError("身份已变化或缺失：%s；保留旧结果，须重新分析" % ", ".join(changed))
        if (code or "scope" in units) and units.get("scope") not in ("full", "sample"):
            raise ValueError("scope 必须是 full 或 sample")
        if code and units.get("scope") == "full":
            snapshot = units.get("source_hash")
            if not isinstance(snapshot, str) or not re.fullmatch(r"[0-9a-f]{16}", snapshot):
                raise SourceSnapshotError("source_hash 缺失或格式无效，同代摘要无法验证；保留旧结果并在独立目录重新分析")
        return units
    except SourceSnapshotError as exc:
        print("FAIL 分片清单无效：%s；%s" % (paths["units"], exc))
        return None
    except (OSError, ValueError, yaml.YAMLError) as exc:
        message = "分片清单无效：%s；%s" % (paths["units"], exc)
        if (args is None or not getattr(args, "analysis_dir", "")) and (
                paths["units"].is_file() or paths["analysis"].is_dir()):
            paths["check"].parent.mkdir(parents=True, exist_ok=True)
            paths["check"].write_text("# 分析闸门（%s）\n\n结果：失败\n\n- %s\n" % (stage, message), encoding="utf-8")
        print("FAIL " + message)
        return None


def check_shards(args) -> int:
    module_dir = resolve_module_dir(args.module_dir)
    cfg = load_stage(args.stage, Path(args.config))
    paths = stage_paths(module_dir, cfg, getattr(args, "analysis_dir", ""))
    units = analysis_units(paths, args.stage, code=bool(cfg.get("code")), args=args)
    if units is None:
        return 1
    shards = units["shards"]
    selected = [x for x in shards if not args.shard or str(x.get("id") or "") == args.shard]
    if not selected:
        print("FAIL 分片不存在：%s" % args.shard)
        return 2
    issues = []
    for unit in selected:
        path = paths["shards"] / (str(unit.get("id") or "") + ".json")
        data, errors = shard_structure_issues(module_dir, path, unit, args.stage,
                                              list(units.get("checklist") or []))
        issues.extend(errors)
        if first_result_pending(args, unit):
            issues.extend(initial_snapshot_issues(module_dir, paths, unit, data))
        else:
            issues.extend(initial_provenance_issues(module_dir, paths, unit, data, args.stage))
        rewrite = full_rewrite_issue(unit, data, path, args.stage)
        if rewrite:
            issues.append(rewrite)
    for item in issues:
        print("- " + item)
    print("%s 分片交卷检查：%d 片，问题 %d" % ("FAIL" if issues else "OK", len(selected), len(issues)))
    return 1 if issues else 0


def merge(args) -> int:
    module_dir = resolve_module_dir(args.module_dir)
    cfg = load_stage(args.stage, Path(args.config))
    paths = stage_paths(module_dir, cfg, getattr(args, "analysis_dir", ""))
    if getattr(args, "recover", ""):
        try:
            record = recover_generation(paths, cfg, str(args.recover))
        except (OSError, ValueError) as exc:
            print("FAIL recover stage=%s run_id=%s: %s" % (args.stage, args.recover, exc))
            return 1
        print("OK recover stage=%s run_id=%s scope=%s" % (args.stage, record["run_id"], record["scope"]))
        return 0
    units = analysis_units(paths, args.stage, code=bool(cfg.get("code")), args=args)
    if units is None:
        return 1
    shards = units["shards"]

    issues: list[str] = []
    unknown_rows: list[dict] = []
    source_map_rows: list[dict] = []
    slice_data: dict[str, dict] = {}
    map_files: set[str] = set()
    checked_files: set[str] = set()
    seen_root: dict[tuple, dict] = {}
    found_shards = set()
    expected = {str(s.get("id")): s for s in shards}
    shard_definitions = build_shards(module_dir, cfg)
    issues.extend(required_shard_issues(module_dir, shard_definitions))
    current_shards = {str(s.get("id")): set(s.get("inputs") or []) for s in shard_definitions}
    if set(current_shards) != set(expected):
        issues.append("分片集合已变化：需重新 prepare + 分析")
    else:
        for sid, unit in expected.items():
            old = set(unit.get("shard_inputs") or [])
            if old and current_shards.get(sid) != old:
                issues.append("%s: 分片输入文件集合已变化，需重新 prepare + 分析" % sid)
    current_context, missing_context = context_inputs(module_dir, cfg)
    if set(current_context) != set(units.get("context") or []):
        issues.append("共享 context 集合已变化：需重新 prepare + 分析")
    if cfg.get("track_all_inputs"):
        definitions = {str(s.get("id")): s for s in shard_definitions}
        declared_scope = cfg.get("dependency_scope") == "declared"
        graph, _ = cross_step_groups(module_dir, configured_inputs(module_dir, cfg, shard_definitions[0], current_context)) if args.stage == "blueprint" and not declared_scope and shard_definitions and not missing_context else ({}, "")
        for sid, unit in expected.items():
            if sid in definitions and set(unit.get("inputs") or []) != set(configured_inputs(module_dir, cfg, definitions[sid], current_context)):
                issues.append("%s: 注入输入集合已变化，需重新 prepare + 分析" % sid)
            tracked = [] if declared_scope else tracked_analysis_inputs(module_dir, cfg, unit.get("inputs") or [], unit.get("shard_inputs") or [], graph)
            if unit.get("dependency_scope", "") != cfg.get("dependency_scope", "") or ("tracked_inputs" in unit and set(unit["tracked_inputs"]) != set(tracked)):
                issues.append("%s: 依赖范围已变化，需重新 prepare + 分析" % sid)
    checklist = list(units.get("checklist") or [])
    if args.stage == "contract" and cfg.get("dependency_scope") != "declared" and units.get("shared_context_hash") != inputs_hash(module_dir, current_context, checklist):
        issues.append("共享 context 内容已变化或缺快照：需重新 prepare + 分析")
    missing_required = missing_declared_inputs(module_dir, cfg)
    if missing_required:
        issues.append("缺必需分析输入：" + ", ".join(missing_required))
    is_code = bool(cfg.get("code"))
    for path in sorted_shard_paths(paths["shards"].glob("*.json")):
        if path.name == "_template.json":
            continue
        try:
            data = read_analysis_json(path)
            if not isinstance(data, dict):
                raise ValueError("JSON 顶层必须是对象")
        except (OSError, ValueError) as exc:
            issues.append("%s: JSON 无法读取：%s" % (path.name, exc))
            continue
        shard_id = str(data.get("shard") or "")
        if not shard_id or shard_id not in expected:
            issues.append("%s: 未知分片 shard=%r" % (path.name, shard_id))
            continue
        if path.name != shard_id + ".json":
            issues.append("%s: 文件名与 shard=%r 不一致" % (path.name, shard_id))
            continue
        unit = expected[shard_id]
        data, structural = shard_structure_issues(module_dir, path, unit, args.stage, checklist)
        issues.extend(structural)
        if first_result_pending(args, unit):
            issues.extend(initial_snapshot_issues(module_dir, paths, unit, data))
        else:
            issues.extend(initial_provenance_issues(module_dir, paths, unit, data, args.stage))
        rewrite = full_rewrite_issue(unit, data, path, args.stage)
        if rewrite:
            issues.append(rewrite)
        found_shards.add(shard_id)
        slice_data[shard_id] = data

        files = data.get("checked_files")
        if is_code:
            issues.extend(shard_checked_map_issues(data, str(units.get("code_root") or ""), path.name))
            if not isinstance(files, list) or (not files and data.get("source_scope") != "empty") or any(not isinstance(x, str) or not x.strip() for x in files):
                issues.append("%s: land-source checked_files 必须是非空文本列表" % path.name)
            else:
                checked_files.update(files)
            raw_map = data.get("source_map")
            if not isinstance(raw_map, list) or (not raw_map and data.get("source_scope") != "empty"):
                issues.append("%s: land-source 必须提供 source_map" % path.name)
            else:
                for row in raw_map:
                    row_issues = source_map_input_issues(row, path.name)
                    if row_issues:
                        issues.extend(row_issues)
                        continue
                    item = source_map_with_shard(row, shard_id)
                    source_map_rows.append(item)

        unknowns = data.get("unknowns")
        if unknowns is None:
            unknowns = []
        if not isinstance(unknowns, list):
            issues.append("%s: unknowns 必须是列表" % path.name)
            unknowns = []
        for raw in unknowns:
            if shard_unknown_issues(raw, path.name):
                continue
            raw_unknown = normalize_shard_unknown(raw)
            if not isinstance(raw_unknown, dict):
                issues.append("%s: unknown 必须是对象（item/disposition/reason）" % path.name)
                continue
            item_text = str(raw_unknown.get("item") or "").strip()
            disposition = str(raw_unknown.get("disposition") or "")
            reason = str(raw_unknown.get("reason") or "").strip()
            if not item_text or disposition not in ("accepted", "needs_input", "not_applicable") or not reason:
                issues.append("%s: unknown 未处置：%r" % (path.name, raw_unknown))
                continue
            unknown_rows.append({"shard": shard_id, **raw_unknown})

        raw_findings = data.get("findings")
        if not isinstance(raw_findings, list):
            issues.append("%s: findings 必须是列表" % path.name)
            continue
        for raw in raw_findings:
            if not isinstance(raw, dict):
                issues.append("%s: finding 必须是对象" % path.name)
                continue
            if finding_input_issues(raw, path.name) or spec_line_evidence_issues(raw, path.name, args.stage):
                if spec_line_evidence_issues(raw, path.name, args.stage):
                    issues.extend(spec_line_evidence_issues(raw, path.name, args.stage))
                continue
            item = normalize_finding(raw, shard_id)
            validate_findings([item], "%s:%s" % (path.name, item["atom_id"] or item["kind"]), issues)
            add_merged_finding(module_dir, seen_root, raw, shard_id, expected)

    findings = finish_merged_findings(seen_root)
    for item in findings:
        conflicts = item.get("conflicts")
        if conflicts:
            issues.append("同键修复字段冲突（%s），需人工或 Agent 判定并更新源分片：%s" %
                          (", ".join(conflicts), item["detail"]))

    source_root = str(units.get("code_root") or "")
    generated_set = generated_source_files(source_root, str(units.get("series") or ""), str(units.get("game") or "")) if is_code else set()
    if is_code:
        issues.extend(source_slice_issues(module_dir, units, slice_data, required=formal_source_slices(cfg, args.stage, units), stage_dir=cfg["stage_dir"], slice_path=paths["source_slices"]))
        raw_source_set = {norm_source_path(x, source_root) for x in (units.get("source_files") or [])}
        validate_source_map(module_dir, source_map_rows, raw_source_set, canonical_atoms(module_dir),
                            "source_map", issues, source_root, generated_set)
    source_map_rows = merge_source_map(source_map_rows, source_root if is_code else "")
    if is_code:
        src_set = {norm_source_path(x, source_root) for x in (units.get("source_files") or [])}
        if not src_set:
            issues.append("缺源码分母：code_root / series 下未找到源码")
        canonical = canonical_atoms(module_dir)
        map_files = validate_source_map(module_dir, source_map_rows, src_set, canonical, "source_map", issues, source_root, generated_set)
        for raw in sorted(src_set - map_files):
            issues.append("source_map 未覆盖源码：%s" % raw)
        checked_set = {norm_source_path(x, source_root) for x in checked_files}
        for raw in sorted(checked_set - map_files):
            issues.append("checked_files 未进入 source_map：%s" % raw)

    missing = sorted(set(expected) - found_shards)
    if missing:
        issues.append("缺分片结果：%s" % ", ".join(missing))

    for shard in shards:
        sid = str(shard.get("id") or "")
        path = paths["shards"] / (sid + ".json")
        if sid not in found_shards or not path.is_file():
            continue
        _, structural = shard_structure_issues(module_dir, path, shard, args.stage, checklist)
        if structural or full_rewrite_issue(shard, slice_data.get(sid, {}), path, args.stage):
            continue
        if (first_result_pending(args, shard)
                and initial_snapshot_issues(module_dir, paths, shard, slice_data.get(sid, {}))):
            continue
        if initial_provenance_issues(module_dir, paths, shard, slice_data.get(sid, {}), args.stage):
            continue
        if args.stage == "blueprint":
            if first_result_pending(args, shard):
                try:
                    shard["closed_unknown_anchors"] = closed_unknown_anchors(module_dir, slice_data[sid])
                except (OSError, ValueError, TypeError) as exc:
                    issues.append("%s: 已处置 unknown 依据无效：%s" % (sid, exc))
                    continue
            else:
                anchor_errors = closed_unknown_anchor_issues(module_dir, shard, slice_data[sid])
                if anchor_errors:
                    issues.extend("%s: %s" % (sid, error) for error in anchor_errors)
                    continue
        if args.stage == "blueprint" and shard.get("dependency_scope") == "declared":
            changes = changed_declared_dependencies(module_dir, shard)
            if changes:
                shard["dependency_changes"] = sorted(changes)
                issues.append("%s: 依赖变化待 Agent 复核：%s" % (sid, ", ".join(sorted(changes))))
                continue
        tracked = list(shard.get("tracked_inputs", shard.get("inputs") or [])) if cfg.get("track_all_inputs") else []
        snapshot = str(shard.get("dependency_snapshot") or "")
        anchors = shard.get("finding_evidence_anchors") if snapshot else None
        use_regions = shard.get("dependency_scope") == "declared" and (not snapshot or shard.get("dependency_tracking_version") == 1)
        deps = shard_dependencies(module_dir, path, list(shard.get("shard_inputs") or []), tracked,
                                  region_evidence=use_regions, evidence_anchors=anchors,
                                  peer_files=blanket_peer_files(module_dir, cfg, args.stage))
        # 声明依赖的失效只看本片 subject。共享注入（真值索引等）变化不要求整片重分析。
        declared_deps = shard.get("dependency_scope") == "declared"
        if (not declared_deps and not snapshot and shard.get("analysis_inputs_hash")
                and not dependencies_current(module_dir, list(shard.get("inputs") or []), checklist, str(shard["analysis_inputs_hash"]))):
            issues.append("%s: 分析期间注入输入已变更，需重新 prepare + 分析" % sid)
            continue
        if cfg.get("track_all_inputs") and cfg.get("dependency_scope") != "declared" and not snapshot:
            frozen_inputs = str(shard.get("deps_hash") or "")
            frozen_tracked = list(shard.get("shard_inputs") or []) + tracked
            if not dependencies_current(module_dir, frozen_tracked, checklist, frozen_inputs):
                issues.append("%s: 分析期间输入已变更，需重新 prepare + 分析" % sid)
                continue
        if snapshot and not dependencies_current(module_dir, deps, checklist, snapshot) and shard.get("dependency_scope") != "declared":
            issues.append("%s: 依赖已变更，需重新 prepare + 分析" % sid)
            continue
        if not declared_deps and not snapshot and not deps_not_newer(module_dir, path, deps):
            issues.append("%s: 依赖晚于分析结果，需重新 prepare + 分析" % sid)
            continue
        shard["dependency_snapshot"] = dependency_input_hash(module_dir, deps, checklist)
        if shard.get("dependency_scope") == "declared":
            shard["dependency_tracking_version"] = 1 if use_regions else 0
            shard["dependency_file_hashes"] = dependency_file_hashes(module_dir, dependency_snapshot_paths(deps, read_json(path)))
            shard["dependency_changes"] = []
            shard["dependency_changes_known"] = True
        shard["finding_evidence_anchors"] = finding_evidence_anchors(module_dir, read_json(path))
        shard["result_sha256"] = file_sha256(path)
    if is_code and str(units.get("scope")) == "full":
        source_root = str(units.get("code_root") or "")
        recorded = {norm_source_path(x, source_root) for x in (units.get("source_files") or [])}
        current_files = code_source_files(units)
        current_set = {norm_path(x) for x in current_files}
        if current_set != recorded:
            issues.append("源码文件集已变化：需重新 prepare + 分析")
        src_issues: list[str] = []
        for shard in shards:
            sid = str(shard.get("id") or "")
            data = slice_data.get(sid)
            if not isinstance(data, dict):
                continue
            if shard.get("source_review"):
                src_issues.append("%s: 源码已变化待 targeted 复核（源码作候选、真实行号）" % sid)
                continue
            shard_path = paths["shards"] / (sid + ".json")
            committed = bool(str(shard.get("result_sha256") or "")) and shard_path.is_file() \
                and file_sha256(shard_path) == str(shard.get("result_sha256"))
            snapshot = shard.get("source_snapshot")
            old_hash = str(shard.get("source_snapshot_hash") or "")
            if committed and isinstance(snapshot, list) and not any(not isinstance(x, str) for x in snapshot) \
                    and _SOURCE_HASH_RE.fullmatch(old_hash):
                present = [p for p in snapshot if p in current_set]
                missing = [p for p in snapshot if p not in current_set]
                if missing or source_hash(present) != old_hash:
                    src_issues.append("%s: 源码内容已变化且未经 targeted 复核（源码作候选、真实行号）" % sid)
                continue
            if committed and (not isinstance(snapshot, list) or not _SOURCE_HASH_RE.fullmatch(old_hash)) \
                    and str(units.get("source_hash") or "") \
                    and source_hash(current_files) != str(units.get("source_hash") or ""):
                src_issues.append("%s: 源码内容已变化且缺片级快照，需 targeted 复核（源码作候选、真实行号）" % sid)
                continue
            subset = shard_source_subset(shard, data, recorded, source_root)
            shard["source_snapshot"] = subset
            shard["source_snapshot_hash"] = source_hash(subset)
            shard["source_review"] = False
        issues.extend(src_issues)
        if not src_issues and current_set == recorded:
            units["source_hash"] = source_hash(current_files)
    counts = {s: sum(1 for x in findings if x["severity"] == s) for s in SEVERITIES}

    merge_hash = compute_merge_hash(shards, paths["shards"])

    src_all = [str(x) for x in (units.get("source_files") or [])]
    src_set = {norm_path(x) for x in src_all}
    checked_ok = {norm_source_path(x, source_root) if is_code else norm_path(x) for x in checked_files} & src_set
    payload = {
        "version": 1,
        "stage": args.stage,
        "module": units.get("module") or module_dir.name,
        "scope": str(units.get("scope") or "full"),
        "merge_hash": merge_hash,
        "summary": {
            "total": len(findings),
            "p0": counts["P0"],
            "p1": counts["P1"],
            "p2": counts["P2"],
            "open_p0": counts["P0"],
            "shards": len(shards),
            "reported_shards": len(found_shards),
            "unknowns_total": len(unknown_rows),
            "unknowns_open": sum(1 for x in unknown_rows if x["disposition"] == "needs_input"),
            "source_files_total": len(src_all),
            "source_files_checked": len(checked_ok),
            "source_map_total": len(src_all),
            "source_map_covered": len(map_files & src_set),
        },
        "issues": issues,
        "unknowns": unknown_rows,
        "source_map": source_map_rows,
        "findings": findings,
    }
    if args.stage == "blueprint" and not issues:
        payload["shard_sha256"] = {sid: file_sha256(paths["shards"] / (sid + ".json"))
                                   for sid in sorted(found_shards)}
    def table(rows: list[dict]) -> list[str]:
        if not rows:
            return ["无", ""]
        out = ["| ID | 原子 | 类型 | 证据 | 说明 | 可修 |", "| --- | --- | --- | --- | --- | --- |"]
        for x in rows:
            out.append("| %s | %s | %s | %s | %s | %s |" % (
                cell(x["id"]), cell(x["atom_id"] or "—"), cell(x["kind"]),
                cell(x["evidence"]), cell(x["detail"]), "是" if x["fixable"] else "否"))
        out.append("")
        return out

    title = str(cfg.get("report_title") or "分析报告")
    if is_code:
        groups = (
            ("一", [x for x in findings if x["kind"] == "code"]),
            ("二", [x for x in findings if x["kind"] == "contract"]),
            ("三", [x for x in findings if x["kind"] in ("design", "requirement")]),
        )
        lines = [
            "# 代码全量分析（land-source）",
            "",
            "## 总判",
            "",
            "- scope: %s" % payload["scope"],
            "- dd_files: %d/%d" % (len(found_shards), len(shards)),
            "- src_files: %d/%d" % (len(checked_ok), len(src_all)),
            "- findings: %d（P0=%d / P1=%d / P2=%d）" % (len(findings), counts["P0"], counts["P1"], counts["P2"]),
            "- unknowns: %d（open=%d）" % (len(unknown_rows), payload["summary"]["unknowns_open"]),
            "- merge_hash: %s" % merge_hash,
            "",
        ]
        if issues:
            lines += ["## 结构问题", ""] + ["- %s" % x for x in issues] + [""]
        for label, rows in groups:
            lines += ["## %s · %s" % (label, "缺" if rows else "过"), ""] + table(rows)
        if is_code:
            by_file: dict[str, list[dict]] = {}
            for row in source_map_rows:
                if row.get("file"):
                    by_file.setdefault(norm_source_path(row["file"], source_root), []).append(row)
            lines += ["## 源码反向追溯", "", "| 源码 | 分片 | 状态 | dd / 符号 | 完整记录 |", "| --- | --- | --- | --- | --- |"]
            if not src_all:
                lines.append("| — | — | 未找到源码 | — | — |")
            for raw in src_all:
                rows = by_file.pop(norm_path(raw), [])
                if not rows:
                    lines.append("| %s | — | 未映射 | — | — |" % cell(rel(Path(raw)) if Path(raw).is_absolute() else raw))
                for row in rows:
                    lines.append("| %s | %s | %s | %s | %s |" % (
                        cell(row.get("file")), cell(row.get("shard")), cell(row.get("status")),
                        cell(", ".join(str(x) for x in (row.get("dd_refs") or [])) or "—"),
                        cell(json.dumps(row, ensure_ascii=False, sort_keys=True))))
            for rows in by_file.values():
                for row in rows:
                    lines.append("| %s | %s | %s | %s | %s |" % (
                        cell(row.get("file")), cell(row.get("shard")), cell(row.get("status")),
                        cell(", ".join(str(x) for x in (row.get("dd_refs") or [])) or "—"),
                        cell(json.dumps(row, ensure_ascii=False, sort_keys=True))))
            lines += ["", "> 反向追溯只核对引用/符号存在与格式，不代表实现语义正确；reuse_basis/waiver 需人工复核。", ""]
        if unknown_rows:
            lines += ["## 未决 unknown", "", "| 分片 | 项 | 处置 | 原因 |", "| --- | --- | --- | --- |"]
            lines += ["| %s | %s | %s | %s |" % (cell(x["shard"]), cell(x["item"]), x["disposition"], cell(x["reason"]))
                      for x in unknown_rows]
            lines.append("")
    else:
        lines = [
            "# %s（%s）" % (title, args.stage),
            "",
            "| 指标 | 值 |",
            "| --- | --- |",
            "| 分片 | %d |" % len(shards),
            "| 已报告分片 | %d |" % len(found_shards),
            "| findings | %d |" % len(findings),
            "| P0 | %d |" % counts["P0"],
            "| P1 | %d |" % counts["P1"],
            "| P2 | %d |" % counts["P2"],
            "| unknowns | %d（open=%d） |" % (len(unknown_rows), payload["summary"]["unknowns_open"]),
            "",
        ]
        if issues:
            lines += ["## 结构问题", ""] + ["- %s" % x for x in issues] + [""]
        p0 = [x for x in findings if x["severity"] == "P0"]
        lines += ["## P0（%d）" % len(p0), ""] + table(p0)

        p1 = [x for x in findings if x["severity"] == "P1"]
        lines += ["## P1（%d）" % len(p1), ""]
        if not p1:
            lines += ["无", ""]
        else:
            p1_by_file: dict[str, list[dict]] = {}
            for x in p1:
                key = re.sub(r":\d+$", "", canonical_evidence(module_dir, x.get("evidence"))) or "未落"
                p1_by_file.setdefault(key, []).append(x)
            for key in sorted(p1_by_file):
                rows = p1_by_file[key]
                lines += ["### %s（%d）" % (key, len(rows)), ""]
                for x in rows:
                    lines.append("- %s [%s] %s（%s）" % (
                        x["id"], x.get("atom_id") or "—", x.get("detail") or "",
                        "可修" if x.get("fixable") else "不可修"))
                lines.append("")

        p2 = [x for x in findings if x["severity"] == "P2"]
        lines += ["## P2（%d）" % len(p2), ""]
        if not p2:
            lines += ["无", ""]
        else:
            p2_by_file: dict[str, list[str]] = {}
            for x in p2:
                key = re.sub(r":\d+$", "", canonical_evidence(module_dir, x.get("evidence"))) or "未落"
                p2_by_file.setdefault(key, []).append(str(x["id"]))
            lines += ["| 证据文件 | 条数 | IDs |", "| --- | --- | --- |"]
            for key in sorted(p2_by_file):
                ids = p2_by_file[key]
                lines.append("| %s | %d | %s |" % (cell(key), len(ids), ", ".join(ids)))
            lines += ["", "> P2 明细见 `analysis/findings.json`。", ""]
        if unknown_rows:
            lines += ["## 未决 unknown", "", "| 分片 | 项 | 处置 | 原因 |", "| --- | --- | --- | --- |"]
            lines += ["| %s | %s | %s | %s |" % (cell(x["shard"]), cell(x["item"]), x["disposition"], cell(x["reason"]))
                      for x in unknown_rows]
            lines.append("")
    fix_lines = ["# 设计修复清单（%s）" % args.stage, ""]
    for kind in ("requirement", "design", "contract", "code"):
        rows = [x for x in findings if x["kind"] == kind and x["fixable"]]
        if not rows:
            continue
        fix_lines += ["## %s" % kind, "",
                      "| ID | 原子 | 严重度 | 分片 | 证据 | 建议 |",
                      "| --- | --- | --- | --- | --- | --- |"]
        for x in rows:
            fix_lines.append("| %s | %s | %s | %s | %s | %s |" % (
                cell(x["id"]), cell(x["atom_id"] or "—"), x["severity"],
                cell(x.get("shard") or "—"),
                cell(x["evidence"]), cell("多来源：Agent 核对 sources" if len(x.get("sources") or []) > 1 else x["suggest"] or "—")))
        fix_lines.append("")
    dispatch = redispatch_lines(findings, args.stage)
    if dispatch:
        fix_lines += dispatch + [""]
    groups = fix_group_lines(findings)
    if groups:
        fix_lines += groups
    conflicting_repairs = [item for item in findings if item.get("conflicts")]
    if conflicting_repairs:
        fix_lines += ["## 待人工判定", ""]
        for item in conflicting_repairs:
            fix_lines.append("- %s：人工或 Agent 判定可修归属，核对 sources 并更新源分片后重新合并。" % cell(item["id"]))
        fix_lines.append("")
    open_unknowns = [x for x in unknown_rows if x["disposition"] == "needs_input"]
    if open_unknowns:
        fix_lines += ["## 待输入 unknown", "", "| 分片 | 项 | 原因 |", "| --- | --- | --- |"]
        fix_lines += ["| %s | %s | %s |" % (cell(x["shard"]), cell(x["item"]), cell(x["reason"]))
                      for x in open_unknowns]
        fix_lines.append("")
    if len(fix_lines) == 2:
        fix_lines += ["无可修项。"]
    report_bytes = ("\n".join(lines) + "\n").encode("utf-8")
    fix_bytes = ("\n".join(fix_lines) + "\n").encode("utf-8")
    units_bytes = yaml.safe_dump(units, allow_unicode=True, sort_keys=False).encode("utf-8")
    payload["output_sha256"] = {
        "units": hashlib.sha256(units_bytes).hexdigest(),
        "report": hashlib.sha256(report_bytes).hexdigest(),
        "fix_plan": hashlib.sha256(fix_bytes).hexdigest(),
        "config": analysis_config_hash(cfg),
    }
    if args.stage == "blueprint" and "shard_sha256" in payload:
        core = {key: value for key, value in payload.items() if key not in ("content_sha256", "output_sha256")}
        payload["content_sha256"] = hashlib.sha256(json.dumps(core, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    conflicts = publication_conflicts(paths)
    if conflicts:
        for item in conflicts:
            print("- " + item)
        print("FAIL merge stage=%s 拒绝覆盖非本工具产物，原文件保留；若要重跑请先备份并移走旧报告" % args.stage)
        return 1
    outputs = []
    if shards:
        outputs.append((paths["units"], units_bytes))
    outputs.extend([(paths["report"], report_bytes), (paths["fix_plan"], fix_bytes),
                    (paths["findings"], (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))])
    # 提交前先留上一代快照，再按序写四文件；任一步失败都不写代际记录，半写由 check 发现。
    try:
        snapshot_current_generation(paths)
    except (OSError, ValueError) as exc:
        print("FAIL merge stage=%s：%s" % (args.stage, exc))
        return 1
    publish_analysis(outputs)
    try:
        record = build_generation_record(paths, cfg, str(units.get("scope") or "full"))
    except OSError as exc:
        print("FAIL merge stage=%s 写入后无法核对四文件：%s" % (args.stage, exc))
        return 1
    verify_issues = verify_generation(paths, record)
    if verify_issues:
        for item in verify_issues:
            print("- " + item)
        print("FAIL merge stage=%s 写入后核对失败，未提交代际记录；需重新 merge 或 --recover" % args.stage)
        return 1
    try:
        snapshot_record_generation(paths, record)
    except (OSError, ValueError) as exc:
        print("FAIL merge stage=%s 新代快照校验失败，未提交代际记录：%s" % (args.stage, exc))
        return 1
    write_generation(paths, record)

    status = "FAIL" if issues or counts["P0"] else "OK"
    print("%s merge stage=%s findings=%d p0=%d issues=%d report=%s" % (
        status, args.stage, len(findings), counts["P0"], len(issues), paths["report"]))
    return 1 if issues or counts["P0"] else 0


def fix_group_lines(findings: list[dict]) -> list[str]:
    groups: dict[str, dict] = {}
    for item in findings:
        if not isinstance(item, dict) or not item.get("fixable"):
            continue
        evidence = str(item.get("evidence") or "")
        key = re.sub(r":\d+$", "", evidence) or str(item.get("shard") or "?")
        group = groups.setdefault(key, {"ids": [], "atoms": set()})
        if item.get("id"):
            group["ids"].append(str(item["id"]))
        if item.get("atom_id"):
            group["atoms"].add(str(item["atom_id"]))
    if not groups:
        return []
    lines = ["## 修复分组（同一文件集一次修）", "",
             "| 文件 | findings | atoms |", "| --- | --- | --- |"]
    for key in sorted(groups):
        group = groups[key]
        lines.append("| %s | %s | %s |" % (
            cell(key), ", ".join(sorted(group["ids"])), ", ".join(sorted(group["atoms"])) or "—"))
    lines.append("")
    return lines


def finding_owner(evidence: str) -> str:
    """从 evidence 文件名反推 dd 归属 type（dd_step_X.md -> X；dd_X.md -> X；其它 -> 空）。"""
    name = Path(str(evidence or "").split(":", 1)[0]).name
    if name.startswith("dd_step_") and name.endswith(".md"):
        return name[len("dd_step_"):-3]
    if name.startswith("dd_") and name.endswith(".md"):
        return name[3:-3]
    return ""


_OWNER_SKILL_CACHE: dict[str, tuple[dict[str, str], str]] = {}


def _owner_skill_map(stage: str) -> tuple[dict[str, str], str]:
    """(type -> skill, 承载 dd_step_<type> 的 skill)：按该阶段 skill yaml 的 modules[].type / output 动态建立。"""
    if stage in _OWNER_SKILL_CACHE:
        return _OWNER_SKILL_CACHE[stage]
    repo = None
    for parent in Path(__file__).resolve().parents:
        if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()):
            repo = parent
            break
    out: dict[str, str] = {}
    step_skill = ""
    base = stage_skill_root(stage)
    if repo and base and base.is_dir():
        for skill_md in base.rglob("SKILL.md"):
            parts = skill_md.relative_to(base).parts
            if "server" not in parts:
                continue
            skill = skill_md.parent.name
            yaml_dir = skill_md.parent / "references" / "yaml"
            if not yaml_dir.is_dir():
                continue
            for ypath in yaml_dir.rglob("*.yaml"):
                try:
                    doc = yaml.safe_load(ypath.read_text(encoding="utf-8-sig")) or {}
                except Exception:  # noqa: BLE001
                    continue
                for mod in doc.get("modules") or []:
                    if not isinstance(mod, dict):
                        continue
                    typ = str(mod.get("type") or "").strip()
                    output = str(mod.get("output") or "")
                    if typ and "<" not in typ:
                        out.setdefault(typ, skill)
                    if "dd_step_<type>" in output:
                        step_skill = step_skill or skill
    _OWNER_SKILL_CACHE[stage] = (out, step_skill)
    return _OWNER_SKILL_CACHE[stage]


def owner_skill(owner: str, stage: str = "blueprint", is_step: bool = False) -> str:
    """归属 type -> 该阶段负责详设的 skill（数据来自 skill yaml，不写死 skill 名）。"""
    if not owner:
        return ""
    mapping, step_skill = _owner_skill_map(stage)
    if is_step:
        return step_skill or mapping.get(owner, "")
    return mapping.get(owner, "")


def redispatch_lines(findings: list[dict], stage: str = "blueprint") -> list[str]:
    """按 (skill, type) 聚合可修项，产出 REDISPATCH 行；回上游项单独列出。"""
    if stage != "blueprint":
        return []
    groups: dict[str, list[str]] = {}
    upstream: list[str] = []
    conflicts: list[str] = []
    for item in findings:
        if item.get("conflicts"):
            conflicts.append(str(item.get("id") or "?"))
            continue
        if not item.get("fixable"):
            upstream.append(str(item.get("id") or "?"))
            continue
        evidence = str(item.get("evidence") or "")
        owner = finding_owner(evidence)
        is_step = Path(evidence.split(":", 1)[0]).name.startswith("dd_step_")
        skill = owner_skill(owner, stage, is_step)
        if not skill:
            upstream.append(str(item.get("id") or "?"))
            continue
        groups.setdefault(skill, [])
        if owner not in groups[skill]:
            groups[skill].append(owner)
    lines = ["## 按 type 派发", "", "| skill | type |", "| --- | --- |"]
    for skill in sorted(groups):
        lines.append("| %s | %s |" % (skill, ", ".join(sorted(groups[skill]))))
    if upstream:
        lines += ["", "不可修（回上游）：%s" % ", ".join(upstream[:20])]
    if conflicts:
        lines += ["", "可修归属待人工判定：%s" % ", ".join(conflicts[:20])]
    for skill in sorted(groups):
        lines.append("REDISPATCH: %s:%s" % (skill, ",".join(sorted(groups[skill]))))
    return lines


def apply_p0_gate(findings: list[dict], issues: list[str], notes: list[str], allow_p0: bool = False) -> None:
    """P0 阻断；仅调试可降为提醒，禁止据此收口。"""
    p0 = [x for x in findings if isinstance(x, dict) and x.get("severity") == "P0"]
    if not p0:
        return
    ids = ", ".join(str(x.get("id") or "?") for x in p0)
    if allow_p0:
        notes.append("P0 未清但显式 --allow-p0（仅调试，禁止收口）：%s" % ids)
    else:
        issues.append("仍有 P0：%s" % ids)


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_review_manifest(path: Path):
    class UniqueLoader(yaml.SafeLoader):
        def construct_mapping(self, node, deep=False):
            self.flatten_mapping(node)
            seen = set()
            for key_node, _ in node.value:
                key = self.construct_object(key_node, deep=deep)
                try:
                    if key in seen:
                        raise ValueError("语义裁定 YAML 含重复键：%s" % key)
                    seen.add(key)
                except TypeError as exc:
                    raise ValueError("语义裁定 YAML 键无效") from exc
            return super().construct_mapping(node, deep=deep)

    return yaml.load(read_text(path), Loader=UniqueLoader)


def review_gate(problems: list[str], findings: list[dict]) -> tuple[list[str], list[str]]:
    """语义裁定未写完或未放行即阻断，不因没有 P0 放行。"""
    del findings
    if not problems:
        return [], []
    return problems, []


_DEFER_MARKERS = (
    "needs_input",
    "待确认",
    "待产品",
    "产品确认",
    "产品补齐",
    "不得臆造",
    "详设阶段",
    "详设再复核",
)
_GAP_MARKERS = ("原文未写", "（缺口）", "(缺口)")
_FIX_ID = re.compile(r"^F-\d+$")
_DELETE_SPAN = re.compile(r"删除\s*([^，。；\s]{2,40})")


def _review_evidence_line(module_dir: Path | None, evidence: str) -> str:
    """读裁定依据的那一行。文件不在本模块里就当空，不把缺文件当成业务失败。"""
    if module_dir is None:
        return ""
    text = str(evidence or "").strip()
    path_part, sep, line_part = text.rpartition(":")
    if not sep or not line_part.isdigit():
        return ""
    line_no = int(line_part)
    try:
        path = resolve_input(module_dir, path_part)
        if not path.is_file():
            return ""
        lines = read_text(path).splitlines()
    except (OSError, UnicodeError, ValueError):
        return ""
    if not 1 <= line_no <= len(lines):
        return ""
    return lines[line_no - 1]


def _fix_plan_deletions(fix_plan_path: Path | None) -> dict[str, str]:
    """修复清单里「删除 …」的对象。只认 finding 表，不读待输入段。"""
    if fix_plan_path is None or not fix_plan_path.is_file():
        return {}
    try:
        text = read_text(fix_plan_path)
    except (OSError, UnicodeError, ValueError):
        return {}
    found: dict[str, str] = {}
    for raw in text.splitlines():
        cells = [cell.strip() for cell in raw.strip().strip("|").split("|")]
        if len(cells) < 6 or not _FIX_ID.match(cells[0]):
            continue
        suggestion = cells[-1]
        if "删除" not in suggestion:
            continue
        matched = _DELETE_SPAN.search(suggestion)
        if not matched:
            continue
        token = matched.group(1).strip()
        if token in {"该行", "此行", "这一行", "对应行"}:
            continue
        found[cells[0]] = token
    return found


def semantic_review_close_issues(entries: list, *, module_dir: Path | None = None,
                                 fix_plan_path: Path | None = None) -> list[str]:
    """accepted 必须已经收口：未决词、依据行上的缺口、未落地的删除建议都不能过。"""
    problems = []
    deletions = _fix_plan_deletions(fix_plan_path)
    for row in entries:
        if not isinstance(row, dict) or row.get("status") != "accepted":
            continue
        ref = str(row.get("ref") or "")
        decision = str(row.get("decision") or "")
        if any(marker in decision for marker in _DEFER_MARKERS):
            problems.append("未决口径不能标 accepted：%s" % ref)
        line = _review_evidence_line(module_dir, str(row.get("evidence") or ""))
        if line and any(marker in line for marker in _GAP_MARKERS):
            problems.append("依据行仍登记缺口，不能 accepted：%s" % ref)
        token = deletions.get(ref)
        if token and line and token in line:
            problems.append("修复清单要求删除的内容仍在依据行：%s" % ref)
    return problems


def semantic_review_issues(findings_path: Path, manifest_path: Path, run_id: str, *, require_all: bool = True,
                           module_dir: Path | None = None, fix_plan_path: Path | None = None) -> list[str]:
    """核对人或 Agent 已提交的裁定与报告，不推断业务结论。"""
    if not findings_path.is_file() or not manifest_path.is_file():
        return ["缺语义分析报告或运行清单"]
    try:
        payload = read_analysis_json(findings_path)
        manifest = read_review_manifest(manifest_path)
    except (OSError, ValueError, yaml.YAMLError):
        return ["语义裁定或报告无法读取"]
    if not isinstance(payload, dict) or not isinstance(manifest, dict):
        return ["语义裁定或报告顶层必须是对象"]
    review = manifest.get("semantic_review")
    if not isinstance(review, dict):
        return ["语义裁定必须是对象"]
    findings = payload.get("findings")
    unknowns = payload.get("unknowns")
    if not isinstance(findings, list) or any(not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"].strip() for row in findings):
        return ["语义分析报告 findings 格式错误"]
    if not isinstance(unknowns, list) or any(not isinstance(row, dict) for row in unknowns):
        return ["语义分析报告 unknowns 格式错误"]
    problems = []
    if not run_id or review.get("run_id") != run_id:
        problems.append("语义裁定运行标识不匹配")
    if review.get("findings_sha256") != file_sha256(findings_path):
        problems.append("语义裁定与当前分析报告不匹配")
    if not isinstance(review.get("reviewer"), str) or not review["reviewer"].strip():
        problems.append("语义裁定缺核对人")
    expected = {row["id"] for row in findings}
    if len(expected) != len(findings):
        problems.append("语义分析报告 finding ID 重复")
    expected.update("unknown:%d" % i for i, _ in enumerate(unknowns))
    expected.discard("")
    entries = review.get("items")
    if not isinstance(entries, list):
        return problems + ["语义裁定 items 必须为列表"]
    refs = set()
    for row in entries:
        if not isinstance(row, dict):
            problems.append("语义裁定项必须为对象")
            continue
        ref = row.get("ref")
        if not isinstance(ref, str) or not ref.strip():
            problems.append("语义裁定项缺有效引用")
            continue
        if ref in refs or ref not in expected:
            problems.append("语义裁定项重复或不存在：%s" % ref)
        refs.add(ref)
        if row.get("status") != "accepted":
            problems.append("语义裁定项未放行：%s" % ref)
        if not isinstance(row.get("evidence"), str) or not row["evidence"].strip():
            problems.append("语义裁定项缺依据：%s" % ref)
        if not isinstance(row.get("decision"), str) or not row["decision"].strip():
            problems.append("语义裁定项缺结论：%s" % ref)
    if require_all:
        for ref in sorted(expected - refs):
            problems.append("语义裁定项未核对：%s" % ref)
    problems.extend(semantic_review_close_issues(entries, module_dir=module_dir, fix_plan_path=fix_plan_path))
    return problems


def design_legacy_review_issues(module_dir: Path, findings_path: Path, manifest_path: Path, run_id: str, review: dict) -> list[str]:
    """旧裁定只复用可核对的当前证据；跨代须逐项重新核实。"""
    items = review.get("items")
    if items is None or items == []:
        return []
    if not isinstance(items, list):
        return ["语义裁定 items 必须为列表"]
    try:
        same_generation = review.get("findings_sha256") == file_sha256(findings_path)
        issues = semantic_review_issues(findings_path, manifest_path, run_id, require_all=False) if same_generation else []
        if not same_generation and any(isinstance(item, dict) and item.get("status") != "accepted" for item in items):
            issues.append("语义裁定与当前分析报告不匹配")
        refs = [item.get("ref") for item in items if isinstance(item, dict)]
        if len(refs) != len(set(ref for ref in refs if isinstance(ref, str))):
            issues.append("语义裁定项重复或引用无效")
        current = read_analysis_json(findings_path)
        units = read_review_manifest(findings_path.parent / "units.yaml")
        for item in items:
            if not isinstance(item, dict) or item.get("status") != "accepted":
                if isinstance(item, dict) and item.get("status") != "accepted":
                    issues.append("语义裁定项未放行：%s" % item.get("ref"))
                elif not isinstance(item, dict):
                    issues.append("语义裁定项格式错误")
                continue
            ref = item.get("ref")
            if not isinstance(ref, str) or ref.startswith("unknown:") or not ref.strip():
                issues.append("旧裁定须由 Agent 核实迁移：%s" % ref)
                continue
            if not same_generation:
                binding = item.get("finding")
                if (not run_id or review.get("run_id") != run_id or not isinstance(review.get("reviewer"), str) or not review["reviewer"].strip()
                        or item.get("rechecked_run_id") != run_id or not isinstance(item.get("rechecked_by"), str) or not item["rechecked_by"].strip()
                        or not isinstance(item.get("decision"), str) or not item["decision"].strip() or not isinstance(binding, dict)):
                    issues.append("旧 finding 来源无法验证，须逐项重新核实：%s" % ref)
                    continue
                if item.get("ref") != binding.get("id"):
                    issues.append("旧引用无可信来源；请保留原记录并对当前 finding 单项重核：%s" % ref)
                    continue
                fact = {key: value for key, value in binding.items() if key != "id"}
                same = [row for row in current.get("findings", []) if isinstance(row, dict) and {k: v for k, v in row.items() if k != "id"} == fact]
                if len(same) != 1:
                    issues.append("旧 finding 已变化或无法唯一重绑定：%s" % ref)
                    continue
                matched_finding = same[0]
            else:
                matching = [row for row in current.get("findings", []) if isinstance(row, dict) and row.get("id") == ref]
                if len(matching) != 1:
                    continue
                matched_finding = matching[0]
            match = re.fullmatch(r"(.+):(\d+)", item.get("evidence", "")) if isinstance(item.get("evidence"), str) else None
            if not match:
                issues.append("finding 裁定缺文件行依据：%s" % ref)
                continue
            source = resolve_input(module_dir, match.group(1)).resolve()
            line = int(match.group(2))
            try:
                source_shards = {row.get("shard") for row in (matched_finding.get("sources") or []) if isinstance(row, dict)}
                source_shards.add(matched_finding.get("shard"))
                registered = {digest for unit in units.get("shards", []) if unit.get("id") in source_shards
                              for name, digest in (unit.get("dependency_file_hashes") or {}).items()
                              if resolve_input(module_dir, name).resolve() == source}
                lines = read_text(source).splitlines()
                if not 1 <= line <= len(lines) or not lines[line - 1].strip() or dependency_file_hashes(module_dir, [str(source)])[str(source)] not in registered:
                    raise ValueError("依据未绑定当前快照")
            except (OSError, ValueError, UnicodeError):
                issues.append("finding 裁定依据无效或版本未绑定：%s" % ref)
        return issues
    except (OSError, ValueError, TypeError, AttributeError, yaml.YAMLError):
        return ["语义裁定与当前分析报告不匹配，旧报告无法核实"] + [
            "语义裁定项未放行：%s" % row.get("ref") for row in items
            if isinstance(row, dict) and row.get("status") != "accepted"]


def design_unknown_review_issues(module_dir: Path, unknowns: list[dict], review, run_id: str) -> list[str]:
    """只核验逐项裁定与依据的绑定，不推断业务结论。"""
    pending = [row for row in unknowns if row.get("disposition") == "needs_input"]
    if not pending and not (isinstance(review, dict) and "unknown_items" in review):
        return []
    if not isinstance(review, dict):
        return ["needs_input 未经 Agent 判定：%s" % row.get("item") for row in pending]
    problems = []
    entries = review.get("unknown_items")
    if not isinstance(entries, list):
        return ["needs_input 未经 Agent 判定：%s" % row.get("item") for row in pending] or ["unknown_items 必须为列表"]
    if not run_id or review.get("run_id") != run_id:
        problems.append("unknown 裁定运行标识不匹配")
    if not isinstance(review.get("reviewer"), str) or not review["reviewer"].strip():
        problems.append("unknown 裁定缺 Agent 身份")
    for row in pending:
        matches = [entry for entry in entries if isinstance(entry, dict) and entry.get("unknown") == row]
        label = "%s: %s" % (row.get("shard"), row.get("item"))
        if pending.count(row) != 1 or len(matches) != 1:
            problems.append("needs_input 未唯一判定：%s" % label)
            continue
        entry = matches[0]
        if entry.get("status") != "accepted":
            problems.append("needs_input 未放行：%s" % label)
        if not isinstance(entry.get("decision"), str) or not entry["decision"].strip():
            problems.append("needs_input 缺判定结论：%s" % label)
        evidence = entry.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            problems.append("needs_input 缺依据：%s" % label)
            continue
        for source in evidence:
            if (not isinstance(source, dict) or not isinstance(source.get("path"), str)
                    or not source["path"].strip() or type(source.get("line")) is not int
                    or source["line"] < 1):
                problems.append("needs_input 依据格式错误：%s" % label)
                continue
            try:
                path = resolve_input(module_dir, source["path"])
                lines = read_text(path).splitlines()
                fragment = source.get("text")
                if isinstance(fragment, str) and fragment.strip():
                    parts = fragment.splitlines()
                    matches = [i for i in range(len(lines) - len(parts) + 1) if lines[i:i + len(parts)] == parts]
                    valid = len(matches) == 1
                else:
                    valid = isinstance(source.get("sha256"), str) and file_sha256(path) == source["sha256"] and source["line"] <= len(lines) and bool(lines[source["line"] - 1].strip())
                if not valid:
                    problems.append("needs_input 依据已变更或行无效：%s" % label)
            except (OSError, UnicodeError, ValueError):
                problems.append("needs_input 依据无法读取：%s" % label)
    for entry in entries:
        if not isinstance(entry, dict):
            problems.append("unknown 裁定项格式错误")
        elif entry.get("status") != "accepted" and entry.get("unknown") not in pending:
            problems.append("unknown 裁定未放行，须核实旧记录：%s" % entry.get("unknown"))
    return problems


def check(args) -> int:
    module_dir = resolve_module_dir(args.module_dir)
    cfg = load_stage(args.stage, Path(args.config))
    paths = stage_paths(module_dir, cfg, getattr(args, "analysis_dir", ""))
    issues: list[str] = []
    notes: list[str] = []
    allow_p0 = (args.stage != "blueprint" and bool(getattr(args, "allow_p0", False))
                and not bool(getattr(args, "strict_p0", False)))
    for raw in missing_declared_inputs(module_dir, cfg):
        issues.append("缺必需分析输入：%s" % raw)
    current_checklist = list(cfg.get("checklist") or [])

    for key, label in (("units", "分片清单"), ("report", "分析报告"), ("findings", "findings"), ("fix_plan", "修复清单")):
        if not paths[key].is_file():
            issues.append("缺%s：%s" % (label, paths[key]))
    units = analysis_units(paths, args.stage, code=bool(cfg.get("code")), args=args)
    if units is None:
        return 1
    issues.extend(generation_issues(paths, cfg, units))
    if cfg.get("code") and getattr(args, "gate", False) and units["scope"] != "full":
        issues.append("正式分析闸门不接受 sample，须完成 full 分析")
    if units and current_checklist != list(units.get("checklist") or []):
        issues.append("分析检查项已变化：需重新 prepare + 分析")
    if cfg.get("code") and paths["report"].is_file():
        try:
            scopes = re.findall(r"(?m)^- scope:\s*(\S+)\s*$", read_text(paths["report"]))
            if scopes != [units.get("scope") or "full"]:
                issues.append("分析报告 scope 与分片清单不一致")
        except OSError as exc:
            issues.append("分析报告 scope 无法读取：%s" % exc)
    shards = units["shards"]
    if units:
        shard_definitions = build_shards(module_dir, cfg)
        issues.extend(required_shard_issues(module_dir, shard_definitions))
        current_shards = {str(s.get("id")): set(s.get("inputs") or []) for s in shard_definitions}
        expected = {str(s.get("id")): s for s in shards}
        if set(current_shards) != set(expected):
            issues.append("分片集合已变化：需重新 prepare + 分析")
        else:
            for sid, unit in expected.items():
                old = set(unit.get("shard_inputs") or [])
                if old and current_shards.get(sid) != old:
                    issues.append("%s: 分片输入文件集合已变化，需重新 prepare + 分析" % sid)
        current_context, missing_context = context_inputs(module_dir, cfg)
        if set(current_context) != set(units.get("context") or []):
            issues.append("共享 context 集合已变化：需重新 prepare + 分析")
        if cfg.get("track_all_inputs"):
            definitions = {str(s.get("id")): s for s in shard_definitions}
            declared_scope = cfg.get("dependency_scope") == "declared"
            graph, _ = cross_step_groups(module_dir, configured_inputs(module_dir, cfg, shard_definitions[0], current_context)) if args.stage == "blueprint" and not declared_scope and shard_definitions and not missing_context else ({}, "")
            for sid, unit in expected.items():
                if sid in definitions and set(unit.get("inputs") or []) != set(configured_inputs(module_dir, cfg, definitions[sid], current_context)):
                    issues.append("%s: 注入输入集合已变化，需重新 prepare + 分析" % sid)
                tracked = [] if declared_scope else tracked_analysis_inputs(module_dir, cfg, unit.get("inputs") or [], unit.get("shard_inputs") or [], graph)
                if unit.get("dependency_scope", "") != cfg.get("dependency_scope", "") or ("tracked_inputs" in unit and set(unit["tracked_inputs"]) != set(tracked)):
                    issues.append("%s: 依赖范围已变化，需重新 prepare + 分析" % sid)
    checklist = list(units.get("checklist") or [])
    if args.stage == "contract" and cfg.get("dependency_scope") != "declared":
        current_context, _ = context_inputs(module_dir, cfg)
        if units.get("shared_context_hash") != inputs_hash(module_dir, current_context, checklist):
            issues.append("共享 context 内容已变化或缺快照：需重新 prepare + 分析")
    checked_files: set[str] = set()
    source_map_rows: list[dict] = []
    slice_data: dict[str, dict] = {}
    decisions_by_key: dict[tuple, list[dict]] = {}
    rebuilt: dict[tuple, dict] = {}
    rebuilt_unknowns: list[dict] = []
    reported_shards = set()
    expected = {str(shard.get("id") or ""): shard for shard in shards}
    expected_names = {sid + ".json" for sid in expected}
    for path in sorted_shard_paths(paths["shards"].glob("*.json")):
        if path.name != "_template.json" and path.name not in expected_names:
            issues.append("%s: 未登记分片文件或文件名与 shard 不一致" % path.name)

    for shard in sorted(shards, key=lambda item: str(item.get("id") or "") + ".json"):
        sid = str(shard.get("id") or "")
        shard_path = paths["shards"] / ("%s.json" % sid)
        if not shard_path.is_file():
            issues.append("缺分片结果：%s" % sid)
            continue
        try:
            data = read_analysis_json(shard_path)
            if not isinstance(data, dict):
                raise ValueError("JSON 顶层必须是对象")
        except (OSError, ValueError) as exc:
            issues.append("%s: JSON 无法读取：%s" % (sid, exc))
            continue
        if str(data.get("shard") or "") == sid:
            reported_shards.add(sid)
            slice_data[sid] = data
        raw_findings = data.get("findings")
        if not isinstance(raw_findings, list):
            issues.append("%s: findings 必须是列表" % sid)
            raw_findings = []
        for raw in raw_findings:
            if not isinstance(raw, dict):
                issues.append("%s: findings 项必须是对象" % sid)
                continue
            input_issues = finding_input_issues(raw, sid)
            issues.extend(input_issues)
            issues.extend(spec_line_evidence_issues(raw, sid, args.stage))
            if not input_issues:
                item = normalize_finding(raw, sid)
                decisions_by_key.setdefault(finding_key(module_dir, item), []).append(item)
                add_merged_finding(module_dir, rebuilt, raw, sid, expected)
                if item["severity"] == "P0":
                    apply_p0_gate([{"id": sid, "severity": "P0"}], issues, notes,
                                  allow_p0)
        allowed = cite_inputs(module_dir, args.stage, list(shard.get("inputs") or []))
        issues.extend("%s: %s" % (sid, issue) for issue in
                      declared_dependency_issues(module_dir, data, allowed))
        issues.extend("%s: %s" % (sid, issue) for issue in required_dependency_issues(module_dir, data, shard))
        if shard.get("dependency_scope") == "declared" or "dependency_regions" in data:
            issues.extend("%s: %s" % (sid, issue) for issue in dependency_region_issues(module_dir, data, allowed))
        tracked = list(shard.get("tracked_inputs", shard.get("inputs") or [])) if cfg.get("track_all_inputs") else []
        deps = shard_dependencies(module_dir, shard_path, list(shard.get("shard_inputs") or []), tracked,
                                  region_evidence=shard.get("dependency_scope") == "declared" and shard.get("dependency_tracking_version") == 1,
                                  evidence_anchors=shard.get("finding_evidence_anchors"),
                                  peer_files=blanket_peer_files(module_dir, cfg, args.stage))
        snapshot = str(shard.get("dependency_snapshot") or "")
        if args.stage == "blueprint" and shard.get("dependency_scope") == "declared":
            changes = changed_declared_dependencies(module_dir, shard)
            if changes:
                issues.append("%s: 依赖变化待 Agent 复核：%s" % (sid, ", ".join(sorted(changes))))
        if snapshot and not dependencies_current(module_dir, deps, checklist, snapshot) and shard.get("dependency_scope") != "declared":
            issues.append("%s: 依赖已变更，需重新 prepare + 分析" % sid)
        for key in ("shard", "stage", "inputs_hash", "checked", "unknowns", "findings"):
            if key not in data:
                issues.append("%s: 缺字段 %s" % (sid, key))
        if str(data.get("shard") or "") != sid:
            issues.append("%s: shard 与 units 不一致" % sid)
        if str(data.get("stage") or "") != args.stage:
            issues.append("%s: stage 与 %s 不一致" % (sid, args.stage))
        if first_result_pending(args, shard):
            issues.extend(initial_snapshot_issues(module_dir, paths, shard, data, shard_path))
        else:
            issues.extend(initial_provenance_issues(module_dir, paths, shard, data, args.stage))
            if args.stage == "blueprint":
                issues.extend("%s: %s" % (sid, error) for error in closed_unknown_anchor_issues(module_dir, shard, data))
        rewrite = full_rewrite_issue(shard, data, shard_path, args.stage)
        if rewrite:
            issues.append(rewrite)
        current_hash = current_inputs_hash(module_dir, shard, checklist)
        has_prior = bool(str(shard.get("previous_output") or "")) or bool(data.get("findings") or data.get("checked"))
        action = refresh_action(has_prior, args.stage)
        if current_hash != str(shard.get("inputs_hash") or ""):
            issues.append("%s: 输入已变更，%s" % (sid, action))
        if not shard_hash_matches(
            module_dir,
            list(shard.get("shard_inputs") or []),
            list(shard.get("inputs") or []),
            checklist,
            data.get("inputs_hash"),
        ):
            issues.append("%s: inputs_hash 不一致，%s" % (sid, action))
        checked = data.get("checked")
        if not isinstance(checked, list):
            issues.append("%s: checked 必须是列表" % sid)
        else:
            checked_keys = {_norm_check(x) for x in checked}
            missing = [x for x in checklist if _norm_check(x) not in checked_keys]
            if missing:
                issues.append("%s: checked 未覆盖检查项：%s" % (sid, "、".join(missing)))
        if cfg.get("code"):
            issues.extend(shard_checked_map_issues(data, str(units.get("code_root") or ""), sid))
            files = data.get("checked_files")
            if not isinstance(files, list) or (not files and data.get("source_scope") != "empty") or any(not isinstance(x, str) or not x.strip() for x in files):
                issues.append("%s: land-source checked_files 必须是非空文本列表" % sid)
            else:
                checked_files.update(files)
            raw_map = data.get("source_map")
            if not isinstance(raw_map, list) or (not raw_map and data.get("source_scope") != "empty"):
                issues.append("%s: land-source 必须提供 source_map" % sid)
            else:
                for row in raw_map:
                    row_issues = source_map_input_issues(row, sid)
                    if row_issues:
                        issues.extend(row_issues)
                        continue
                    item = source_map_with_shard(row, sid)
                    source_map_rows.append(item)
        unknowns = data.get("unknowns")
        if not isinstance(unknowns, list):
            issues.append("%s: unknowns 必须是列表" % sid)
            unknowns = []
        for raw in unknowns:
            unknown_issues = shard_unknown_issues(raw, sid)
            if args.stage == "blueprint":
                unknown_issues += design_unknown_structure_issues(raw, sid)
            issues.extend(unknown_issues)
            if unknown_issues:
                continue
            raw_unknown = normalize_shard_unknown(raw)
            rebuilt_unknowns.append({"shard": sid, **raw_unknown})
            disposition = str(raw_unknown.get("disposition") or "")
            if disposition == "needs_input":
                if args.stage != "blueprint":
                    notes.append("%s: unknown 待确认：%s" % (sid, raw_unknown.get("item")))
            elif disposition not in ("accepted", "not_applicable"):
                issues.append("%s: unknown 未处置：%r" % (sid, raw_unknown))

    if cfg.get("code") and str(units.get("scope")) == "full":
        issues.extend(code_source_current_issues(units, list(shards)))
    for key, decisions in decisions_by_key.items():
        conflicts = finding_conflicts(decisions)
        if conflicts:
            issues.append("同键修复字段冲突（%s），需人工或 Agent 判定并更新源分片：%s" % (", ".join(conflicts), key[-1]))

    findings = []
    data = None
    if paths["findings"].is_file():
        try:
            data = read_analysis_json(paths["findings"])
            if not isinstance(data, dict):
                raise ValueError("JSON 顶层必须是对象")
        except (OSError, ValueError) as exc:
            issues.append("findings.json: JSON 无法读取：%s" % exc)
            data = None
    if data is not None:
        issues.extend(output_binding_issues(data, paths, cfg))
        if args.stage == "blueprint" and "content_sha256" in data:
            core = {key: value for key, value in data.items() if key not in ("content_sha256", "output_sha256")}
            if data["content_sha256"] != hashlib.sha256(json.dumps(core, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest():
                issues.append("findings.json: 报告内容摘要不一致")
        metadata = {"stage": args.stage, "module": units.get("module") or module_dir.name,
                    "scope": units.get("scope") or "full"}
        if type(data.get("version")) is not int or data["version"] != 1:
            issues.append("findings.json: version 格式错误")
        for key, value in metadata.items():
            if not isinstance(data.get(key), str) or data[key] != value:
                issues.append("findings.json: %s 与分片清单不一致" % key)
        findings = data.get("findings")
        if not isinstance(findings, list):
            issues.append("findings.json: findings 必须是列表")
            findings = []
        report_issues = data.get("issues")
        if not isinstance(report_issues, list) or any(not isinstance(x, str) for x in report_issues):
            issues.append("findings.json: issues 必须是列表")
        summary = data.get("summary")
        if not isinstance(summary, dict) or type(summary.get("unknowns_open")) is not int:
            issues.append("findings.json: summary 格式错误")
            summary = {}
        valid_findings = []
        for item in findings:
            if not isinstance(item, dict) or not all(isinstance(item.get(k), str) for k in ("kind", "severity", "evidence", "detail", "atom_id")):
                issues.append("findings.json: findings 项格式错误")
            else:
                valid_findings.append(item)
        validate_findings(valid_findings, "findings.json", issues)
        rebuilt_findings = finish_merged_findings(rebuilt)
        if isinstance(report_issues, list) and all(isinstance(x, str) for x in report_issues):
            issues.extend(report_issues)
        if findings != rebuilt_findings:
            issues.append("findings.json: findings 与分片重建结果不一致，需重新 merge")
        if data.get("unknowns") != rebuilt_unknowns:
            issues.append("findings.json: unknowns 与分片重建结果不一致，需重新 merge")
        if args.stage == "blueprint" and "shard_sha256" in data:
            expected_shard_hashes = {sid: file_sha256(paths["shards"] / (sid + ".json")) for sid in sorted(reported_shards)}
            if data["shard_sha256"] != expected_shard_hashes:
                issues.append("findings.json: 分片摘要不一致，需重新 merge")
        expected_summary = {"total": len(rebuilt_findings),
                            **{s.lower(): sum(item["severity"] == s for item in rebuilt_findings) for s in SEVERITIES},
                            "open_p0": sum(item["severity"] == "P0" for item in rebuilt_findings),
                            "shards": len(shards), "reported_shards": len(reported_shards),
                            "unknowns_total": len(rebuilt_unknowns),
                            "unknowns_open": sum(item["disposition"] == "needs_input" for item in rebuilt_unknowns)}
        src_all = [str(x) for x in (units.get("source_files") or [])]
        src_set = {norm_path(x) for x in src_all}
        source_root = str(units.get("code_root") or "")
        map_rows = merge_source_map(source_map_rows, source_root if cfg.get("code") else "")
        if not isinstance(data.get("source_map"), list) or data["source_map"] != map_rows:
            issues.append("findings.json: source_map 与分片重建结果不一致")
        map_set = {norm_source_path(row["file"], source_root) for row in map_rows if row.get("file")} if cfg.get("code") else set()
        expected_summary.update({"source_files_total": len(src_all), "source_map_total": len(src_all),
                                 "source_files_checked": len({norm_source_path(x, source_root) if cfg.get("code") else norm_path(x) for x in checked_files} & src_set),
                                 "source_map_covered": len(map_set & src_set)})
        for key, value in expected_summary.items():
            if type(summary.get(key)) is not int or summary[key] != value:
                issues.append("findings.json: summary.%s 与分片重建结果不一致" % key)
        merged_p0_keys = {finding_key(module_dir, item) for item in valid_findings if item.get("severity") == "P0"}
        for key, decisions in decisions_by_key.items():
            if any(item["severity"] == "P0" for item in decisions) and key not in merged_p0_keys:
                issues.append("分片 P0 在合并结果中缺失或降级：%s；需重新 merge" % key[-1])
        if str(data.get("merge_hash") or "") != compute_merge_hash(shards, paths["shards"]):
            issues.append("分片或输入已变更：需重新 merge")
        if summary.get("unknowns_open", 0) > 0 and args.stage != "blueprint":
            if cfg.get("semantic_review") and args.stage == "contract":
                issues.append("needs_input 未收口，本阶段不放行")
            else:
                notes.append("仍有 needs_input 的 unknown（按待确认项放行）")
        apply_p0_gate(findings, issues, notes, allow_p0)
        review_problems = []
        if cfg.get("semantic_review") or args.stage == "blueprint":
            start_path = module_dir / "runtime" / "stage_runs" / (args.stage + ".start.json")
            manifest_path = module_dir / cfg["stage_dir"] / "runtime" / "run_manifest.yaml"
            try:
                review_present = True
                if args.stage == "blueprint":
                    manifest = read_review_manifest(manifest_path) if manifest_path.is_file() else {}
                    if not isinstance(manifest, dict):
                        raise ValueError("运行清单格式错误")
                    review_present = "semantic_review" in manifest
                if review_present:
                    start = read_analysis_json(start_path) if start_path.is_file() else {}
                    if not isinstance(start, dict) or not isinstance(start.get("run_id"), str):
                        raise ValueError("运行标识格式错误")
                    review = manifest.get("semantic_review") if args.stage == "blueprint" else None
                    if args.stage == "blueprint" and isinstance(review, dict):
                        review_problems = design_legacy_review_issues(module_dir, paths["findings"], manifest_path, start["run_id"], review)
                    else:
                        review_problems = semantic_review_issues(
                            paths["findings"], manifest_path, start["run_id"],
                            require_all=args.stage != "blueprint", module_dir=module_dir,
                            fix_plan_path=paths["fix_plan"])
                if args.stage == "blueprint":
                    start = read_analysis_json(start_path) if start_path.is_file() else {}
                    run_id = start.get("run_id", "") if isinstance(start, dict) else ""
                    review_problems.extend(design_unknown_review_issues(module_dir, rebuilt_unknowns,
                                           manifest.get("semantic_review"), run_id))
            except (OSError, ValueError, yaml.YAMLError) as exc:
                review_problems = ["语义裁定运行信息无效：%s" % exc]
            blocking, review_notes = review_gate(review_problems, findings)
            issues.extend(blocking)
            notes.extend(review_notes)
        if cfg.get("code"):
            src_set = {norm_source_path(x, source_root) for x in (units.get("source_files") or [])}
            canonical = canonical_atoms(module_dir)
            generated_set = generated_source_files(source_root, str(units.get("series") or ""), str(units.get("game") or ""))
            map_files = validate_source_map(module_dir, source_map_rows, src_set, canonical, "source_map", issues, source_root, generated_set)
            for raw in sorted(src_set - map_files):
                issues.append("source_map 未覆盖源码：%s" % raw)
            got_set = {norm_source_path(x, source_root) for x in checked_files}
            extra = sorted(got_set - map_files)
            if extra:
                issues.append("checked_files 未进入 source_map：%s" % ", ".join(extra[:5]))
            covered = len(got_set & src_set)
            if src_set and covered < len(src_set):
                issues.append("源码未全量回溯：%d/%d，需补分片 checked_files" % (covered, len(src_set)))
            issues.extend(source_slice_issues(module_dir, units, slice_data, required=formal_source_slices(cfg, args.stage, units), stage_dir=cfg["stage_dir"], slice_path=paths["source_slices"]))
    result = "失败" if issues else "通过"
    lines = ["# 分析闸门（%s）" % args.stage, "", "结果：%s" % result, ""]
    lines += ["- %s" % x for x in issues] if issues else ["- 无"]
    lines += ["- %s" % x for x in notes]
    paths["check"].parent.mkdir(parents=True, exist_ok=True)
    paths["check"].write_text("\n".join(lines) + "\n", encoding="utf-8")
    if issues:
        print("FAIL analysis stage=%s issues=%d report=%s" % (args.stage, len(issues), paths["check"]))
        for x in issues:
            print("- " + x)
        return 1
    print("OK analysis stage=%s findings=%d issues=%d report=%s" % (args.stage, len(findings), len(issues), paths["check"]))
    return 0


def select_targeted(args) -> int:
    module_dir = resolve_module_dir(args.module_dir)
    cfg = load_stage(args.stage, Path(args.config))
    paths = stage_paths(module_dir, cfg, getattr(args, "analysis_dir", ""))
    units = analysis_units(paths, args.stage, code=bool(cfg.get("code")), args=args)
    if units is None:
        return 1
    try:
        unit = next(row for row in units.get("shards", []) if row.get("id") == args.shard)
        units_before = paths["units"].read_bytes()
        if args.shard not in units.get("kept", []) and args.shard not in units.get("stale", []):
            raise ValueError("分片不在清单状态中")
        output = paths["shards"] / (args.shard + ".json")
        data, issues = shard_structure_issues(module_dir, output, unit, args.stage, list(units.get("checklist") or []), allow_stale=True)
        if first_result_pending(args, unit):
            issues.extend(initial_snapshot_issues(module_dir, paths, unit, data))
        else:
            issues.extend(initial_provenance_issues(module_dir, paths, unit, data, args.stage))
        if issues:
            raise ValueError("；".join(issues))
        original = output.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        stored = unit.get("result_sha256")
        if stored and stored != digest:
            raise ValueError("旧结果与已登记快照不一致")
        current = current_inputs_hash(module_dir, unit, list(units.get("checklist") or [])) == str(unit.get("inputs_hash") or "")
        if not current and not stored:
            raise ValueError("主体已变化且旧结果缺绑定快照")
        if not stored:
            unit["finding_evidence_anchors"] = finding_evidence_anchors(module_dir, data)
            evidence_issues = unreviewed_evidence_issues(module_dir, data, [], unit["finding_evidence_anchors"])
            if evidence_issues:
                raise ValueError("；".join(evidence_issues))
        if args.stage == "blueprint" and any(isinstance(row, dict) and row.get("disposition") == "needs_input" for row in data.get("unknowns", [])) and paths["findings"].is_file():
            merged = read_analysis_json(paths["findings"])
            if not isinstance(merged, dict):
                raise ValueError("分析报告格式无效")
            core = {key: value for key, value in merged.items() if key not in ("content_sha256", "output_sha256")}
            if merged.get("content_sha256") != hashlib.sha256(json.dumps(core, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest():
                raise ValueError("分析报告内容摘要不一致")
            expected_unknowns = [{"shard": args.shard, **normalize_shard_unknown(row)} for row in data.get("unknowns", [])]
            actual_unknowns = [row for row in merged.get("unknowns", []) if isinstance(row, dict) and row.get("shard") == args.shard]
            if expected_unknowns != actual_unknowns:
                raise ValueError("当前分片与分析报告 unknown 不一致")
            if not isinstance(merged.get("shard_sha256"), dict) or merged["shard_sha256"].get(args.shard) != digest:
                raise ValueError("当前分片与分析报告版本不一致，需重新 merge")
            if merged.get("stage") != "blueprint" or merged.get("module") != (units.get("module") or module_dir.name) or merged.get("issues") != []:
                raise ValueError("分析报告身份或问题不一致，需重新 merge")
            bindings = merged.get("output_sha256") or {}
            if any(not paths[key].is_file() or bindings.get(key) != file_sha256(paths[key]) for key in ("report", "fix_plan")):
                raise ValueError("分析报告内容已变更，需重新 merge")
            summary = merged.get("summary")
            rows = merged.get("unknowns")
            if not isinstance(summary, dict) or not isinstance(rows, list) or summary.get("unknowns_total") != len(rows) or summary.get("unknowns_open") != sum(isinstance(row, dict) and row.get("disposition") == "needs_input" for row in rows):
                raise ValueError("分析报告 unknown 汇总不一致")
            unit["selected_findings_sha256"] = file_sha256(paths["findings"])
        unit["result_sha256"] = digest
        previous = archive_stale_shard(output, paths["shards"])
        if previous.read_bytes() != original or output.read_bytes() != original:
            raise ValueError("旧结果在归档期间变化，保留文件")
        unit["previous_output"] = str(previous.resolve())
        unit["dependency_snapshot"] = ""
        unit["analysis_inputs_hash"] = dependency_input_hash(module_dir, list(unit.get("inputs") or []), list(units.get("checklist") or []))
        unit["deps_hash"] = dependency_input_hash(module_dir, list(unit.get("shard_inputs") or []) + list(unit.get("tracked_inputs") or []), list(units.get("checklist") or []))
        units["kept"] = [sid for sid in units.get("kept", []) if sid != args.shard]
        units["stale"] = [sid for sid in units.get("stale", []) if sid != args.shard] + [args.shard]
        if paths["units"].read_bytes() != units_before:
            raise ValueError("清单在提交期间变化，保留文件")
        new_units = yaml.safe_dump(units, allow_unicode=True, sort_keys=False).encode("utf-8")
        if new_units != units_before:
            invalidate_generation(paths)
        publish_analysis([(paths["units"], new_units)])
        remove_unchanged(output, original)
        print("OK select-targeted shard=%s previous=%s" % (args.shard, previous))
        return 0
    except (OSError, ValueError, TypeError, StopIteration) as exc:
        print("FAIL select-targeted shard=%s: %s" % (args.shard, exc))
        return 1


def initial_snapshot(args) -> int:
    module_dir = resolve_module_dir(args.module_dir)
    cfg = load_stage(args.stage, Path(args.config))
    paths = stage_paths(module_dir, cfg, getattr(args, "analysis_dir", ""))
    units = analysis_units(paths, args.stage, code=bool(cfg.get("code")), args=args)
    if units is None:
        return 1
    try:
        if args.stage != "blueprint":
            raise ValueError("读取快照仅用于 blueprint 首次分析")
        unit = next(row for row in units["shards"] if row.get("id") == args.shard)
        if Path(unit["output"]).exists() or unit.get("previous_output") or unit.get("result_sha256"):
            raise ValueError("已有结果或历史，禁止事后创建读取快照")
        if latest_archived_shard(paths["shards"], args.shard) is not None or unit.get("finding_evidence_anchors"):
            raise ValueError("存在历史分析，不可按首次建立快照")
        requested = list(getattr(args, "read_files", []) or [])
        files = list(dict.fromkeys(list(unit.get("inputs") or []) + requested))
        errors = declared_dependency_issues(module_dir, {"dependency_files": files}, cite_inputs(module_dir, args.stage, list(unit.get("inputs") or [])))
        if errors:
            raise ValueError("；".join(errors))
        target = paths["shards"] / "_initial" / (args.shard + ".json")
        target.parent.mkdir(parents=True, exist_ok=True)
        expanded = set()
        candidate_paths = set()
        for raw in files:
            entry = resolve_input(module_dir, raw)
            if entry.is_dir():
                root = entry.resolve()
                for child in entry.rglob("*"):
                    if child.is_file():
                        resolved = child.resolve()
                        if root not in resolved.parents:
                            raise ValueError("目录内文件越界：%s" % child)
                        candidate_paths.add(str(resolved))
            elif entry.is_file():
                expanded.add(str(entry.resolve()))
            else:
                raise ValueError("读取文件不存在：%s" % entry)
        payload = {"stage": args.stage, "shard": args.shard, "unknown_source_contract": 1,
                   "files": dependency_file_hashes(module_dir, sorted(expanded)),
                   "candidate_files": dependency_file_hashes(module_dir, sorted(candidate_paths - expanded))}
        if target.exists():
            base = read_analysis_json(target)
            if not isinstance(base, dict) or base.get("shard") != args.shard or base.get("stage") != args.stage:
                raise ValueError("原快照身份无效")
            known = base.get("files") or {}
            if not isinstance(known, dict):
                raise ValueError("原快照格式无效")
            requested_paths = [resolve_input(module_dir, raw).resolve() for raw in requested]
            if not requested_paths or any(not p.is_file() for p in requested_paths):
                raise ValueError("追加只接受读取前的明确文件")
            payload["files"] = dependency_file_hashes(module_dir, [str(p) for p in requested_paths])
            payload.pop("candidate_files", None)
            for previous in target.parent.glob(args.shard + ".*.json"):
                recorded = read_analysis_json(previous)
                if (not isinstance(recorded, dict) or recorded.get("base_sha256") != file_sha256(target)
                        or recorded.get("shard") != args.shard or recorded.get("stage") != args.stage
                        or previous.name != args.shard + "." + file_sha256(previous) + ".json"
                        or not isinstance(recorded.get("files"), dict)):
                    raise ValueError("已有追加快照无法确认，保留原文件：%s" % previous)
                for name, digest in (recorded.get("files") or {}).items():
                    if name in known and known[name] != digest:
                        raise ValueError("历史快照版本冲突：%s" % name)
                    known[name] = digest
            for name, digest in payload["files"].items():
                if name in known and known[name] != digest:
                    raise ValueError("已登记文件变化，须重新执行该片：%s" % name)
            payload["base_sha256"] = file_sha256(target)
            content = (json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
            digest = hashlib.sha256(content).hexdigest()
            target = target.parent / (args.shard + "." + digest + ".json")
            try:
                with target.open("xb") as stream:
                    stream.write(content)
            except FileExistsError:
                if target.read_bytes() != content:
                    raise ValueError("追加快照文件冲突，保留原文件：%s" % target)
        else:
            with target.open("x", encoding="utf-8") as stream:
                json.dump(payload, stream, ensure_ascii=False, indent=2)
        print("OK initial-snapshot shard=%s path=%s sha256=%s" % (args.shard, target, file_sha256(target)))
        return 0
    except (OSError, ValueError, TypeError, StopIteration) as exc:
        print("FAIL initial-snapshot shard=%s: %s" % (args.shard, exc))
        return 1


def repair_key_issues(plan: dict, symbols: list[str], module_dir: Path, candidates: list[str]) -> list[str]:
    """检查复核键与证据形态；需求与符号的语义关系由复核者确认。"""
    repairs = plan.get("repairs")
    if not isinstance(repairs, list) or not repairs:
        return ["修复键必须是需求编号和该条目下的接口"]
    known = {item.strip() for item in symbols}
    candidate_paths = {resolve_input(module_dir, item).resolve() for item in candidates if isinstance(item, str) and item.strip()}
    issues: list[str] = []
    for row in repairs:
        if not isinstance(row, dict):
            issues.append("修复键必须是需求编号和该条目下的接口")
            continue
        if row.get("kind") == "internal":
            symbol = str(row.get("symbol") or "").strip()
            if not symbol or symbol not in known or row.get("source_kind") not in ("requirement", "baseline"):
                issues.append("内部复核键缺符号或来源类型")
                continue
            for field in ("symbol_evidence", "source_evidence"):
                evidence = str(row.get(field) or "")
                match = re.fullmatch(r"(.+):(\d+)", evidence)
                if not match:
                    issues.append("内部复核键缺文件行号：%s" % field)
                    continue
                path = resolve_input(module_dir, match.group(1)).resolve()
                if path not in candidate_paths or not path.is_file() or not 1 <= int(match.group(2)) <= len(read_text(path).splitlines()):
                    issues.append("内部复核键依据不在快照或行号无效：%s" % field)
            continue
        if row.get("kind") not in (None, "protocol"):
            issues.append("复核键类型无效")
            continue
        requirement_id = str(row.get("requirement_id") or "").strip()
        interface = str(row.get("interface") or "").strip()
        if cards.REFERENCE.fullmatch(requirement_id) is None or not interface or interface not in known:
            issues.append("修复键必须是需求编号和该条目下的接口")
    return issues


def targeted(args) -> int:
    module_dir = resolve_module_dir(args.module_dir)
    cfg = load_stage(args.stage, Path(args.config))
    paths = stage_paths(module_dir, cfg, getattr(args, "analysis_dir", ""))
    units = analysis_units(paths, args.stage, code=bool(cfg.get("code")), args=args)
    if units is None:
        return 1
    output_tmp = None
    units_tmp = None
    published = False
    published_bytes = None
    try:
        unit = next(row for row in units.get("shards", []) if row.get("id") == args.shard)
        code_source_full = bool(cfg.get("code")) and str(units.get("scope") or "full") == "full"
        allowed_inputs = cite_inputs(module_dir, args.stage, list(unit.get("inputs") or []))
        if code_source_full:
            allowed_inputs = list(dict.fromkeys(allowed_inputs + [str(x) for x in (units.get("source_files") or [])]))
        units_before = paths["units"].read_bytes()
        stale = args.shard in units.get("stale", [])
        if not stale:
            raise ValueError("先登记受影响分片")
        output = paths["shards"] / (args.shard + ".json")
        previous_path = Path(str(unit.get("previous_output") or "")).resolve()
        expected_parent = (paths["shards"] / "_stale").resolve()
        if previous_path.parent != expected_parent or not previous_path.is_file():
            raise ValueError("缺本分片旧分析结果")
        previous = read_analysis_json(previous_path)
        if not isinstance(previous, dict):
            raise ValueError("旧分析结果 JSON 顶层必须是对象")
        if previous.get("shard") != args.shard or previous.get("stage") != args.stage:
            raise ValueError("旧分析结果与分片不一致")
        if first_result_pending(args, unit):
            errors = initial_snapshot_issues(module_dir, paths, unit, previous, previous_path)
            if errors:
                raise ValueError("；".join(errors))
        else:
            errors = initial_provenance_issues(module_dir, paths, unit, previous, args.stage)
            if errors:
                raise ValueError("；".join(errors))
        if unit.get("result_sha256") and unit["result_sha256"] != file_sha256(previous_path):
            raise ValueError("旧分析结果与快照不一致")
        plan = read_analysis_json(Path(args.plan))
        review = read_analysis_json(Path(args.review))
        if not isinstance(plan, dict) or not isinstance(review, dict):
            raise ValueError("复核计划和结果 JSON 顶层必须是对象")
        closed_unknowns = []
        if args.stage == "blueprint":
            old_unknowns = previous.get("unknowns") or []
            for decision in review.get("unknown_decisions", []):
                if not isinstance(decision, dict) or type(decision.get("index")) is not int:
                    continue
                index = decision["index"]
                if index < 0 or index >= len(old_unknowns):
                    continue
                old = old_unknowns[index]
                closing = decision.get("status") == "resolved" or (decision.get("status") == "updated" and
                           isinstance(decision.get("item"), dict) and decision["item"].get("disposition") != "needs_input")
                if isinstance(old, dict) and old.get("disposition") == "needs_input" and closing:
                    row = {"shard": args.shard, **normalize_shard_unknown(old)}
                    issues = shard_unknown_issues(old, args.shard) + design_unknown_structure_issues(old, args.shard)
                    if issues:
                        raise ValueError("；".join(issues))
                    payload = read_analysis_json(paths["findings"])
                    if not unit.get("selected_findings_sha256") or file_sha256(paths["findings"]) != unit["selected_findings_sha256"]:
                        raise ValueError("关闭 unknown 的分析报告版本不一致")
                    if not isinstance(payload, dict) or (payload.get("unknowns") or []).count(row) != 1:
                        raise ValueError("关闭 unknown 缺当前报告唯一来源")
                    bindings = payload.get("output_sha256") or {}
                    if any(not paths[key].is_file() or bindings.get(key) != file_sha256(paths[key]) for key in ("report", "fix_plan")):
                        raise ValueError("关闭 unknown 的分析报告已变更")
                    manifest = read_review_manifest(module_dir / "blueprint/runtime/run_manifest.yaml")
                    record = manifest.get("semantic_review") if isinstance(manifest, dict) else None
                    start = read_analysis_json(module_dir / "runtime/stage_runs/blueprint.start.json")
                    if isinstance(record, dict) and isinstance(record.get("unknown_items"), list):
                        record = dict(record, unknown_items=[item for item in record["unknown_items"]
                                      if isinstance(item, dict) and item.get("unknown") == row])
                    errors = design_unknown_review_issues(module_dir, [row], record,
                                                          start.get("run_id", "") if isinstance(start, dict) else "")
                    if errors:
                        raise ValueError("关闭 unknown 前须完成逐项裁定：" + "；".join(errors))
                    closed_unknowns.append(row)
        candidate_files = plan.get("candidate_files")
        symbols = plan.get("symbols")
        if not isinstance(candidate_files, list) or not candidate_files or not isinstance(symbols, list) or not symbols:
            raise ValueError("缺已确认的接口和关联位置")
        review_inputs = list(dict.fromkeys(list(unit.get("shard_inputs") or []) + candidate_files))
        snapshot_paths = {resolve_input(module_dir, raw).resolve() for raw in review_inputs}
        def in_snapshot(path: Path) -> bool:
            path = path.resolve()
            return any(path == item or (item.is_dir() and item in path.parents) for item in snapshot_paths)
        changes = changed_declared_dependencies(module_dir, unit) if args.stage == "blueprint" else {}
        if changes:
            if any(not in_snapshot(Path(path)) for path in changes):
                raise ValueError("变化的依赖未完整纳入复核快照")
            decisions = review.get("dependency_change_decisions")
            if not isinstance(decisions, list):
                raise ValueError("依赖变化复核决定格式错误")
            by_file = {}
            for decision in decisions:
                if not isinstance(decision, dict) or not isinstance(decision.get("file"), str):
                    raise ValueError("依赖变化决定格式错误")
                name = str(resolve_input(module_dir, decision["file"]).resolve())
                if name in by_file or name not in changes or decision.get("status") not in ("unaffected", "reviewed"):
                    raise ValueError("依赖变化决定重复或无效")
                if decision.get("before") != changes[name]["before"] or decision.get("after") != changes[name]["after"]:
                    raise ValueError("依赖变化版本不一致")
                if decision.get("status") == "unaffected" and (not isinstance(decision.get("scope"), str) or not decision["scope"].strip()):
                    raise ValueError("无影响决定缺复核范围")
                by_file[name] = decision
            if set(by_file) != set(changes):
                raise ValueError("依赖变化决定未覆盖")
        else:
            by_file = {}
        if any(not isinstance(x, str) or not x.strip() for x in symbols):
            raise ValueError("接口清单无效")
        repair_issues = repair_key_issues(plan, symbols, module_dir, candidate_files)
        if repair_issues:
            raise ValueError("；".join(repair_issues))
        if plan.get("previous_sha256") != file_sha256(previous_path) or review.get("plan_sha256") != file_sha256(Path(args.plan)):
            raise ValueError("复核计划或旧结果已变化")
        evidence_issues = unreviewed_evidence_issues(module_dir, previous, plan.get("finding_indexes", []), unit.get("finding_evidence_anchors", []))
        if evidence_issues:
            raise ValueError("；".join(evidence_issues))
        for key in ("finding_decisions", "unknown_decisions", "region_decisions", "dependency_file_decisions", "dependency_change_decisions"):
            decisions = review.get(key, [])
            if not isinstance(decisions, list):
                raise ValueError("复核决定必须为列表：%s" % key)
            for decision in decisions:
                evidence = str(decision.get("evidence") or "") if isinstance(decision, dict) else ""
                match = re.fullmatch(r"(.+):(\d+)", evidence)
                if not match:
                    raise ValueError("复核依据须为输入文件及行号")
                evidence_path = resolve_input(module_dir, match.group(1))
                issues = declared_dependency_issues(module_dir, {"dependency_files": [match.group(1)]}, allowed_inputs)
                if issues or not in_snapshot(evidence_path) or int(match.group(2)) < 1 or int(match.group(2)) > len(read_text(evidence_path).splitlines()):
                    raise ValueError("复核依据文件或行号无效：%s" % evidence)
                if key == "dependency_change_decisions" and (not isinstance(decision.get("reason"), str) or not decision["reason"].strip()):
                    raise ValueError("复核决定缺具体解释：%s" % key)
        errors = declared_dependency_issues(module_dir, {"dependency_files": candidate_files}, allowed_inputs)
        if errors:
            raise ValueError("；".join(errors))
        review_hash = str(plan.get("inputs_hash") or "")
        if review.get("inputs_hash") != review_hash or not dependencies_current(module_dir, review_inputs, list(units.get("checklist") or []), review_hash):
            raise ValueError("定点复核输入已变更或缺快照")
        new_findings = review.get("new_findings", [])
        if not isinstance(new_findings, list):
            raise ValueError("新增发现格式错误")
        for finding in new_findings:
            evidence = finding.get("evidence") if isinstance(finding, dict) else None
            citations = evidence if isinstance(evidence, list) else [evidence]
            if not citations or any(not evidence_citations(value) and str(value).strip() != "未落" for value in citations):
                raise ValueError("新增发现缺快照内依据")
            for value in citations:
                for cite in evidence_citations(value):
                    match = re.fullmatch(r"(.+):(\d+)(?:-(\d+))?|(.+)#\S+", cite)
                    if not match or not in_snapshot(resolve_input(module_dir, match.group(1) or match.group(4))):
                        raise ValueError("新增发现依据未纳入快照：%s" % cite)
                    if match.group(1):
                        path = resolve_input(module_dir, match.group(1))
                        start = int(match.group(2))
                        end = int(match.group(3) or start)
                        if not path.is_file() or start < 1 or end < start or end > len(read_text(path).splitlines()):
                            raise ValueError("新增发现依据行号无效：%s" % cite)
        fresh_hash = current_inputs_hash(module_dir, unit, list(units.get("checklist") or []))
        result = merge_targeted_review(previous, plan, review, fresh_hash)
        result["targeted_receipt"] = {"previous_sha256": file_sha256(previous_path), "plan_sha256": file_sha256(Path(args.plan)),
                                      "inputs_hash": review_hash, "review_sha256": file_sha256(Path(args.review)),
                                      "dependency_changes": changes, "dependency_change_decisions": list(by_file.values())}
        if output.is_file():
            raise ValueError("分片结果已存在，禁止覆盖")
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, prefix=".targeted-", suffix=".tmp", delete=False) as stream:
            output_tmp = Path(stream.name)
            json.dump(result, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        validation_unit = dict(unit, inputs_hash=fresh_hash)
        _, errors = shard_structure_issues(module_dir, output_tmp, validation_unit, args.stage, list(units.get("checklist") or []))
        if errors:
            raise ValueError("；".join(errors))
        result_deps = shard_dependencies(module_dir, output_tmp, list(unit.get("shard_inputs") or []),
                                         list(unit.get("tracked_inputs") or []), region_evidence=unit.get("dependency_scope") == "declared",
                                         peer_files=blanket_peer_files(module_dir, cfg, args.stage))
        if args.stage == "blueprint":
            old_anchors = unit.get("closed_unknown_anchors", [])
            if not isinstance(old_anchors, list):
                raise ValueError("已处置 unknown 依据快照格式无效")
            selected_unknowns = set(plan.get("unknown_indexes") or [])
            preserved = []
            for index, raw in enumerate(previous.get("unknowns", [])):
                if index in selected_unknowns or not isinstance(raw, dict):
                    continue
                normalized = normalize_shard_unknown(raw)
                preserved.extend(anchor for anchor in old_anchors if anchor.get("unknown") == normalized)
            pos = 0
            decisions = {row["index"]: row for row in review.get("unknown_decisions", [])}
            for index, old in enumerate(previous.get("unknowns", [])):
                decision = decisions.get(index)
                if decision and decision.get("status") == "resolved":
                    continue
                candidate = result["unknowns"][pos]
                pos += 1
                if index not in selected_unknowns or candidate.get("disposition") not in ("accepted", "not_applicable"):
                    continue
                cite = candidate.get("evidence")
                match = re.fullmatch(r"(.+):(\d+)", cite) if isinstance(cite, str) else None
                if not match or not in_snapshot(resolve_input(module_dir, match.group(1))):
                    raise ValueError("已处置 unknown 依据不在复核快照")
                preserved.extend(closed_unknown_anchors(module_dir, {"unknowns": [candidate]}))
            if "closed_unknown_anchors" in unit or preserved:
                unit["closed_unknown_anchors"] = preserved
        unit["dependency_snapshot"] = dependency_input_hash(module_dir, result_deps, list(units.get("checklist") or []))
        unit["dependency_tracking_version"] = 1 if unit.get("dependency_scope") == "declared" else 0
        unit["dependency_file_hashes"] = dependency_file_hashes(module_dir, dependency_snapshot_paths(result_deps, result))
        unit["dependency_changes"] = []
        unit["dependency_changes_known"] = True
        unit["inputs_hash"] = fresh_hash
        unit["analysis_inputs_hash"] = dependency_input_hash(module_dir, list(unit.get("inputs") or []), list(units.get("checklist") or []))
        unit["finding_evidence_anchors"] = finding_evidence_anchors(module_dir, result)
        unit["result_sha256"] = file_sha256(output_tmp)
        if code_source_full:
            src_root = str(units.get("code_root") or "")
            src_set_now = {norm_path(x) for x in code_source_files(units)}
            subset = shard_source_subset(unit, result, src_set_now, src_root)
            unit["source_snapshot"] = subset
            unit["source_snapshot_hash"] = source_hash(subset)
            unit["source_review"] = False
            if all(source_snapshot_matches(row, src_set_now) for row in units["shards"]):
                units["source_hash"] = source_hash(code_source_files(units))
        units["stale"] = [sid for sid in units.get("stale", []) if sid != args.shard]
        units["kept"] = [sid for sid in units.get("kept", []) if sid != args.shard] + [args.shard]
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=paths["units"].parent, prefix=".targeted-units-", suffix=".tmp", delete=False) as stream:
            units_tmp = Path(stream.name)
            stream.write(yaml.safe_dump(units, allow_unicode=True, sort_keys=False))
        def check_closed_unknowns():
            if not closed_unknowns:
                return
            if file_sha256(paths["findings"]) != unit.get("selected_findings_sha256"):
                raise ValueError("关闭 unknown 的分析报告在提交期间变化")
            merged = read_analysis_json(paths["findings"])
            hashes = merged.get("shard_sha256") if isinstance(merged, dict) else None
            expected = {str(row.get("id") or "") for row in units["shards"]}
            if not isinstance(hashes, dict) or set(hashes) != expected:
                raise ValueError("关闭 unknown 的分片集合与报告不一致")
            definitions = {str(row.get("id") or "") for row in build_shards(module_dir, cfg)}
            if definitions != expected:
                raise ValueError("关闭 unknown 时当前分片集合已变化")
            existing = {path.stem for path in paths["shards"].glob("*.json") if path.name != "_template.json"}
            if existing - expected or (args.shard in existing) != published:
                raise ValueError("关闭 unknown 时分片文件集合已变化")
            for other in units["shards"]:
                sid = str(other.get("id") or "")
                current_path = paths["shards"] / (sid + ".json")
                selected_old = False
                if sid == args.shard:
                    source = previous_path
                elif sid not in existing and sid in units.get("stale", []):
                    source = Path(str(other.get("previous_output") or "")).resolve()
                    selected_old = True
                    if source.parent != (paths["shards"] / "_stale").resolve() or other.get("result_sha256") != hashes[sid]:
                        raise ValueError("关闭 unknown 的已选分片缺可信归档：%s" % sid)
                elif sid in existing and other.get("previous_output") and current_path.is_file() and file_sha256(current_path) != hashes[sid]:
                    source = Path(str(other.get("previous_output") or "")).resolve()
                    other_data = read_analysis_json(current_path)
                    receipt = other_data.get("targeted_receipt") if isinstance(other_data, dict) else None
                    if (source.parent != (paths["shards"] / "_stale").resolve() or other.get("result_sha256") != file_sha256(current_path)
                            or not isinstance(receipt, dict) or receipt.get("previous_sha256") != hashes[sid]
                            or not re.fullmatch(r"[0-9a-f]{64}", str(receipt.get("plan_sha256") or ""))
                            or not re.fullmatch(r"[0-9a-f]{64}", str(receipt.get("review_sha256") or ""))
                            or not receipt.get("inputs_hash") or sid not in units.get("kept", [])):
                        raise ValueError("关闭 unknown 的已提交分片缺可信回执：%s" % sid)
                else:
                    source = current_path
                if not source.is_file() or file_sha256(source) != hashes[sid]:
                    raise ValueError("关闭 unknown 的分片与报告不一致：%s" % sid)
                if sid != args.shard:
                    if not other.get("dependency_changes_known") or not isinstance(other.get("dependency_file_hashes"), dict):
                        raise ValueError("关闭 unknown 的分片缺输入快照：%s" % sid)
                    peer_changes = changed_declared_dependencies(module_dir, other)
                    subject_changed = current_inputs_hash(module_dir, other, list(units.get("checklist") or [])) != other.get("inputs_hash")
                    if selected_old and (peer_changes or subject_changed):
                        if not isinstance(plan.get("scope"), str) or not plan["scope"].strip():
                            raise ValueError("已选分片变更缺复核范围：%s" % sid)
                        for name, change in peer_changes.items():
                            decision = by_file.get(name)
                            if not in_snapshot(Path(name)) or not decision or decision.get("before") != change["before"] or decision.get("after") != change["after"]:
                                raise ValueError("已选分片变更缺当前快照或 Agent 决定：%s" % name)
                        if subject_changed and any(not in_snapshot(resolve_input(module_dir, raw)) or
                                                   str(resolve_input(module_dir, raw).resolve()) not in peer_changes
                                                   for raw in (other.get("shard_inputs") or [])):
                            raise ValueError("已选分片主体变更缺快照或原摘要：%s" % sid)
                    elif peer_changes or subject_changed:
                        raise ValueError("关闭 unknown 的分片输入已变化：%s" % sid)
                    other_data = read_analysis_json(source)
                    if selected_old and (other_data.get("shard") != sid or other_data.get("stage") != args.stage or
                                         other.get("selected_findings_sha256") != unit.get("selected_findings_sha256")):
                        raise ValueError("已选分片归档身份或报告版本不一致：%s" % sid)
                    errors = initial_provenance_issues(module_dir, paths, other, other_data, args.stage)
                    errors += dependency_region_issues(module_dir, other_data, cite_inputs(module_dir, args.stage, list(other.get("inputs") or [])),
                                                       check_content=not (selected_old and bool(peer_changes)))
                    current_data = read_analysis_json(current_path) if source != current_path and sid in existing else other_data
                    errors += closed_unknown_anchor_issues(module_dir, other, current_data)
                    if errors:
                        raise ValueError("关闭 unknown 的分片依据无效：%s" % "；".join(errors))
            current_manifest = read_review_manifest(module_dir / "blueprint/runtime/run_manifest.yaml")
            current_review = current_manifest.get("semantic_review") if isinstance(current_manifest, dict) else None
            current_start = read_analysis_json(module_dir / "runtime/stage_runs/blueprint.start.json")
            for row in closed_unknowns:
                entries = current_review.get("unknown_items") if isinstance(current_review, dict) else None
                selected = dict(current_review, unknown_items=[item for item in entries if isinstance(item, dict) and item.get("unknown") == row]) if isinstance(entries, list) else current_review
                problems = design_unknown_review_issues(module_dir, [row], selected, current_start.get("run_id", "") if isinstance(current_start, dict) else "")
                if problems:
                    raise ValueError("关闭 unknown 的裁定或依据在提交期间变化：" + "；".join(problems))
        check_closed_unknowns()
        os.link(output_tmp, output)
        published = True
        published_bytes = output_tmp.read_bytes()
        check_closed_unknowns()
        if not dependencies_current(module_dir, review_inputs, list(units.get("checklist") or []), review_hash):
            raise ValueError("定点复核输入在提交期间变更")
        if (file_sha256(previous_path) != plan.get("previous_sha256") or
                file_sha256(Path(args.plan)) != review.get("plan_sha256") or
                file_sha256(Path(args.review)) != result["targeted_receipt"]["review_sha256"]):
            raise ValueError("旧结果或复核文件在提交期间变化")
        if paths["units"].read_bytes() != units_before or output.read_bytes() != published_bytes:
            raise ValueError("清单或结果在提交期间变化，保留文件")
        if units_tmp.read_bytes() != units_before:
            invalidate_generation(paths)
        os.replace(units_tmp, paths["units"])
        published = False
        print("OK targeted shard=%s output=%s" % (args.shard, output))
        return 0
    except (OSError, ValueError, TypeError, StopIteration) as exc:
        print("FAIL targeted shard=%s: %s" % (args.shard, exc))
        return 1
    finally:
        if published:
            try:
                if output.is_file() and output.read_bytes() == published_bytes:
                    output.unlink()
                elif output.exists():
                    print("FAIL 结果已被外部修改，保留文件：%s" % output)
            except OSError as exc:
                print("FAIL 无法确认结果，保留文件：%s" % exc)
        if output_tmp:
            output_tmp.unlink(missing_ok=True)
        if units_tmp:
            units_tmp.unlink(missing_ok=True)


def targeted_snapshot(args) -> int:
    module_dir = resolve_module_dir(args.module_dir)
    cfg = load_stage(args.stage, Path(args.config))
    paths = stage_paths(module_dir, cfg, getattr(args, "analysis_dir", ""))
    units = analysis_units(paths, args.stage, code=bool(cfg.get("code")), args=args)
    if units is None:
        return 1
    try:
        unit = next(row for row in units.get("shards", []) if row.get("id") == args.shard)
        plan_path = Path(args.plan)
        plan = read_analysis_json(plan_path)
        if not isinstance(plan, dict):
            raise ValueError("计划 JSON 顶层必须是对象")
        candidates = plan.get("candidate_files")
        if not isinstance(candidates, list) or not candidates:
            raise ValueError("缺关联文件")
        allowed_inputs = cite_inputs(module_dir, args.stage, list(unit.get("inputs") or []))
        if cfg.get("code"):
            allowed_inputs = list(dict.fromkeys(allowed_inputs + [str(x) for x in (units.get("source_files") or [])]))
        errors = declared_dependency_issues(module_dir, {"dependency_files": candidates}, allowed_inputs)
        if errors:
            raise ValueError("；".join(errors))
        snapshot_inputs = list(dict.fromkeys(list(unit.get("shard_inputs") or []) + candidates))
        plan["inputs_hash"] = dependency_input_hash(module_dir, snapshot_inputs, list(units.get("checklist") or []))
        dump_json(plan_path, plan)
        print("OK targeted-snapshot shard=%s inputs_hash=%s" % (args.shard, plan["inputs_hash"]))
        return 0
    except (OSError, ValueError, TypeError, StopIteration) as exc:
        print("FAIL targeted-snapshot shard=%s: %s" % (args.shard, exc))
        return 1


_WIRING_SHARDS = ("dd_init", "dd_logic", "dd_ai")


def design_layers(shard_ids: list[str]) -> tuple[list[dict], list[str]]:
    """blueprint 的三波：其余详设为核心，dd_step_* 为步骤，接线文件为第三波。核心文件名不列举。"""
    wiring = [sid for sid in shard_ids if sid in _WIRING_SHARDS]
    steps = [sid for sid in shard_ids if sid.startswith("dd_step_")]
    core = [sid for sid in shard_ids if sid not in wiring and sid not in steps]
    layers: list[dict] = []
    if core:
        layers.append({"id": "core", "shards": core})
    if steps:
        layers.append({"id": "step", "shards": steps, "depends_on": ["core"] if core else []})
    if wiring:
        depends = [name for name in ("core", "step") if any(item["id"] == name for item in layers)]
        layers.append({"id": "wiring", "shards": wiring, "depends_on": depends})
    return layers, core


def visible_wave_shards(module_dir: Path, shards: list[dict]) -> list[dict]:
    """豁免步骤不派发。旧计划里留下的豁免分片同样丢掉。"""
    return [shard for shard in shards if not step_waived(str(shard.get("id") or ""), module_dir)]


def waves(args) -> int:
    module_dir = resolve_module_dir(args.module_dir)
    cfg = load_stage(args.stage, Path(args.config))
    paths = stage_paths(module_dir, cfg, getattr(args, "analysis_dir", ""))
    units = analysis_units(paths, args.stage, code=bool(cfg.get("code")), args=args)
    if units is None:
        return 1
    shards = units["shards"]
    shards = visible_wave_shards(module_dir, shards)
    stale = set(str(x) for x in (units.get("stale") or []))
    kept = set(str(x) for x in (units.get("kept") or []))
    by_wave: dict[int, list[dict]] = {}
    for shard in shards:
        try:
            wave = int(shard.get("wave") or 0)
        except (TypeError, ValueError):
            wave = 0
        by_wave.setdefault(wave, []).append(shard)
    for wave in sorted(by_wave):
        rows = by_wave[wave]
        layer = str(rows[0].get("layer") or "-")
        st = [str(s.get("id")) for s in rows if str(s.get("id")) in stale]
        kp = [str(s.get("id")) for s in rows if str(s.get("id")) in kept]
        print("wave %d layer=%s stale=%d kept=%d" % (wave, layer, len(st), len(kp)))
        if st:
            print("  stale: " + ", ".join(st))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("prepare", "merge", "check", "waves", "check-shards", "targeted", "select-targeted", "targeted-snapshot", "initial-snapshot"):
        p = sub.add_parser(name)
        p.add_argument("--stage", required=True)
        p.add_argument("--module-dir", default="")
        p.add_argument("--analysis-dir", default="", help="独立分析输出目录，不替换正式阶段结果")
        p.add_argument("--config", default=str(DEFAULT_CONFIG))
        p.add_argument("--layer-config", default="")
        p.add_argument("--code-root", default="")
        p.add_argument("--scope", default=None, choices=("full", "sample"))
        p.add_argument("--gate", action="store_true")
        p.add_argument("--strict-p0", action="store_true",
                       help="兼容旧参数：P0 一律阻断（现为默认）")
        p.add_argument("--allow-p0", action="store_true",
                       help="仅调试：P0 降级为提醒；禁止据此收口")
        if name == "check-shards":
            p.add_argument("--shard", default="", help="只检查指定分片；默认检查全部")
        if name == "merge":
            p.add_argument("--recover", default="", help="按 _generation/<run_id> 恢复该代并重建记录")
        if name == "targeted":
            p.add_argument("--shard", required=True)
            p.add_argument("--plan", required=True)
            p.add_argument("--review", required=True)
        if name == "select-targeted":
            p.add_argument("--shard", required=True)
        if name == "initial-snapshot":
            p.add_argument("--shard", required=True)
            p.add_argument("--read-file", dest="read_files", action="append", default=[])
        if name == "targeted-snapshot":
            p.add_argument("--shard", required=True)
            p.add_argument("--plan", required=True)
    args = ap.parse_args(argv)
    if args.cmd == "prepare":
        return prepare(args)
    if args.cmd == "waves":
        return waves(args)
    if args.cmd == "check-shards":
        return check_shards(args)
    if args.cmd == "targeted":
        return targeted(args)
    if args.cmd == "targeted-snapshot":
        return targeted_snapshot(args)
    if args.cmd == "select-targeted":
        return select_targeted(args)
    if args.cmd == "initial-snapshot":
        return initial_snapshot(args)
    if args.cmd == "merge":
        return merge(args)
    return check(args)


if __name__ == "__main__":
    raise SystemExit(main())
