#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""@purpose 运行清单：把本轮输入、产物、现有运行记录对账，提供统一观测入口。

只做记录与汇总，不改派发、不建新运行系统。
用法：
   py -3 tool-common-run-manifest.py create --module-dir xtemp/<module> --stage 1-spec
   py -3 tool-common-run-manifest.py refresh-input --module-dir xtemp/<module> --stage 1-spec
  py -3 tool-common-run-manifest.py link   --module-dir xtemp/<module> --stage 1-spec --artifact <path>
  py -3 tool-common-run-manifest.py verify --module-dir xtemp/<module> --stage 1-spec
  py -3 tool-common-run-manifest.py summary --module-dir xtemp/<module> --stage 1-spec
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
import uuid
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("[ERR] need PyYAML", file=sys.stderr)
    raise SystemExit(2)

COMMON = Path(__file__).resolve().parent
ROOT = COMMON.parents[2]
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))
from path_guard import assert_under_xtemp  # noqa: E402
from bootstrap import resolve_workspace_path, workspace_root  # noqa: E402
import profile_yaml  # noqa: E402
from stage_snapshot import content_hash  # noqa: E402

TOOL = {"tool": "tool-common-run-manifest", "version": "1.0.0"}
STAGE_SKILLS = {
    "1-spec": "skills",
    "2-arch": "skills",
    "3-design": "skills",
    "4-code": "skills",
    "5-test-rule": "skills",
    "6-test-verify": "skills",
}


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def rel(path: Path) -> str:
    from bootstrap import workspace_relative
    return workspace_relative(path)


def manifest_lane(lane: str) -> str:
    """清单文件只区分客户端和其余。three 与双端共用同一份。"""
    text = (lane or "").strip()
    if text in ("both", "three"):
        return "both"
    if "," in text:
        parts = {part.strip() for part in text.split(",") if part.strip()}
        code = parts & {"server", "client"}
        if code == {"client"}:
            return "client"
        if code == {"server", "client"}:
            return "both"
        if code == {"server"}:
            return "server"
        return "both"
    return text


def manifest_path(module_dir: Path, stage: str, lane: str = "") -> Path:
    lane = manifest_lane(lane)
    name = "run_manifest.client.yaml" if lane == "client" and stage in ("3-design", "4-code") else "run_manifest.yaml"
    return module_dir / stage / "runtime" / name


def read_yaml(path: Path) -> dict:
    if not path.is_file():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}


def write_yaml(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(data, allow_unicode=True, sort_keys=True)
    path.write_text(text, encoding="utf-8")


def change_info(module_dir: Path) -> dict:
    for path in (module_dir / "change.yaml", module_dir.parent / "change.yaml"):
        if path.is_file():
            return read_yaml(path)
    return {}


def spec_hash(module_dir: Path) -> str:
    manifest = module_dir / "1-spec" / "source_manifest.json"
    if manifest.is_file():
        return sha_file(manifest)
    stages = sorted((module_dir / "1-spec" / "stages").glob("*.md"))
    if not stages:
        return ""
    h = hashlib.sha256()
    for path in stages:
        h.update(rel(path).encode("utf-8"))
        h.update(path.read_bytes())
    return h.hexdigest()


def skill_hash(stage: str) -> str:
    rel_dir = STAGE_SKILLS.get(stage)
    if not rel_dir:
        return ""
    base = ROOT / rel_dir
    if not base.is_dir():
        return ""
    files = sorted(base.rglob("SKILL.md"))
    if not files:
        return ""
    h = hashlib.sha256()
    for path in files:
        h.update(rel(path).encode("utf-8"))
        h.update(path.read_bytes())
    return h.hexdigest()


def tool_versions() -> dict:
    names = ["tool-common-baseline-scan.py",
             "tool-common-run-manifest.py", "tool-common-phase-gate.py"]
    out = {}
    for name in names:
        path = COMMON / name
        if path.is_file():
            out[name] = sha_file(path)
    return out


def stage_run_id(module_dir: Path, stage: str, lane: str = "") -> str:
    tag = ".client" if manifest_lane(lane) == "client" and stage in ("3-design", "4-code") else ""
    path = module_dir / "runtime" / "stage_runs" / (stage + tag + ".start.json")
    if path.is_file():
        try:
            return str(json.loads(path.read_text(encoding="utf-8")).get("run_id") or "")
        except (OSError, ValueError):
            return ""
    return ""


def create(args) -> int:
    module_dir = assert_under_xtemp(args.module_dir, "--module-dir")
    profile = profile_yaml.project_profile(ROOT)
    change = change_info(module_dir)
    info = change.get("game_info") or {}
    lane = str(getattr(args, "lane", "") or "")
    run_id = stage_run_id(module_dir, args.stage, lane) or uuid.uuid4().hex
    data = {
        "meta": {
            "run_id": run_id,
            "created_at": dt.datetime.now().isoformat(timespec="seconds"),
            "tool": TOOL,
        },
        "inputs": {
            "module": module_dir.name,
            "stage": args.stage,
            "profile": profile,
            "series": str(info.get("logic_series") or ""),
            "game": str(info.get("logic_game") or ""),
            "spec_hash": spec_hash(module_dir),
            "knowledge_version": str((profile_yaml.profile_data(ROOT) or {}).get("knowledge_version") or ""),
            "skill_versions": {args.stage: skill_hash(args.stage)} if skill_hash(args.stage) else {},
            "tool_versions": tool_versions(),
            "model": str(args.model or ""),
        },
        "artifacts": {},
    }
    path = manifest_path(module_dir, args.stage, lane)
    write_yaml(path, data)
    print("OK run_manifest stage=%s run=%s -> %s" % (args.stage, run_id, path))
    return 0


def link(args) -> int:
    module_dir = assert_under_xtemp(args.module_dir, "--module-dir")
    path = manifest_path(module_dir, args.stage, getattr(args, "lane", ""))
    if not path.is_file():
        print("[FAIL] run_manifest missing; run create first", file=sys.stderr)
        return 2
    artifact = Path(args.artifact)
    if not artifact.is_absolute():
        in_module = module_dir / artifact
        artifact = in_module if in_module.is_file() else resolve_workspace_path(str(artifact))
    if not artifact.is_file():
        print("[FAIL] artifact missing: %s" % artifact, file=sys.stderr)
        return 2
    data = read_yaml(path)
    data.setdefault("artifacts", {})[rel(artifact)] = content_hash(artifact)
    write_yaml(path, data)
    print("OK link %s" % rel(artifact))
    return 0


def refresh_input(args) -> int:
    module_dir = assert_under_xtemp(args.module_dir, "--module-dir")
    path = manifest_path(module_dir, args.stage, getattr(args, "lane", ""))
    source = module_dir / "1-spec" / "source_manifest.json"
    if not path.is_file() or not source.is_file():
        print("[FAIL] 缺运行清单或需求文件清单", file=sys.stderr)
        return 2
    data = read_yaml(path)
    current = stage_run_id(module_dir, args.stage, getattr(args, "lane", ""))
    if current and (data.get("meta") or {}).get("run_id") != current:
        print("[FAIL] 运行清单不属于当前阶段", file=sys.stderr)
        return 2
    data.setdefault("inputs", {})["spec_hash"] = sha_file(source)
    write_yaml(path, data)
    print("OK run_manifest input=%s" % rel(source))
    return 0


def verify(args) -> int:
    module_dir = assert_under_xtemp(args.module_dir, "--module-dir")
    path = manifest_path(module_dir, args.stage, getattr(args, "lane", ""))
    if not path.is_file():
        print("[FAIL] run_manifest missing: %s" % path, file=sys.stderr)
        return 2
    data = read_yaml(path)
    bad = []
    for name, expected in (data.get("artifacts") or {}).items():
        named = Path(name)
        if named.is_absolute():
            target = named
        else:
            workspace_target = workspace_root() / named
            skill_target = ROOT / named
            target = workspace_target if workspace_target.is_file() else (
                skill_target if skill_target.is_file() else resolve_workspace_path(name)
            )
        if not target.is_file():
            bad.append("%s missing" % name)
        elif content_hash(target) != expected and sha_file(target) != expected:
            data = target.read_bytes()
            old_bom_hash = sha_bytes(b"\xef\xbb\xbf" + data.removeprefix(b"\xef\xbb\xbf")) if target.suffix.lower() == ".md" else ""
            if old_bom_hash != expected:
                bad.append("%s changed" % name)
    if bad:
        print("[FAIL] run_manifest verify (%d)" % len(bad), file=sys.stderr)
        for row in bad:
            print("  - %s" % row, file=sys.stderr)
        return 1
    print("OK run_manifest verify artifacts=%d" % len(data.get("artifacts") or {}))
    return 0


def fmt_ts(value) -> str:
    try:
        return dt.datetime.fromtimestamp(float(value)).isoformat(timespec="seconds")
    except (ValueError, TypeError, OSError):
        return ""


def rework_rows(module_dir: Path, stage: str) -> int:
    path = module_dir / "runtime" / "rework_events.jsonl"
    if not path.is_file():
        return 0
    count = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("stage") in (None, stage) and row.get("module") in (None, module_dir.name):
            count += 1
    return count


def summary(args) -> int:
    module_dir = assert_under_xtemp(args.module_dir, "--module-dir")
    lane = str(getattr(args, "lane", "") or "")
    path = manifest_path(module_dir, args.stage, lane)
    if not path.is_file():
        print("[FAIL] run_manifest missing: %s" % path, file=sys.stderr)
        return 2
    data = read_yaml(path)
    meta = data.get("meta") or {}
    inputs = data.get("inputs") or {}
    artifacts = data.get("artifacts") or {}
    tag = ".client" if manifest_lane(lane) == "client" and args.stage in ("3-design", "4-code") else ""
    mark = module_dir / "runtime" / "stage_runs" / (args.stage + tag + ".json")
    marker = json.loads(mark.read_text(encoding="utf-8")) if mark.is_file() else {}
    gate = module_dir / "runtime" / "phase_gate" / (args.stage + tag + ".md")
    timings = module_dir / "runtime" / "step_timings.md"
    lines = [
        "# Run Manifest 汇总",
        "",
        "## 本轮",
        "",
        "| 项 | 值 |",
        "| --- | --- |",
        "| module | %s |" % inputs.get("module", ""),
        "| stage | %s |" % inputs.get("stage", ""),
        "| run_id | %s |" % meta.get("run_id", ""),
        "| profile | %s |" % inputs.get("profile", ""),
        "| spec_hash | %s |" % (inputs.get("spec_hash") or ""),
        "",
        "## 现有记录",
        "",
        "| 信息 | 来源 | 关联 |",
        "| --- | --- | --- |",
        "| stage-run | %s | %s |" % (rel(mark) if mark.is_file() else "无",
                                      "精确" if marker.get("run_id") == meta.get("run_id") else "仅最新"),
        "| phase-gate | %s | 仅最新 |" % (rel(gate) if gate.is_file() else "无"),
        "| step timings | %s | 仅最新 |" % (rel(timings) if timings.is_file() else "无"),
        "| rework events | %d 条 | 按阶段近似 |" % rework_rows(module_dir, args.stage),
        "",
        "## 产物",
        "",
        "| 路径 | sha256 |",
        "| --- | --- |",
    ]
    for name in sorted(artifacts):
        lines.append("| %s | %s |" % (name, artifacts[name][:16]))
    if not artifacts:
        lines.append("| 无 | — |")
    snapshot = (marker.get("artifacts_snapshot") or {}).get("files") or []
    if snapshot:
        lines += ["", "## stage-run 快照（仅最新）", "", "| 路径 | sha256 |", "| --- | --- |"]
        for item in snapshot:
            if isinstance(item, dict):
                lines.append("| %s | %s |" % (item.get("path", ""), str(item.get("sha256", ""))[:16]))
    text = "\n".join(lines) + "\n"
    out = module_dir / args.stage / "runtime" / ("run_summary.client.md" if tag else "run_summary.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text)
    print("-> %s" % rel(out))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("create")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--stage", required=True)
    p.add_argument("--model", default="")
    p.add_argument("--lane", default="both", help="server|client|both|three|server,test")
    p.set_defaults(func=create)

    p = sub.add_parser("link")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--stage", required=True)
    p.add_argument("--artifact", required=True)
    p.add_argument("--lane", default="both", help="server|client|both|three|server,test")
    p.set_defaults(func=link)

    p = sub.add_parser("refresh-input")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--stage", required=True)
    p.add_argument("--lane", default="both", help="server|client|both|three|server,test")
    p.set_defaults(func=refresh_input)

    p = sub.add_parser("verify")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--stage", required=True)
    p.add_argument("--lane", default="both", help="server|client|both|three|server,test")
    p.set_defaults(func=verify)

    p = sub.add_parser("summary")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--stage", required=True)
    p.add_argument("--lane", default="both", help="server|client|both|three|server,test")
    p.set_defaults(func=summary)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
