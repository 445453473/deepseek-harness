#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""重复符号/重复监听检查。

用法：
  py -3 tool-dup-symbol-check.py --module-dir run/&lt;module&gt; --from-plan ...
  py -3 tool-dup-symbol-check.py --scan-dir assets/&lt;client_res_id&gt;/script --out ...

退出码：0 无阻断；1 有阻断；2 工具错误。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO_ROOT / "scripts/client"))
import client_scope_lib as L  # noqa: E402
import client_code_model as M  # noqa: E402

MERGE_MODES = ("stacked-listen", "rename", "merge-body", "overload-extend", "add-new", "replace-declared")


def _client_root(ident: dict) -> Path:
    root = Path(ident.get("client_code_root") or "")
    return root if root.is_absolute() else Path(ident.get("client_code_root") or root)


def _iter_files(root: Path):
    for path in sorted(root.rglob("*.ts")):
        if any(part in {"node_modules", "library", "temp", ".git"} for part in path.parts):
            continue
        yield path


def _plan_symbols(plan_path: Path) -> dict:
    if not plan_path.is_file():
        return {}
    data = json.loads(plan_path.read_text(encoding="utf-8"))
    out = {}
    for entry in data.get("entries") or []:
        for symbol, item in (entry.get("symbol_plans") or {}).items():
            out[(entry.get("file"), symbol)] = item
    return out


def check(module_dir: Path = None, scan_dir: Path = None, plan_path: Path = None) -> tuple[list[dict], list[dict]]:
    if module_dir:
        ident = L.identity(module_dir)
        client_root = _client_root(ident)
        bundle = ident["client_bundle"]
        root = client_root / bundle
    else:
        ident = {}
        bundle = ""
        root = scan_dir
    plan = _plan_symbols(plan_path) if plan_path else {}
    files: list[Path] = []
    if plan_path:
        data = json.loads(plan_path.read_text(encoding="utf-8"))
        for entry in data.get("entries") or []:
            file = entry.get("file") or ""
            path = (client_root / file) if module_dir and file else (root / file if file else None)
            if path and path.is_file():
                files.append(path)
    elif root:
        files = list(_iter_files(root))
    findings: list[dict] = []
    top: dict[tuple[str, str], list[str]] = {}
    parsed_files = []
    facts = None
    if module_dir and files:
        try:
            rels = [p.relative_to(client_root).as_posix() for p in files]
            facts = M.extract_facts(client_root, rels,
                                    out_path=module_dir / "land-source/runtime/client_ts_facts.json")
        except Exception as exc:  # noqa: BLE001
            print("[WARN] dup checker TS AST facts 不可用，回退 legacy: %s" % exc)
    for path in files:
        try:
            rel = path.relative_to(root).as_posix()
        except ValueError:
            rel = path.relative_to(client_root).as_posix()
        if facts is not None:
            client_rel = path.relative_to(client_root).as_posix()
            fa = M.file_facts(facts, client_rel)
            parsed = M.facts_to_parsed(client_rel, fa) if fa else {}
        else:
            parsed = L.parse_ts(L.read_text(path), rel)
        parsed_files.append((rel, parsed))
        for kind in ("classes", "enums", "interfaces", "consts", "functions"):
            for name in (parsed.get(kind) or {}):
                top.setdefault((kind, name), []).append(rel)
    for (kind, name), rels in sorted(top.items()):
        # interface 允许 declaration merging；其他 kind 同名跨文件阻断。
        if kind == "interfaces":
            continue
        if len(set(rels)) > 1:
            findings.append({"kind": "DUP_01", "name": name, "symbol_kind": kind,
                             "files": sorted(set(rels)), "blocking": True,
                             "detail": "%s 同名 %s 出现在 %d 个文件"
                                       % (name, kind, len(set(rels)))})
    for rel, parsed in parsed_files:
        for cls, info in (parsed.get("classes") or {}).items():
            methods = info.get("method_defs") or []
            by_name: dict[str, list[dict]] = {}
            for method in methods:
                by_name.setdefault(method.get("name") or "", []).append(method)
            for name, defs in by_name.items():
                impls = [d for d in defs if not d.get("is_overload")]
                if len(impls) <= 1:
                    continue
                # getter/setter 成对允许
                if len(impls) == 2 and {bool(impls[0].get("is_getter")), bool(impls[1].get("is_setter"))} == {True}:
                    continue
                symbol = "%s.%s" % (cls, name)
                plan_item = plan.get((rel, symbol)) or plan.get(("%s/%s" % (bundle, rel), symbol)) or {}
                events = [tuple(d.get("events") or []) for d in impls]
                if len(set(events)) == 1 and events[0]:
                    kind = "DUP_02_duplicate"
                    blocking = True
                elif plan_item.get("merge_mode") in ("stacked-listen", "rename", "merge-body",
                                                     "overload-extend", "replace-declared"):
                    kind = "DUP_02_merge_candidate"
                    blocking = False
                else:
                    kind = "DUP_02_undeclared"
                    blocking = True
                findings.append({"kind": kind, "file": rel, "symbol": symbol,
                                 "count": len(impls), "events": [list(x) for x in events],
                                 "blocking": blocking,
                                 "detail": "%s 有 %d 个实现" % (symbol, len(impls))})
            # 同一方法重复叠加同一事件
            event_count: dict[tuple[str, str, str], int] = {}
            for method in methods:
                for event in method.get("events") or []:
                    key = (cls, method.get("name") or "", event)
                    event_count[key] = event_count.get(key, 0) + 1
            for (cls, method, event), count in sorted(event_count.items()):
                if count > 1:
                    findings.append({"kind": "DUP_04", "file": rel, "class": cls,
                                     "method": method, "event": event, "count": count,
                                     "blocking": True,
                                     "detail": "%s.%s 方法重复叠加事件 %s %d 次"
                                     % (cls, method, event, count)})
        for enum, info in (parsed.get("enums") or {}).items():
            members = info.get("members") or []
            dup = sorted({m for m in members if members.count(m) > 1})
            for member in dup:
                findings.append({"kind": "DUP_03", "file": rel, "enum": enum,
                                 "member": member, "blocking": True,
                                 "detail": "%s.%s 成员重复" % (enum, member)})
        for const, info in (parsed.get("consts") or {}).items():
            members = info.get("members") or []
            dup = sorted({m for m in members if members.count(m) > 1})
            for member in dup:
                findings.append({"kind": "DUP_03", "file": rel, "const": const,
                                 "member": member, "blocking": True,
                                 "detail": "%s.%s 常量成员重复" % (const, member)})
    return findings, [{"file": r} for r, _ in parsed_files]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="客户端重复符号检查")
    parser.add_argument("--module-dir", default="")
    parser.add_argument("--scan-dir", default="")
    parser.add_argument("--from-plan", default="")
    parser.add_argument("--out", default="")
    parser.add_argument("--gate", action="store_true")
    args = parser.parse_args(argv)
    try:
        module_dir = Path(args.module_dir) if args.module_dir else None
        scan_dir = Path(args.scan_dir) if args.scan_dir else None
        plan_path = Path(args.from_plan) if args.from_plan else None
        findings, scanned = check(module_dir, scan_dir, plan_path)
    except Exception as exc:
        print("TOOL_ERROR: %s" % exc)
        return 2
    blocking = [f for f in findings if f.get("blocking")]
    out = Path(args.out) if args.out else (module_dir / "land-source/runtime/client_dup_symbol_check.json" if module_dir else None)
    data = {"version": 1, "scanned": scanned, "findings": findings,
            "summary": {"total": len(findings), "blocking": len(blocking)}}
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("重复符号检查: %s（阻断 %d）" % (out, len(blocking)))
    for item in findings:
        print("  %s %s %s" % (item["kind"], item.get("detail", ""), "BLOCK" if item.get("blocking") else "WARN"))
    if args.gate and blocking:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
