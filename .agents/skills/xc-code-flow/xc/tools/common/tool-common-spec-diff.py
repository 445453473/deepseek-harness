#!/usr/bin/env python3
"""需求文档变更检测：章节级（有基线副本时）或文件级，输出受影响原子。"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _module_root(module_dir: Path) -> Path:
    p = module_dir
    while p.parent != p:
        if p.parent.name == "xtemp":
            return p
        p = p.parent
    return module_dir


def _series(module_dir: Path) -> str:
    for path in (module_dir / "change.yaml", module_dir.parent / "change.yaml"):
        if path.is_file():
            match = re.search(r"(?m)^\s*logic_series:\s*['\"]?([A-Za-z0-9_][\w-]*)", path.read_text(encoding="utf-8"))
            if match:
                return match.group(1)
    return "unknown"


def _baseline_root(module_dir: Path) -> Path:
    env = os.environ.get("XC_BASELINE_ROOT")
    if env:
        return Path(env)
    root = _module_root(module_dir)
    return root.parent / "stable" / _series(root) / root.name


def _sections(text: str):
    marks = [(m.start(), m.group(2).strip()) for m in re.finditer(r"(?m)^(#{1,6})\s+(.+)$", text)]
    out = []
    for i, (pos, title) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        body = text[pos:end]
        line_start = text.count("\n", 0, pos) + 1
        line_end = text.count("\n", 0, end)
        out.append({"heading": title, "hash": _sha(body), "line_start": line_start, "line_end": line_end})
    return out


def _unit_atom_map(module_dir: Path):
    mapping = {}
    for p in sorted((module_dir / "1-spec" / "stages").glob("spec_stage_*.md")):
        for block in re.split(r"(?m)^#### ", p.read_text(encoding="utf-8"))[1:]:
            m = re.match(r"`(AT-ST-\d{3}-\d{3})`", block)
            if not m:
                continue
            for sid in re.findall(r"SRC-[0-9A-F]{16}", block):
                mapping.setdefault(sid, [])
                if m.group(1) not in mapping[sid]:
                    mapping[sid].append(m.group(1))
    return mapping


def _atoms_for_ranges(module_dir: Path, rel: str, ranges):
    units_path = module_dir / "1-spec" / "source_units.json"
    if not units_path.is_file() or not ranges:
        return []
    units = json.loads(units_path.read_text(encoding="utf-8")).get("units", [])
    src_atoms = _unit_atom_map(module_dir)
    atoms = []
    for u in units:
        if not u.get("source_file", "").endswith(rel):
            continue
        if not any(u.get("line_end", 0) >= a and u.get("line_start", 0) <= b for a, b in ranges):
            continue
        for atom in src_atoms.get(u.get("source_unit_id"), []):
            if atom not in atoms:
                atoms.append(atom)
    return atoms


def _freeze(module_dir: Path, spec_dir: Path, baseline_root: Path):
    # 只冻结章节哈希，不复制需求原文，避免污染需求目录
    manifest = {"version": 1, "files": []}
    for p in sorted(spec_dir.rglob("*.md")):
        rel = p.relative_to(spec_dir).as_posix()
        text = p.read_text(encoding="utf-8")
        manifest["files"].append({"path": p.as_posix(), "rel": rel, "sha256": _sha(text), "sections": _sections(text)})
    out = baseline_root / "source_sections.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def _section_diff(module_dir: Path, spec_dir: Path, baseline_root: Path):
    sections_path = baseline_root / "source_sections.json"
    if not sections_path.is_file():
        return None
    old = json.loads(sections_path.read_text(encoding="utf-8"))
    old_files = {f["rel"]: f for f in old.get("files", [])}
    changed, added, removed, atoms = [], [], [], []
    for p in sorted(spec_dir.rglob("*.md")):
        rel = p.relative_to(spec_dir).as_posix()
        text = p.read_text(encoding="utf-8")
        cur = {"heading": None, "sections": {s["heading"]: s for s in _sections(text)}}
        if rel not in old_files:
            added.append({"file": rel, "reason": "新增文件"})
            atoms += _atoms_for_ranges(module_dir, rel, [(0, 10**9)])
            continue
        old_secs = {s["heading"]: s for s in old_files[rel]["sections"]}
        ranges = []
        for heading, sec in cur["sections"].items():
            if heading not in old_secs or old_secs[heading]["hash"] != sec["hash"]:
                changed.append({"file": rel, "heading": heading, "line_start": sec["line_start"], "line_end": sec["line_end"]})
                ranges.append((sec["line_start"], sec["line_end"]))
        for heading in old_secs:
            if heading not in cur["sections"]:
                removed.append({"file": rel, "heading": heading})
        atoms += _atoms_for_ranges(module_dir, rel, ranges)
    for rel in old_files:
        if not (spec_dir / rel).is_file():
            removed.append({"file": rel, "heading": "", "reason": "文件删除"})
    return {"changed_sections": changed, "added_sections": added, "removed_sections": removed, "affected_atoms": atoms}


def _atoms_for_file(module_dir: Path, filename: str):
    atoms = []
    for p in sorted((module_dir / "1-spec" / "stages").glob("spec_stage_*.md")):
        for block in re.split(r"(?m)^#### ", p.read_text(encoding="utf-8"))[1:]:
            m = re.match(r"`(AT-ST-\d{3}-\d{3})`", block)
            src = re.search(r"\*\*来源文件\*\*：(.+)", block)
            if m and src and src.group(1).strip().endswith(filename):
                if m.group(1) not in atoms:
                    atoms.append(m.group(1))
    return atoms


def _file_diff(module_dir: Path, spec_dir: Path):
    durable = _baseline_root(module_dir) / "source_manifest.json"
    manifest_path = durable if durable.is_file() else module_dir / "1-spec" / "source_manifest.json"
    if not manifest_path.is_file():
        return {"full": True, "changed": [], "added": [], "removed": [], "affected_atoms": []}
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    old = {f["path"]: f for f in manifest.get("files", [])}
    changed, added, removed, atoms = [], [], [], []
    cur = {p.as_posix(): p for p in spec_dir.rglob("*.md")} if spec_dir.is_dir() else {}
    for path, meta in old.items():
        p = Path(path)
        if not p.is_file():
            removed.append(path)
        elif _sha(p.read_text(encoding="utf-8")) != meta.get("sha256"):
            changed.append(path)
            atoms += _atoms_for_file(module_dir, p.name)
    for rel in cur:
        if rel not in old:
            added.append(rel)
            atoms += _atoms_for_file(module_dir, Path(rel).name)
    return {"full": False, "changed": changed, "added": added, "removed": removed, "affected_atoms": list(dict.fromkeys(atoms))}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--spec-path", required=True)
    ap.add_argument("--freeze", action="store_true")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    module_dir = Path(args.module_dir)
    spec_dir = Path(args.spec_path)
    baseline_root = _baseline_root(module_dir)
    out = Path(args.out) if args.out else module_dir / "runtime" / "spec_delta.json"

    if args.freeze:
        out_file = _freeze(module_dir, spec_dir, baseline_root)
        print(f"OK freeze -> {out_file}")
        return 0

    sec = _section_diff(module_dir, spec_dir, baseline_root)
    if sec is not None:
        data = {"version": 1, "full": False, "mode": "section", **sec}
    else:
        data = {"version": 1, "mode": "file", **_file_diff(module_dir, spec_dir)}

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    if data["mode"] == "section":
        print(f"OK mode=section changed={len(data['changed_sections'])} added={len(data['added_sections'])} removed={len(data['removed_sections'])} atoms={len(data['affected_atoms'])} -> {out}")
    else:
        print(f"OK mode={data['mode']} full={data.get('full')} -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
