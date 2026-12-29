# -*- coding: utf-8 -*-

# @xc.asset id: tool-gr-check-genericity
# @layer: tool
# @stage: governance
# @profile: -
# @purpose: 通用性探针：skill / 知识库 / 工具脚本里禁止出现本局专属标识（原子项号、玩法名、系列名、番 ID）
# @owners: governance
#
# 用法:
#   py -3 tool-gr-check-genericity.py [--scope all|scripts|skills|knowledge] [--target <path> ...]
#
# 口径:
#   - 允许：框架符号（GetSvrData / WaitStep / MsgTake 一类共享协议）、profile 名（game-mahjong）、占位符（<module>/<series>）。
#   - 禁止：本局原子项 / 功能点号、change.yaml 里的 game_id / logic_series / logic_game / game_name / game_key、
#           kGftid* 番 ID。本局数据应落 <module>/runtime/*.yaml，不进 skill / 知识库 / 工具。
#   - 豁免：行内带 `generic-ok` 注释。

from __future__ import annotations

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

import argparse
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve()
for parent in ROOT.parents:
    if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()):
        ROOT = parent
        break

SKILLS = ROOT / "skills"
from pack import knowledge_root as _pack_knowledge_root

KB_ROOT = _pack_knowledge_root() / "frameworks" / "server"
CHANGE = workspace_root() / "run" / "change.yaml"

STATIC_DOC = [
    (re.compile(r"\bAT-ST-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*\b"), "本局原子项号"),
    (re.compile(r"\bFP-ST-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*\b"), "本局功能点号"),
]
STATIC_SCRIPT = STATIC_DOC + [
    (re.compile(r"\bkGftid[A-Z]\w*\b"), "本局番 ID"),
]


def is_placeholder(token: str) -> bool:
    low = token.lower()
    return "xxx" in low or "yyy" in low


def change_tokens() -> list[tuple[re.Pattern, str]]:
    if not CHANGE.is_file():
        return []
    data = yaml.safe_load(CHANGE.read_text(encoding="utf-8")) or {}
    info = data.get("game_info") or {}
    out = []
    for key, label in (("game_id", "本局 game_id"), ("logic_series", "本局系列名"),
                       ("logic_game", "本局玩法名"), ("game_name", "本局中文玩法名"),
                       ("game_key", "本局 game_key")):
        value = str(info.get(key) or "").strip()
        if not value:
            continue
        out.append((re.compile(rf"(?<![\w<>]){re.escape(value)}(?![\w>])"), label))
    return out


def iter_files(scope: str, targets: list[Path]) -> list[Path]:
    if targets:
        return [p for p in targets if p.is_file()]
    files: list[Path] = []
    if scope in ("all", "skills"):
        files.extend(sorted(SKILLS.rglob("SKILL.md")))
        files.extend(sorted(SKILLS.rglob("references/**/*.md")))
        files.extend(sorted(SKILLS.rglob("references/**/*.yaml")))
        files.extend(sorted(SKILLS.rglob("agents/*.md")))
    if scope in ("all", "knowledge"):
        files.extend(sorted(KB_ROOT.rglob("base/**/*.md")))
    if scope in ("all", "scripts"):
        files.extend(sorted(p for p in SKILLS.rglob("scripts/*.py") if p.name.startswith("tool-") or p.name.startswith("run_")))
    return [p for p in files if p.is_file() and '/references/fixs/' not in p.as_posix()]


def read(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scope", choices=("all", "scripts", "skills", "knowledge"), default="all")
    parser.add_argument("--target", action="append", default=[])
    parser.add_argument("--block-on-p1", action="store_true")
    args = parser.parse_args()

    targets = [Path(t) for t in args.target]
    files = iter_files(args.scope, targets)
    tokens = change_tokens()

    findings: list[str] = []
    for path in files:
        try:
            rel = path.relative_to(ROOT).as_posix()
        except ValueError:
            rel = path.as_posix()
        for lineno, line in enumerate(read(path).splitlines(), 1):
            if "generic-ok" in line:
                continue
            patterns = (STATIC_SCRIPT if path.suffix == '.py' else STATIC_DOC) + tokens
            for pattern, label in patterns:
                match = pattern.search(line)
                if match and not is_placeholder(match.group(0)):
                    findings.append(f"P0 GEN_SPECIFIC {rel}:{lineno}: {label} `{match.group(0)}`")
                    break

    if findings:
        print(f"genericity: P0={len(findings)}")
        for item in findings:
            print(item)
        return 1
    print(f"genericity: P0=0 files={len(files)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
