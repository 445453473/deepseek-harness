#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一闸门目录校验：phase_gates 引用的 group/脚本必须存在，清单不得悬空。只读。"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()):
            return parent
    return here.parents[2]


def read_yaml(path: Path):
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
    except (OSError, yaml.YAMLError):
        return {}


def resolve(root: Path, raw: str) -> Path:
    p = Path(str(raw).strip())
    return p if p.is_absolute() else (root / p)


def flatten_cmd(value) -> list[str]:
    if isinstance(value, list):
        return [str(x) for x in value]
    return str(value or "").split()


STAGE_SKILL_DIR = {
    "brief": "lock-brief",
    "contract": "freeze-contract",
    "blueprint": "write-blueprint",
    "land-source": "land-source",
    "replay-table": "replay-table",
    "accept-build": "accept-build",
}
STAGE_COMMAND = {
    "brief": "lock-brief.md",
    "contract": "freeze-contract.md",
    "blueprint": "write-blueprint.md",
    "land-source": "land-source.md",
    "replay-table": "replay-table.md",
    "accept-build": "accept-build.md",
}


def _workspace_script(raw: str) -> Path | None:
    if not raw.startswith("scripts/"):
        return None
    try:
        common = Path(__file__).resolve().parent
        if str(common) not in sys.path:
            sys.path.insert(0, str(common))
        from bootstrap import workspace_root
        from pack import profile_yaml_path
        import yaml
    except Exception:  # noqa: BLE001
        return None
    try:
        workspace = workspace_root()
        profile = yaml.safe_load(profile_yaml_path().read_text(encoding="utf-8-sig")) or {}
    except Exception:  # noqa: BLE001
        return None
    verify = profile.get("verify") if isinstance(profile.get("verify"), dict) else {}
    local_dev = str(verify.get("local_dev_root") or "xcodeDev/game/local-dev").strip()
    candidate = (workspace / local_dev / raw).resolve()
    return candidate if candidate.is_file() else None


def script_ok(root: Path, raw: str) -> bool:
    raw = raw.strip().strip("'\"")
    if not (raw.endswith(".py") or raw.endswith(".js")):
        return True
    if raw.startswith("/") or Path(raw).is_absolute():
        return Path(raw).is_file()
    if not raw.startswith(("xc/", "skills/", "commands/", "", ".xflow/")):
        return True
    if resolve(root, raw).is_file():
        return True
    return _workspace_script(raw) is not None


def check_manifest(root: Path, path: Path, errors: list[str]) -> dict:
    doc = read_yaml(path)
    groups = doc.get("groups") or {}
    if not isinstance(groups, dict):
        errors.append("%s: groups 必须是映射" % path)
        return {}
    for group, items in groups.items():
        if not isinstance(items, list):
            errors.append("%s: group %s 必须是列表" % (path, group))
            continue
        names = set()
        for item in items:
            if not isinstance(item, dict):
                errors.append("%s: group %s 存在非对象项" % (path, group))
                continue
            name = str(item.get("name") or "").strip()
            if not name:
                errors.append("%s: group %s 存在空 name" % (path, group))
            elif name in names:
                errors.append("%s: group %s 重复 name=%s" % (path, group, name))
            names.add(name)
            script = str(item.get("script") or "").strip()
            if not script:
                errors.append("%s: group %s/%s 缺 script" % (path, group, name))
            elif not script_ok(root, script):
                errors.append("%s: group %s/%s 脚本不存在 %s" % (path, group, name, script))
    return groups


def check_phase_gate(root: Path, path: Path, manifests: dict[Path, dict], errors: list[str]) -> None:
    doc = read_yaml(path)
    checks = doc.get("checks") or []
    if not isinstance(checks, list):
        errors.append("%s: checks 必须是列表" % path)
        return
    ids = set()
    for item in checks:
        if not isinstance(item, dict):
            continue
        cid = str(item.get("id") or "").strip()
        if cid in ids:
            errors.append("%s: 重复 check id=%s" % (path, cid))
        ids.add(cid)
        tokens = flatten_cmd(item.get("cmd"))
        for token in tokens:
            if token.endswith(".py") or token.endswith(".js"):
                if not script_ok(root, token):
                    errors.append("%s: %s 脚本不存在 %s" % (path, cid, token))
        if any("tool-common-stage-gate.py" in t for t in tokens):
            manifest = ""
            group = ""
            check = ""
            for i, token in enumerate(tokens):
                if token == "--manifest" and i + 1 < len(tokens):
                    manifest = tokens[i + 1]
                if token == "--group" and i + 1 < len(tokens):
                    group = tokens[i + 1]
                if token == "--check" and i + 1 < len(tokens):
                    check = tokens[i + 1]
            if not manifest:
                errors.append("%s: %s 使用 stage-gate 但缺 --manifest" % (path, cid))
                continue
            mp = resolve(root, manifest)
            if not mp.is_file():
                errors.append("%s: %s manifest 不存在 %s" % (path, cid, manifest))
                continue
            groups = manifests.get(mp)
            if groups is None:
                groups = check_manifest(root, mp, errors)
                manifests[mp] = groups
            if group and group not in groups:
                errors.append("%s: %s group 不存在 %s" % (path, cid, group))
            if check:
                names = {str(x.get("name") or "") for rows in groups.values() for x in rows if isinstance(x, dict)}
                if check not in names:
                    errors.append("%s: %s check 不存在 %s" % (path, cid, check))


def stage_errors(root: Path, stage: str) -> list[str]:
    errors: list[str] = []
    path = root / "scripts" / "common" / "phase_gates" / (stage + ".yaml")
    if path.is_file():
        check_phase_gate(root, path, {}, errors)
    elif stage != "replay-table":
        return ["缺 phase gate：%s" % path]
    refs = re.compile(r"(?:skills|commands|scripts)/[^\s`\"'()\[\]，。；、]+\.py")
    skill_name = STAGE_SKILL_DIR.get(stage, stage)
    skills = root / "skills" / skill_name
    commands = root / "commands" / STAGE_COMMAND.get(stage, stage + ".md")
    docs = list(skills.rglob("SKILL.md")) if skills.is_dir() else []
    if commands.is_file():
        docs.append(commands)
    for doc in docs:
        for match in refs.finditer(doc.read_text(encoding="utf-8-sig", errors="replace")):
            raw = match.group(0)
            if any(c in raw for c in "*?<> {"):
                continue
            if (root / raw).is_file() or (doc.parent / raw).is_file() or _workspace_script(raw) is not None:
                continue
            errors.append("%s: 引用源码不存在 %s" % (doc, raw))
    return errors


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="")
    ap.add_argument("--stage", default="", help="只校验该阶段的 phase gate 与其引用的 manifest")
    ap.add_argument("--report", default="", help="有路径才写报告；缺省只打印结果")
    ap.add_argument("--gate", action="store_true")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve() if args.root else repo_root()
    errors: list[str] = []
    manifests: dict[Path, dict] = {}

    phase_dir = root / "scripts" / "common" / "phase_gates"
    if args.stage:
        phase_paths = [phase_dir / ("%s.yaml" % args.stage)]
        if not phase_paths[0].is_file():
            errors.append("缺 phase gate：%s" % phase_paths[0])
            phase_paths = []
        manifest_paths = []
    else:
        manifest_paths = sorted((root / "skills").rglob("references/yaml/gate.yaml"))
        for mp in manifest_paths:
            manifests[mp] = check_manifest(root, mp, errors)
        phase_paths = sorted(phase_dir.glob("*.yaml"))

    for pp in phase_paths:
        check_phase_gate(root, pp, manifests, errors)

    report = None
    if str(args.report or "").strip():
        report_path = Path(args.report)
        if report_path.is_absolute():
            report = report_path
        else:
            common = Path(__file__).resolve().parent
            if str(common) not in sys.path:
                sys.path.insert(0, str(common))
            from bootstrap import workspace_root
            report = workspace_root() / report_path
        report.parent.mkdir(parents=True, exist_ok=True)
        lines = ["# 闸门目录校验", "", "结果：%s" % ("通过" if not errors else "失败"), "",
                 "- stage: %s" % (args.stage or "all"), "- manifests: %d" % len(manifests), "- phase_gates: %d" % len(phase_paths), ""]
        lines += ["- %s" % e for e in errors] if errors else ["- 无"]
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")

    for e in errors:
        print("[ERR] %s" % e)
    print("[%s] errors=%d report=%s" % ("OK" if not errors else "FAIL", len(errors), report or "(stdout)"))
    return 1 if (errors and args.gate) else 0


if __name__ == "__main__":
    raise SystemExit(main())
