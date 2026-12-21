# -*- coding: utf-8 -*-

# @xc.asset id: tool-gr-check-game-hardcode
# @layer: tool
# @stage: governance
# @profile: -
# @purpose: 扫描引擎脚本里写死的玩法 token（番型前缀 / MsgSettle / take_first / 家族名），默认只报不阻断
# @owners: governance

"""引擎玩法字面量扫描（默认只报，--gate 才阻断）。

扫 xc/tools 与 skills/**/server 下的 .py。合法 profile / yaml 引用不在此范围。
行内带 generic-ok 注释豁免。
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

TOKENS = [
    (re.compile(r"\bkGftid\w*"), "番型前缀 kGftid 字面"),  # generic-ok
    (re.compile(r"\bkMftid\w*"), "番型前缀 kMftid 字面"),  # generic-ok
    (re.compile(r"\bkFT[A-Za-z0-9_]*"), "番型前缀 kFT 字面"),  # generic-ok
    (re.compile(r"\bkHyFan\w*"), "番型前缀 kHyFan 字面"),  # generic-ok
    (re.compile(r"\bMsgSettle\b"), "玩法消息 MsgSettle 字面"),
    (re.compile(r"\btake_first\b"), "玩法步骤 token take_first 字面"),
    (re.compile(r"\b(?:mahjong|zipai|paohuzi|whmj)\b", re.I), "家族名字面"),  # generic-ok
    (re.compile(r"\b(?:mah_frame|zi_frame)\b"), "家族框架名字面"),  # generic-ok
]


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "xc" / "knowledge").is_dir() or (parent / "opencode.json").is_file():
            return parent
    return Path.cwd()


def iter_files(root: Path) -> list[Path]:
    files: list[Path] = []
    tools = root / "xc" / "tools"
    if tools.is_dir():
        files.extend(sorted(tools.rglob("*.py")))
    skills = root / "skills"
    if skills.is_dir():
        files.extend(sorted(p for p in skills.rglob("*.py") if p.is_file() and not p.name.startswith("test")))
    return [p for p in files if p.is_file() and not p.name.startswith("test")]


def read(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def scan(root: Path) -> tuple[list[str], int]:
    hits: list[str] = []
    scanned = 0
    for path in iter_files(root):
        scanned += 1
        try:
            rel = path.relative_to(root).as_posix()
        except ValueError:
            rel = path.as_posix()
        for lineno, line in enumerate(read(path).splitlines(), 1):
            if "generic-ok" in line:
                continue
            for pattern, label in TOKENS:
                match = pattern.search(line)
                if match:
                    hits.append("%s:%d: %s `%s`" % (rel, lineno, label, match.group(0)))
                    break
    return hits, scanned


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="")
    ap.add_argument("--out", default="xtemp/governance/game_hardcode_check.md")
    ap.add_argument("--gate", action="store_true")
    args = ap.parse_args()
    root = Path(args.root).resolve() if args.root else repo_root()
    hits, scanned = scan(root)

    report = Path(args.out)
    if not report.is_absolute():
        common = next(p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents if (p / "xc" / "tools" / "common").is_dir())
        import sys
        if str(common) not in sys.path:
            sys.path.insert(0, str(common))
        from bootstrap import workspace_root
        report = workspace_root() / report
    report.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# 引擎玩法字面量检查", "", "| 指标 | 数量 |", "| --- | --- |",
             "| 扫描文件 | %d |" % scanned, "| 命中行 | %d |" % len(hits), ""]
    lines.extend("- " + h for h in hits[:300]) if hits else lines.append("通过")
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("%s scanned=%d hits=%d report=%s"
          % ("FAIL" if (hits and args.gate) else "OK", scanned, len(hits), report))
    return 1 if (hits and args.gate) else 0


if __name__ == "__main__":
    raise SystemExit(main())
