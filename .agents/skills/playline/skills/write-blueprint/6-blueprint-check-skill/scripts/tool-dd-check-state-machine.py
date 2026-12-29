#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验 dd_step 状态机：表头，以及本步协议清单里该需求编号的 C→S 接口。"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

COMMON = next(p / "scripts/common" for p in Path(__file__).resolve().parents
              if (p / "scripts/common").is_dir())
sys.path.insert(0, str(COMMON))
from profile_yaml import step_waived  # noqa: E402
import requirement_cards  # noqa: E402

REQUIRED_COLS = ("状态", "事件", "守卫", "动作", "下一状态", "超时")
STAGE_SPLIT = re.compile(r"[/、,，]")


def _section(text: str, head: str) -> str:
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.strip() == head:
            start = i + 1
            break
    if start is None:
        return ""
    end = len(lines)
    for i in range(start, len(lines)):
        if lines[i].startswith("## "):
            end = i
            break
    return "\n".join(lines[start:end]).strip()


def _table_rows(body: str) -> list[str]:
    rows = [ln.strip() for ln in body.splitlines() if ln.strip().startswith("|")]
    return [r for r in rows if not re.match(r"^\|[\s\-:|]+\|$", r)]


def code_events(code_root: Path) -> set[str]:
    events: set[str] = set()
    src = code_root / "src"
    if not src.is_dir():
        return events
    for path in src.rglob("*"):
        if path.suffix.lower() not in (".h", ".hpp", ".cpp", ".cc"):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r"OnMsg([A-Za-z0-9_]+C)\b", text):
            events.add("Msg" + m.group(1))
    return events


def cited_requirement_ids(text: str) -> list[str]:
    """只取清单表「原子项 ID」列。一句话、禁令和正文句子不参与。"""
    section = _section(text, "## 1. 清单")
    found: list[str] = []
    for row in _table_rows(section)[1:]:
        cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
        if not cells:
            continue
        found.extend(requirement_cards.REFERENCE.findall(cells[0]))
    return list(dict.fromkeys(found))


def _header_index(header: list[str], name: str) -> int:
    for index, cell in enumerate(header):
        if name in cell:
            return index
    return -1


def _norm_step(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.casefold())


def _stage_is_this_step(stage_cell: str, step_name: str) -> bool:
    """主流程阶段写步骤键时必须命中本步。阶段列没有拉丁步骤键（中文阶段名）时，原卡已经命中，不再用阶段列把本步滤掉。"""
    step = _norm_step(step_name)
    tokens = [part.strip() for part in STAGE_SPLIT.split(stage_cell) if part.strip()]
    if any(_norm_step(part) == step for part in tokens):
        return True
    return bool(tokens) and all(not re.search(r"[A-Za-z]", part) for part in tokens)


def interfaces_from_proto(text: str, requirement_ids: list[str], step_name: str) -> list[str]:
    """协议清单里，原卡编号命中且主流程阶段就是本步的 C→S 消息短名。"""
    wanted = set(requirement_ids)
    step = step_name.casefold()
    if not wanted or not step:
        return []
    found: list[str] = []
    header: list[str] = []
    in_table = False
    for line in text.splitlines():
        if line.startswith("#"):
            if in_table:
                break
            continue
        row = line.strip()
        if not row.startswith("|") or re.match(r"^\|[\s\-:|]+\|$", row):
            continue
        cells = [cell.strip().strip("`") for cell in row.strip("|").split("|")]
        if not header:
            if "原卡" in row and "主流程阶段" in row and "消息" in row:
                header = cells
                in_table = True
            continue
        id_at = _header_index(header, "原卡")
        stage_at = _header_index(header, "主流程阶段")
        message_at = _header_index(header, "消息")
        direction_at = _header_index(header, "方向")
        if min(id_at, stage_at, message_at, direction_at) < 0 or len(cells) <= max(id_at, stage_at, message_at, direction_at):
            continue
        if not (wanted & set(requirement_cards.REFERENCE.findall(cells[id_at]))):
            continue
        if not _stage_is_this_step(cells[stage_at], step_name) or "C→S" not in cells[direction_at]:
            continue
        short = cells[message_at].split(".")[-1].strip()
        if short.startswith("Msg"):
            found.append(short)
    return sorted(set(found))


def interfaces_for_step(module_dir: Path, requirement_ids: list[str], step_name: str) -> list[str]:
    proto = module_dir / "contract" / "hld_proto.md"
    if not proto.is_file():
        return []
    return interfaces_from_proto(proto.read_text(encoding="utf-8", errors="replace"), requirement_ids, step_name)


def _none_section(body: str) -> bool:
    """整节以「无」起笔且没有表。清单没有本步 C→S 时才允许这种写法。"""
    if any(ln.strip().startswith("|") for ln in body.splitlines()):
        return False
    return body.strip().startswith("无")


def _none_note(body: str) -> str:
    """「无」后面的说明。只有「无」或只剩标点时为空。"""
    rest = body.strip()[1:]
    return rest.strip(" \t：:，,。.（）()「」")


def check_text(text: str, interfaces: list[str] | None = None) -> list[str]:
    errs: list[str] = []
    body = _section(text, "## 3. 状态机")
    if not body:
        return ["缺 ## 3. 状态机"]
    wanted = list(interfaces or [])
    if _none_section(body):
        missing = [name for name in wanted if name not in body]
        if missing:
            errs.append("状态机未覆盖需求接口: %s" % ",".join(missing))
            return errs
        if not _none_note(body):
            errs.append("「无」后缺一句说明")
        return errs
    header = next((ln for ln in body.splitlines() if ln.strip().startswith("|")), "")
    for col in REQUIRED_COLS:
        if col not in header:
            errs.append("表头缺 %s" % col)
    missing = [name for name in wanted if name not in body]
    if missing:
        errs.append("状态机未覆盖需求接口: %s" % ",".join(missing))
    return errs


def check_file(path: Path, module_dir: Path | None = None) -> list[str]:
    text = path.read_text(encoding="utf-8", errors="replace")
    step_name = path.stem[8:] if path.stem.startswith("dd_step_") else ""
    interfaces = interfaces_for_step(module_dir, cited_requirement_ids(text), step_name) if module_dir else []
    return check_text(text, interfaces)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--types", default="", help="逗号分隔的步骤；省略则检查磁盘上未豁免的 dd_step")
    ap.add_argument("--changed", action="store_true", help="只查 land-source/analysis/units.yaml 的 stale 分片")
    ap.add_argument("--code-root", default="", help="对照源码 OnMsg*C，检查设计事件是否落地")
    ap.add_argument("--gate", action="store_true")
    args = ap.parse_args(argv)

    module_dir = Path(args.module_dir).resolve()
    out = module_dir / "blueprint" / "runtime" / "state_machine_check.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    if str(args.types or "").strip():
        types = [t.strip() for t in args.types.split(",") if t.strip()]
    else:
        server = module_dir / "blueprint" / "server"
        types = sorted(path.stem[len("dd_step_"):] for path in server.glob("dd_step_*.md")) if server.is_dir() else []
    waived = [t for t in types if step_waived(t, module_dir)]
    types = [t for t in types if t not in waived]
    if args.changed:
        units = module_dir / "blueprint" / "server" / "units.yaml"
        if units.is_file():
            import yaml
            data = yaml.safe_load(units.read_text(encoding="utf-8", errors="replace")) or {}
            stale = set(data.get("stale") or [])
            types = [t for t in types if ("dd_step_%s" % t) in stale]
    code_root = Path(args.code_root).resolve() if args.code_root else None
    events = code_events(code_root) if code_root else set()
    lines = ["# 状态机检查", ""]
    failed = 0
    for typ in types:
        path = module_dir / "blueprint" / "server" / ("dd_step_%s.md" % typ)
        if not path.is_file():
            lines.append("- FAIL `%s`: 缺文件" % path.name)
            failed += 1
            continue
        errs = check_file(path, module_dir)
        if events:
            text = path.read_text(encoding="utf-8", errors="replace")
            body = _section(text, "## 3. 状态机")
            missing = sorted(set(MSG_C_RE.findall(body)) - events)
            if missing:
                errs.append("设计事件代码未实现: %s" % ",".join(missing))
        if errs:
            failed += 1
            lines.append("- FAIL `%s`: %s" % (path.name, "；".join(errs)))
        else:
            lines.append("- OK `%s`" % path.name)
    for typ in waived:
        lines.append("- 豁免 `dd_step_%s.md`：step_waivers 已承接，不要求详设" % typ)
    lines.extend(["", "结果：%s" % ("失败" if failed else "通过")])
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("state-machine: %s -> %s" % ("FAIL" if failed else "OK", out.as_posix()))
    return 1 if failed and args.gate else 0


if __name__ == "__main__":
    raise SystemExit(main())
