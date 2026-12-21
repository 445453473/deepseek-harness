#!/usr/bin/env python3
"""文档引用的脚本必须存在：扫 skills 的 SKILL.md / references，引用缺失即 P0。"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REF = re.compile(r"(?P<path>(?:\.opencode|\xc/tools)/[^\s`\"'()\[\]，。；、]+\.py)")


def _glob_like(rel: str) -> bool:
    return any(ch in rel for ch in "*?[")


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "xc" / "knowledge").is_dir() or (parent / "opencode.json").is_file():
            return parent
    return here.parents[3]


def docs(root: Path) -> list[Path]:
    out: list[Path] = []
    skills = root / ".opencode" / "skills"
    if skills.is_dir():
        for path in skills.rglob("*"):
            if not path.is_file() or path.suffix not in (".md", ".yaml", ".yml"):
                continue
            parts = path.parts
            if path.name == "SKILL.md" or "references" in parts or "agents" in parts:
                out.append(path)
    commands = root / ".opencode" / "commands"
    if commands.is_dir():
        out.extend(p for p in commands.glob("*.md") if p.is_file())
    return sorted(out)


def check(root: Path) -> list[str]:
    issues: list[str] = []
    for doc in docs(root):
        text = doc.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), 1):
            for m in REF.finditer(line):
                rel = m.group("path").rstrip(".,;:")
                if _glob_like(rel) or "<" in rel or ">" in rel:
                    continue
                if not (root / rel).is_file():
                    issues.append("%s:%d 引用脚本不存在：%s"
                                  % (doc.relative_to(root).as_posix(), lineno, rel))
    return issues


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="")
    ap.add_argument("--gate", action="store_true")
    args = ap.parse_args()
    root = Path(args.root).resolve() if args.root else repo_root()
    skills = root / ".opencode" / "skills"
    if not skills.is_dir():
        print("SKIP no skills dir: %s" % skills)
        return 0
    issues = check(root)
    print("tool-refs: P0=%d" % len(issues))
    for item in issues[:50]:
        print("  - %s" % item)
    return 1 if (issues and args.gate) else 0


if __name__ == "__main__":
    sys.exit(main())
