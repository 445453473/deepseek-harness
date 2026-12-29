# -*- coding: utf-8 -*-
"""P2 只读投影：为单个 Step 生成候选输入包与依赖缺口。

只读 dd_init / dd_step / bindings / units / hld_proto / rule_ledger；
产物落 runtime/projection/<run-id>/<type>/，不注入 Agent、不作闸门证据。
上游缺失时输出 blocked 报告，不猜测。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import requirement_cards as cards
from server import hld_proto_contract

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

ATOM_RE = cards.REFERENCE
STEP_RE = re.compile(r"`([A-Za-z_][A-Za-z0-9_]*)`")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_yaml(path: Path) -> dict:
    if yaml is None:
        return {}
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return {}


def _cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def _table(text: str, headers: list[str]) -> list[dict]:
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if not line.strip().startswith("|"):
            continue
        cols = _cells(line)
        if not all(h in cols for h in headers):
            continue
        idx = {h: cols.index(h) for h in headers}
        rows = []
        for row in lines[i + 1:]:
            if not row.strip().startswith("|"):
                break
            cells = _cells(row)
            if all(set(c) <= set("-: ") for c in cells):
                continue
            if len(cells) != len(cols):
                continue
            rows.append({h: cells[j] for h, j in idx.items()})
        return rows
    return []


def _type_of(step_key: str) -> str:
    key = (step_key or "").strip().strip("`")
    if key.endswith("Step"):
        key = key[:-4]
    return key.lower()


def _layer(text: str) -> str:
    m = re.search(r"([①②③])", text or "")
    return m.group(1) if m else ""


def _write(out: Path, payload: dict) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "projection.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# Step 输入投影（只读）",
        "",
        "生成：%s" % payload["generated_at"],
        "状态：**%s**" % payload["status"],
        "",
        "| 项 | 值 |",
        "| --- | --- |",
        "| type | %s |" % payload["type"],
        "| atoms | %d |" % len(payload.get("atoms") or []),
        "| units | %d |" % len(payload.get("units") or []),
        "| messages | %d |" % len(payload.get("messages") or []),
        "| rules | %d |" % len(payload.get("rules") or []),
        "| unresolved | %d |" % len(payload.get("unresolved") or []),
        "",
        "## 缺失输入",
        "",
    ]
    lines += ["- `%s`" % x for x in payload.get("missing") or []] or ["- 无"]
    lines += ["", "## 未解析", ""]
    lines += ["- %s" % x for x in payload.get("unresolved") or []] or ["- 无"]
    (out / "package.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="P2 Step 输入投影（只读）")
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--type", required=True)
    ap.add_argument("--run-id", default="adhoc")
    ap.add_argument("--out-dir", default="")
    args = ap.parse_args(argv)

    module = Path(args.module_dir)
    step_type = args.type.strip().lower()
    out = Path(args.out_dir) if args.out_dir else (
        module / "runtime" / "projection" / args.run_id / step_type
    )
    required = [
        module / "contract" / "hld_proto.md",
        module / "blueprint" / "server" / "dd_init.md",
        module / "blueprint" / "server" / ("dd_step_%s.md" % step_type),
        module / "blueprint" / "server" / "units.yaml",
        module / "blueprint" / "runtime" / "bindings.yaml",
        module / "blueprint" / "runtime" / "rule_ledger.yaml",
    ]
    missing = [str(p) for p in required if not p.is_file()]
    sources = [{"path": str(p), "sha256": _sha256(p)} for p in required if p.is_file()]
    if missing:
        payload = {
            "version": 1,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "status": "blocked",
            "type": step_type,
            "missing": missing,
            "sources": sources,
            "atoms": [], "units": [], "messages": [], "rules": [],
            "unresolved": ["上游产物缺失，无法生成依赖闭包"],
        }
        _write(out, payload)
        print("[BLOCKED] missing=%d -> %s" % (len(missing), out))
        return 0

    dd_init = (module / "blueprint" / "server" / "dd_init.md").read_text(encoding="utf-8", errors="replace")
    dd_step_path = module / "blueprint" / "server" / ("dd_step_%s.md" % step_type)
    dd_step = dd_step_path.read_text(encoding="utf-8", errors="replace")
    bindings = (_load_yaml(module / "blueprint" / "runtime" / "bindings.yaml").get("atoms") or {})
    units_doc = (_load_yaml(module / "blueprint" / "server" / "units.yaml").get("units") or {})
    rules_doc = (_load_yaml(module / "blueprint" / "runtime" / "rule_ledger.yaml").get("rules") or [])
    try:
        frozen = hld_proto_contract.parse((module / "contract" / "hld_proto.md").read_text(encoding="utf-8-sig"))
        if not frozen["freeze_table"]:
            raise ValueError("缺协议冻结表")
    except (OSError, ValueError) as exc:
        payload = {"version": 1, "generated_at": datetime.now(timezone.utc).isoformat(),
                   "status": "blocked", "type": step_type, "missing": [], "sources": sources,
                   "atoms": [], "units": [], "messages": [], "rules": [],
                   "unresolved": [f"协议概要不可读取：{exc}"]}
        _write(out, payload)
        print("[BLOCKED] 协议概要不可读取 -> %s" % out)
        return 0

    init_rows = _table(dd_init, ["StepKey", "策略", "落点"])
    row = next((r for r in init_rows if _type_of(r.get("StepKey") or "") == step_type), {})
    atoms = sorted(set(ATOM_RE.findall(dd_step)))
    if not atoms:
        atoms = sorted(set(ATOM_RE.findall(str(row.get("原子项 ID") or ""))))

    unresolved: list[str] = []
    units: set[str] = set()
    messages: set[str] = set()
    for atom in atoms:
        rec = bindings.get(atom)
        if not isinstance(rec, dict):
            unresolved.append("bindings 缺少原子 %s" % atom)
            continue
        for u in rec.get("units") or []:
            units.add(str(u))
        for m in rec.get("registry") or []:
            messages.add(str(m))

    shared_units = set()
    for u in sorted(units):
        rec = units_doc.get(u)
        if not isinstance(rec, dict):
            unresolved.append("units 缺少单元 %s" % u)
            continue
        for m in rec.get("registry_refs") or []:
            messages.add(str(m))
        if any(a not in atoms for a in (rec.get("atom_refs") or [])):
            shared_units.add(u)

    registry_names = frozen["messages"]
    for m in sorted(messages):
        if m not in registry_names:
            unresolved.append("协议冻结表缺少消息 %s" % m)

    target_files = {dd_step_path.name, "dd_init.md", "dd_context.md", "dd_data.md"}
    rules = []
    for r in rules_doc:
        landing = (r or {}).get("landing") or {}
        if str(landing.get("file") or "") in target_files:
            rules.append({"id": r.get("id"), "file": landing.get("file"), "token": landing.get("token")})

    neighbor_files = []
    neighbor_text = ""
    for name in ("dd_context.md", "dd_data.md", "dd_init.md"):
        p = module / "blueprint" / "server" / name
        if p.is_file():
            neighbor_text += "\n" + p.read_text(encoding="utf-8", errors="replace")
            neighbor_files.append({"path": str(p), "sha256": _sha256(p)})

    skips = {"StepKey", "type", "ID", "MSGID", "XYID", "Rec", "S"}
    candidates = sorted({m for m in STEP_RE.findall(dd_step) if m not in skips})
    symbols = []
    for name in candidates:
        status = "candidate_found" if name and name in neighbor_text else "candidate_missing"
        symbols.append({"name": name, "status": status})

    payload = {
        "version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "ok",
        "type": step_type,
        "dd": {
            "step_key": row.get("StepKey"),
            "strategy": row.get("策略"),
            "layer": _layer(row.get("落点") or ""),
        },
        "atoms": atoms,
        "units": sorted(units),
        "shared_units": sorted(shared_units),
        "messages": sorted(messages),
        "rules": rules,
        "neighbor_dd": neighbor_files,
        "symbol_candidates": symbols,
        "unresolved": unresolved,
        "sources": sources,
    }
    _write(out, payload)
    print("[OK] atoms=%d units=%d unresolved=%d -> %s" % (
        len(atoms), len(units), len(unresolved), out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
