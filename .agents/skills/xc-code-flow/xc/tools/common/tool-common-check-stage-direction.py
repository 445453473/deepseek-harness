#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段单向检查：禁止上游阶段以路径引用下游阶段；顶层编排 / 命令可引用各阶段。

判据：
- 归属阶段：路径含 `skills/<阶段技能目录>/`、`tools/<stage>/` 或 `tools/common/phase_gates/<stage>.yaml`。
- 引用来源：`skills/`、`commands/`、`xc/tools/**`（含 workflows）。
- 上游文件引用下游阶段 = 阻断（P0）；下游引用上游允许。
- 顶层文件（命令 / tools/common / tools/workflows 等无阶段归属）引用各阶段只报告（REF），不阻断。
- 跳过 test_*.py；.md 只检查命令行（含 py -3 / python3）避免把「禁止读下游」说明误判。
- `--report` 枚举全部跨阶段引用；`--gate` 仅对阻断项 exit 1。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_COMMON = Path(__file__).resolve().parent
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import resolve_workspace_path  # noqa: E402

STAGES = ["1-spec", "2-arch", "3-design", "4-code", "5-test-rule", "6-test-verify"]
SKILL_DIR_STAGE = {
    "1-spec-clarify": "1-spec",
    "2-design-arch": "2-arch",
    "3-design-detail": "3-design",
    "4-code": "4-code",
    "5-test-rule": "5-test-rule",
    "6-test-verify": "6-test-verify",
}
_STAGE_ALT = "|".join(STAGES)
_SKILL_DIR_ALT = "|".join(SKILL_DIR_STAGE)
JOIN = re.compile(r"(?:/|os\.path\.join\([^)]*?,)\s*[\"'](%s)[\"']" % _STAGE_ALT)
REF = re.compile(r"(?:skills)/(%s)/" % _SKILL_DIR_ALT)
STAGE_REF = re.compile(r"(?:sdd|tools|xc/tools)/(%s)/" % _STAGE_ALT)
GATE_REF = re.compile(r"phase_gates/(%s)\.yaml" % _STAGE_ALT)
CMD = re.compile(r"\b(py|python|python3)\b")
MAP_KEY = re.compile(r"[\"'][A-Za-z_]\w*[\"']\s*:")


def read_text(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def stage_of(path: Path) -> str | None:
    parts = path.as_posix()
    m = GATE_REF.search(parts)
    if m:
        return m.group(1)
    for skill_dir, stage in SKILL_DIR_STAGE.items():
        if ("skills/%s/" % skill_dir) in parts:
            return stage
    for st in STAGES:
        if ("sdd/%s/" % st) in parts or ("/tools/%s/" % st) in parts:
            return st
    return None


def downstream(st: str) -> set[str]:
    return set(STAGES[STAGES.index(st) + 1:])


def _refs(path: Path) -> list[tuple[int, str]]:
    """返回 (行号, 被引用的阶段) 列表；.md 只看命令行，避免误伤说明文字。"""
    suffix = path.suffix.lower()
    out: list[tuple[int, str]] = []
    for lineno, line in enumerate(read_text(path).splitlines(), 1):
        if suffix in (".py", ".js"):
            for m in JOIN.finditer(line):
                if MAP_KEY.search(line[:m.start()]):
                    continue
                out.append((lineno, m.group(1)))
        if suffix == ".md" and not CMD.search(line):
            continue
        for m in REF.finditer(line):
            out.append((lineno, SKILL_DIR_STAGE[m.group(1)]))
        for m in STAGE_REF.finditer(line):
            out.append((lineno, m.group(1)))
        for m in GATE_REF.finditer(line):
            out.append((lineno, m.group(1)))
    return out


def scan(path: Path) -> list[str]:
    """阻断项：上游阶段文件引用下游阶段。"""
    st = stage_of(path)
    if st is None or path.name.startswith("test_"):
        return []
    down = downstream(st)
    issues: list[str] = []
    for lineno, ref in _refs(path):
        if ref in down:
            issues.append("%s:%d 读取下游阶段 %s" % (path.as_posix(), lineno, ref))
    return issues


def scan_refs(path: Path) -> list[tuple[str, int, str, str]]:
    """报告项：全部跨阶段引用（顶层文件 + 阶段文件的跨阶段引用）。"""
    st = stage_of(path)
    if path.name.startswith("test_"):
        return []
    out: list[tuple[str, int, str, str]] = []
    for lineno, ref in _refs(path):
        if st is None:
            out.append((path.as_posix(), lineno, ref, "top-level"))
        elif ref != st:
            kind = "downstream" if ref in downstream(st) else "upstream"
            out.append((path.as_posix(), lineno, ref, kind))
    return out


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "xc" / "knowledge").is_dir():
            return parent
    return here.parents[3]


def collect(root: Path) -> list[Path]:
    paths: list[Path] = []
    skills = root / "skills"
    if skills.is_dir():
        paths += sorted(p for p in skills.rglob("*.py") if p.is_file())
        paths += sorted(p for p in skills.rglob("*.md") if p.is_file())
    commands = root / "commands"
    if commands.is_dir():
        paths += sorted(p for p in commands.rglob("*.md") if p.is_file())
    tools = root / "xc" / "tools"
    if tools.is_dir():
        paths += sorted(p for p in tools.rglob("*.py") if p.is_file())
        paths += sorted(p for p in tools.rglob("*.js") if p.is_file())
    gates = tools / "common" / "phase_gates"
    if gates.is_dir():
        paths += sorted(p for p in gates.glob("*.yaml") if p.is_file())
    return [p for p in paths if "__pycache__" not in p.parts]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scope", default="scripts")
    ap.add_argument("--target", default="")
    ap.add_argument("--report", default="")
    ap.add_argument("--gate", action="store_true")
    args = ap.parse_args()

    root = repo_root()
    if args.target:
        paths = [Path(args.target)]
        if not paths[0].is_absolute():
            paths = [root / args.target]
    else:
        paths = collect(root)

    issues: list[str] = []
    refs: list[tuple[str, int, str, str]] = []
    for p in paths:
        if p.is_file():
            issues.extend(scan(p))
            refs.extend(scan_refs(p))

    print("stage-direction: P0=%d refs=%d files=%d" % (len(issues), len(refs), len(paths)))
    for x in issues[:30]:
        print("  - P0 " + x)
    for p, lineno, ref, kind in refs[:30]:
        print("  - REF(%s) %s:%d -> %s" % (kind, p, lineno, ref))
    if args.report:
        out = Path(args.report)
        if not out.is_absolute():
            out = resolve_workspace_path(str(out))
        out.parent.mkdir(parents=True, exist_ok=True)
        lines = ["# 阶段单向检查", "", "结果：%s" % ("通过" if not issues else "失败"),
                 "阻断项 P0：%d，跨阶段引用（仅报告）：%d" % (len(issues), len(refs)), ""]
        lines += ["## 阻断（上游读下游）", ""]
        lines += ["- %s" % x for x in issues] if issues else ["- 无"]
        lines += ["", "## 跨阶段引用（报告）", ""]
        lines += ["- [%s] `%s:%d` -> %s" % (kind, p, lineno, ref) for p, lineno, ref, kind in refs] or ["- 无"]
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 1 if (issues and args.gate) else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        print("FAIL %s" % exc)
        sys.exit(1)
