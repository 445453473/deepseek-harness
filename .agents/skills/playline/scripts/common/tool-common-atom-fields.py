#!/usr/bin/env python3
"""从 publish 模板提取原子项必填字段集，供抽取阶段前置使用。

用法：
    py -3 tool-common-atom-fields.py --template <spec_stage.md> --out <required_atom_fields.json>
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

FIELD_RE = re.compile(r"^-\s+\*\*(.+?)\*\*：", re.M)


def extract(template: str) -> list[str]:
    atoms = template.split("#### ")
    if len(atoms) < 2:
        return [m.group(1) for m in FIELD_RE.finditer(template)]
    fields: list[str] = []
    for m in FIELD_RE.finditer(atoms[1]):
        name = m.group(1).strip()
        if name and name not in fields:
            fields.append(name)
    return fields


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    src = Path(args.template)
    if not src.exists():
        print("template missing")
        return 1
    fields = extract(src.read_text(encoding="utf-8"))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"template": str(src), "fields": fields}, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print("atom fields=%d -> %s" % (len(fields), out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
