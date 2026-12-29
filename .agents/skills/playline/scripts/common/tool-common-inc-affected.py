#!/usr/bin/env python3
"""按业务原子算受影响面：atom -> units -> dd/unit 文件。"""
import argparse
import json
import sys
from pathlib import Path

import yaml


def _candidates(suffix: str, dd_dir: Path):
    alias = {
        "config": "dd_config.md",
        "algo": "dd_algorithm.md",
        "algorithm": "dd_algorithm.md",
        "fantype": "dd_fantype.md",
        "init": "dd_init.md",
        "logic": "dd_logic.md",
        "data": "dd_data.md",
        "context": "dd_context.md",
        "define": "dd_define.md",
    }
    names = [f"dd_{suffix}.md", f"dd_step_{suffix}.md", f"unit_{suffix}.md"]
    if suffix in alias:
        names.insert(0, alias[suffix])
    return [str(dd_dir / n) for n in names if (dd_dir / n).is_file()]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--atoms", required=True)
    args = ap.parse_args()

    module_dir = Path(args.module_dir)
    atoms = [a.strip() for a in args.atoms.replace(",", " ").split() if a.strip()]
    bindings_path = module_dir / "blueprint" / "runtime" / "bindings.yaml"
    units_path = module_dir / "blueprint" / "server" / "units.yaml"
    dd_dir = module_dir / "blueprint" / "server"
    if not bindings_path.is_file() or not units_path.is_file():
        # blueprint 尚未产出时无法算受影响面：回退全量，避免 bootstrap 死锁
        runtime = module_dir / "runtime"
        runtime.mkdir(parents=True, exist_ok=True)
        all_types = ["define", "data", "config", "context", "algorithm", "fantype", "step", "init", "logic", "ai"]
        result = {
            "version": 1,
            "atoms": atoms,
            "units": [],
            "types": all_types,
            "dd_files": [],
            "details": [],
            "fallback": "full",
            "reason": "缺 blueprint/runtime/bindings.yaml 或 blueprint/server/units.yaml",
        }
        (runtime / "affected.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        (runtime / "affected.md").write_text(
            "# 受影响面\n\n- fallback: full\n- 原因：blueprint 产物未生成\n", encoding="utf-8")
        print("FALLBACK full（缺 blueprint bindings/units，按全量执行）")
        return 0

    bindings = yaml.safe_load(bindings_path.read_text(encoding="utf-8")) or {}
    atom_map = bindings.get("atoms") or {}
    missing = [a for a in atoms if a not in atom_map]
    if missing:
        print("FAIL 原子不在 bindings：" + ", ".join(missing))
        return 2

    units, files, details = [], [], []
    for atom in atoms:
        us = atom_map.get(atom, {}).get("units") or []
        dd = []
        for unit in us:
            if unit not in units:
                units.append(unit)
            suffix = unit[len("UNIT-S-"):].lower() if unit.startswith("UNIT-S-") else unit.lower()
            for f in _candidates(suffix, dd_dir):
                if f not in files:
                    files.append(f)
                if f not in dd:
                    dd.append(f)
        details.append({"atom": atom, "units": us, "dd": dd})

    types: list[str] = []
    for f in files:
        name = Path(f).name
        if name.startswith("dd_step_"):
            kind = name[len("dd_step_"):-3]
        elif name.startswith("dd_"):
            kind = name[len("dd_"):-3]
        else:
            continue
        if kind not in types:
            types.append(kind)
    result = {
        "version": 1,
        "atoms": atoms,
        "units": units,
        "types": types,
        "dd_files": files,
        "details": details,
    }
    out_json = module_dir / "runtime" / "affected.json"
    out_md = module_dir / "runtime" / "affected.md"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")

    lines = ["# 受影响面", "", f"- 原子：{len(atoms)}", f"- 单元：{len(units)}", f"- 详设文件：{len(files)}", ""]
    for row in details:
        lines.append(f"- `{row['atom']}` -> {', '.join(row['units']) or '—'}")
        for f in row["dd"]:
            lines.append(f"  - `{f}`")
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"OK atoms={len(atoms)} units={len(units)} dd={len(files)} -> {out_md}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
