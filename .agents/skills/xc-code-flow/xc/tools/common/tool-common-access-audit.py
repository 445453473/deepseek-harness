#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""访问审计：init 建空文件；append 记录经授权/意外访问。不构成访问许可。"""
from __future__ import annotations
import argparse, json, os, sys, time
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--init", action="store_true")
    ap.add_argument("--append", action="store_true")
    ap.add_argument("--scope", default=""); ap.add_argument("--path", default="")
    ap.add_argument("--command", default=""); ap.add_argument("--purpose", default="")
    ap.add_argument("--impact", default="")
    a = ap.parse_args()
    d = Path(a.module_dir) / "runtime"; d.mkdir(parents=True, exist_ok=True)
    p = d / "access_audit.jsonl"
    if a.init:
        if not p.is_file(): p.write_text("", encoding="utf-8")
        print("OK access_audit %s" % p); return 0
    if a.append:
        row = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "scope": a.scope, "path": a.path,
               "command": a.command, "purpose": a.purpose, "impact": a.impact}
        with p.open("a", encoding="utf-8", newline="\n") as f: f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print("OK append %s" % p); return 0
    print("FAIL need --init or --append", file=sys.stderr); return 2


if __name__ == "__main__":
    raise SystemExit(main())
